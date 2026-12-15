import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../components"

Flickable {
    id: page
    Layout.fillWidth: true
    Layout.fillHeight: true
    clip: true
    contentWidth: width
    contentHeight: col.implicitHeight
    boundsBehavior: Flickable.StopAtBounds

    property bool active: false

    // Runtime state from xray-servers (secrets never leave the backend).
    property var profiles: []
    property var activeSel: null
    property bool activeKnown: true
    property var pending: null          // { profile, node, name }
    property var latency: ({})          // node id -> { state, ms }
    property bool checking: false
    property bool speedTesting: false
    property string speedText: ""
    property string speedFor: ""
    property string speedState: ""
    property bool busy: false
    property string message: ""
    property string listError: ""
    property string serviceState: "unknown"
    property string configNode: ""
    property bool startupRefreshed: false
    property bool serversOpen: true
    property var collapsed: ({})        // profile id -> bool
    property var rows: []
    property real rowsHeight: 0

    // Split tunneling (списки лежат в ~/.config/vpn-bypass/)
    property var bypassEntries: []      // { kind: "ip"|"domain", value }
    property var bypassApps: []         // { label, cmd }

    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/"
    readonly property int nodeCount: {
        let n = 0
        for (const p of profiles) n += p.nodes.length
        return n
    }

    function reloadServers() { if (!listProc.running) listProc.running = true }
    function reloadStatus() { if (!statusProc.running) statusProc.running = true }
    function reloadBypass() { if (!bypassProc.running) bypassProc.running = true }

    function setLatency(id, value) {
        const next = Object.assign({}, latency)
        next[id] = value
        latency = next
    }

    function latencyText(id) {
        const value = latency[id]
        if (!value) return ""
        return value.state === "ALIVE" ? "ALIVE " + value.ms + " ms" : value.state
    }

    function isActiveNode(profileId, nodeId) {
        return activeSel !== null && activeSel.profile === profileId && activeSel.node === nodeId
    }

    function isPendingNode(profileId, nodeId) {
        return pending !== null && pending.profile === profileId && pending.node === nodeId
    }

    function nodeName(profileId, nodeId) {
        for (const profile of profiles)
            if (profile.id === profileId)
                for (const node of profile.nodes)
                    if (node.id === nodeId)
                        return node.name
        return nodeId
    }

    function splitFlag(value) {
        const text = (value || "").trim()
        const match = /([\uD83C][\uDDE6-\uDDFF][\uD83C][\uDDE6-\uDDFF])/.exec(text)
        if (!match)
            return { flag: "", text: text }
        const rest = (text.slice(0, match.index) + text.slice(match.index + match[1].length))
            .replace(/\s+/g, " ").trim()
        return { flag: match[1], text: rest || text }
    }

    function rebuildRows() {
        const out = []
        let headers = 0
        let nodes = 0
        for (const profile of profiles) {
            const isCollapsed = collapsed[profile.id] === true
            out.push({
                kind: "header",
                profile: profile.id,
                name: profile.name,
                count: profile.nodes.length,
                sub: profile.kind,
                error: profile.lastError,
                collapsed: isCollapsed
            })
            headers++
            if (!isCollapsed) {
                for (const node of profile.nodes) {
                    out.push({ kind: "node", profile: profile.id, node: node })
                    nodes++
                }
            }
        }
        rows = out
        rowsHeight = headers * 24 + nodes * 42 + Math.max(0, out.length - 1) * 4
    }

    function toggleProfile(profileId) {
        const next = Object.assign({}, collapsed)
        next[profileId] = !(next[profileId] === true)
        collapsed = next
        rebuildRows()
    }

    function speedTest() {
        if (speedTesting || checking || busy) return
        const target = pending !== null ? pending : activeSel
        if (target === null) {
            message = "SELECT A SERVER FIRST"
            return
        }
        speedFor = target.name ?? nodeName(target.profile, target.node)
        speedText = ""
        speedState = ""
        speedTesting = true
        message = ""
        speedProc.command = [bin + "xray-servers", "speedtest", target.profile, target.node]
        speedProc.running = true
    }

    function checkAll() {
        if (checking || busy || nodeCount === 0) return
        const next = {}
        for (const profile of profiles)
            for (const node of profile.nodes)
                next[node.id] = { state: "CHECKING" }
        latency = next
        checking = true
        message = ""
        checkProc.command = [bin + "xray-servers", "check", "--json-lines", "--jobs", "6", "--timeout", "5"]
        checkProc.running = true
    }

    function applyNode(profileId, nodeId, name) {
        if (busy || isActiveNode(profileId, nodeId)) return
        actionProc.run([bin + "xray-servers", "apply", profileId, nodeId, "--restart"], "", function(code) {
            if (code === 0) {
                page.pending = null
                page.message = "APPLIED · " + name
                settle.restart()
            }
        })
    }

    function importLink() {
        const value = linkField.text.trim()
        if (value === "" || busy) return
        actionProc.run([bin + "xray-servers", "import-link"], value, function(code) {
            if (code === 0) {
                linkField.clear()
                page.message = "SERVER ADDED"
                page.reloadServers()
            }
        })
    }

    function importSubscription() {
        const value = subField.text.trim()
        if (value === "" || busy) return
        actionProc.run([bin + "xray-servers", "import-sub"], value, function(code) {
            if (code === 0) {
                subField.clear()
                page.message = "SUBSCRIPTION ADDED"
                page.reloadServers()
            }
        })
    }

    function refreshSubscriptions() {
        if (busy) return
        actionProc.run([bin + "xray-servers", "refresh-all"], "", function(code) {
            if (code === 0) {
                page.message = "SUBSCRIPTIONS UPDATED"
                page.reloadServers()
            }
        })
    }

    function removeNode(profileId, nodeId) {
        if (busy) return
        actionProc.run([bin + "xray-servers", "remove", profileId, nodeId], "", function(code) {
            if (code === 0) {
                if (page.isPendingNode(profileId, nodeId)) page.pending = null
                page.message = "SERVER REMOVED"
                page.reloadServers()
            }
        })
    }

    function toggleService() {
        if (busy) return
        const up = serviceState === "active" || serviceState === "activating"
        actionProc.run([bin + "xray-servers", "service", up ? "stop" : "start"], "", function(code) {
            if (code === 0) {
                page.message = up ? "SERVICE STOPPED" : "SERVICE STARTED"
                settle.restart()
            }
        })
    }

    onActiveChanged: if (active) { reloadServers(); reloadStatus(); reloadBypass() }

    Component.onCompleted: {
        reloadServers()
        reloadStatus()
        reloadBypass()
        if (!startupRefreshed) {
            startupRefreshed = true
            startupRefresh.running = true
        }
    }

    Process {
        id: statusProc
        command: ["systemctl", "is-active", "xray.service"]
        stdout: StdioCollector {
            onStreamFinished: page.serviceState = text.trim() || "unknown"
        }
    }

    Process {
        id: listProc
        command: [page.bin + "xray-servers", "list", "--json"]
        stderr: StdioCollector { id: listErr }
        stdout: StdioCollector { id: listOut }
        onExited: function(code) {
            if (code !== 0) {
                page.listError = "LIST ERROR · " + (listErr.text.trim() || listOut.text.trim() || ("exit " + code))
                return
            }
            try {
                const data = JSON.parse(listOut.text)
                page.profiles = data.profiles || []
                page.activeSel = data.active || null
                page.activeKnown = data.activeKnown !== false
                page.configNode = data.configNode || ""
                page.rebuildRows()
                page.listError = ""
            } catch (error) {
                page.listError = "LIST ERROR · " + (listErr.text.trim() || error.message)
            }
        }
    }

    Process {
        id: bypassProc
        command: [page.bin + "vpn-bypass", "list"]
        stdout: StdioCollector {
            onStreamFinished: {
                const entries = []
                const apps = []
                for (const line of text.split("\n")) {
                    const tab = line.indexOf("\t")
                    if (tab < 0) continue
                    const kind = line.slice(0, tab)
                    const value = line.slice(tab + 1).trim()
                    if (!value) continue
                    if (kind === "app") {
                        const sep = value.indexOf("|")
                        if (sep > 0)
                            apps.push({ label: value.slice(0, sep).trim(), cmd: value.slice(sep + 1).trim() })
                    } else {
                        entries.push({ kind: kind, value: value })
                    }
                }
                page.bypassEntries = entries
                page.bypassApps = apps
            }
        }
    }

    // Secrets are passed through the environment, never through argv.
    Process {
        id: actionProc
        property var after: null
        command: []
        environment: ({})
        stderr: StdioCollector { id: actionErr }
        stdout: StdioCollector { id: actionOut }
        onExited: function(code) {
            page.busy = false
            if (code !== 0) {
                const err = actionErr.text.trim() || ("exit " + code)
                page.message = "ERROR · " + err
                if (/password|authentication/i.test(err))
                    page.message += " · run vpn-system/install-system.sh"
            }
            const callback = after
            after = null
            if (callback) callback(code)
        }
        function run(args, payload, callback) {
            command = args
            environment = payload ? ({ LUNAR_XRAY_STDIN: payload }) : ({})
            after = callback
            page.message = ""
            page.busy = true
            running = true
        }
    }

    Process {
        id: startupRefresh
        command: [page.bin + "xray-servers", "refresh-all", "--quiet", "--if-stale", "600"]
        stderr: StdioCollector { id: startupErr }
        onExited: function(code) {
            if (code === 0) {
                page.reloadServers()
            } else if (page.active && page.message === "") {
                page.message = "SUBSCRIPTIONS · using cached list"
            }
        }
    }

    Process {
        id: checkProc
        command: []
        stdout: SplitParser {
            onRead: line => {
                try {
                    const item = JSON.parse(line)
                    page.setLatency(item.id, {
                        state: item.state,
                        ms: item.ms,
                        error: item.error || ""
                    })
                } catch (error) { /* ignore malformed line */ }
            }
        }
        stderr: StdioCollector { id: checkErr }
        onExited: function(code) {
            page.checking = false
            if (code !== 0)
                page.message = "CHECK ERROR · " + (checkErr.text.trim() || ("exit " + code))
        }
    }

    Process {
        id: speedProc
        command: []
        stderr: StdioCollector { id: speedErr }
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(text)
                    if (result.name) page.speedFor = result.name
                    if (result.state === "OK") {
                        const down = Number(result.down_mbps ?? 0).toFixed(1)
                        const up = Number(result.up_mbps ?? 0).toFixed(1)
                        const sample = (result.down_partial || result.up_partial) ? " · 8s sample" : ""
                        page.speedText = "↓ " + down + " Mbps   ↑ " + up + " Mbps" + sample
                        page.speedState = "OK"
                    } else {
                        page.speedText = result.state + (result.stage ? " · " + result.stage : "")
                        page.speedState = result.state
                    }
                } catch (error) {
                    page.speedText = "PARSE ERROR"
                    page.speedState = "ERROR"
                }
            }
        }
        onExited: function(code) {
            page.speedTesting = false
            if (code !== 0 && page.speedText === "")
                page.message = "SPEEDTEST ERROR · " + (speedErr.text.trim() || ("exit " + code))
        }
    }

    Timer { interval: 3000; repeat: true; running: page.active; onTriggered: page.reloadStatus() }
    Timer { interval: 15000; repeat: true; running: page.active; onTriggered: page.reloadBypass() }
    Timer { id: settle; interval: 900; onTriggered: { page.reloadServers(); page.reloadStatus() } }
    Timer {
        interval: 180000
        running: page.busy
        onTriggered: { page.busy = false; page.message = "ERROR · operation timed out" }
    }
    Timer {
        interval: 180000
        running: page.checking
        onTriggered: { page.checking = false; page.message = "CHECK ERROR · timed out" }
    }
    Timer {
        interval: 180000
        running: page.speedTesting
        onTriggered: { page.speedTesting = false; page.message = "SPEEDTEST ERROR · timed out" }
    }

    ColumnLayout {
        id: col
        width: page.width
        spacing: 8

        RowLayout {
            Layout.fillWidth: true

            Text {
                text: "XRAY · VLESS / XHTTP"
                color: "#777777"
                font.family: "monospace"
                font.letterSpacing: 1.4
                font.pixelSize: 9
            }
            Item { Layout.fillWidth: true }
            Btn { label: page.busy ? "…" : "REFRESH"; onClicked: page.refreshSubscriptions() }
            Btn { label: page.checking ? "CHECKING…" : "CHECK ALL"; onClicked: page.checkAll() }
            Btn { label: page.speedTesting ? "SPEED…" : "SPEED"; onClicked: page.speedTest() }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.message !== ""
            text: page.message
            textFormat: Text.PlainText
            color: page.message.includes("ERROR ·") || page.message.endsWith("FAILED") ? "#e08a8a" : "#8fbf8f"
            font.family: "monospace"
            font.pixelSize: 9
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.speedTesting || page.speedText !== ""
            text: page.speedTesting
                ? "SPEED · " + page.speedFor + " · testing…"
                : "SPEED · " + page.speedFor + " · " + page.speedText
            color: page.speedTesting ? "#999999"
                 : page.speedState === "OK" ? "#8fbf8f" : "#c9a86a"
            font.family: "monospace"
            font.pixelSize: 9
        }

        ListRow {
            Layout.fillWidth: true
            title: "xray.service"
            subtitle: page.serviceState === "active" ? "Connected"
                    : page.serviceState === "activating" ? "Connecting…"
                    : page.serviceState === "failed" ? "Failed · journalctl -u xray.service"
                    : "Disconnected"
            trailing: page.serviceState === "active" ? "ON" : "OFF"
            highlighted: page.serviceState === "active"
            onClicked: page.toggleService()
        }

        Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; height: 1; color: "#292929" }

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: "SERVERS" + (page.nodeCount ? " · " + page.nodeCount : "")
                color: "#777777"
                font.family: "monospace"
                font.letterSpacing: 1.4
                font.pixelSize: 9
                elide: Text.ElideRight
            }
            Text {
                visible: page.activeSel === null && page.configNode !== "" && !page.activeKnown
                text: "custom config"
                color: "#c9a86a"
                font.family: "monospace"
                font.pixelSize: 9
            }
            Text {
                text: page.serversOpen ? "HIDE" : "SHOW"
                color: "#999999"
                font.family: "monospace"
                font.pixelSize: 9
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: page.serversOpen = !page.serversOpen
                }
            }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.listError !== ""
            text: page.listError
            textFormat: Text.PlainText
            color: "#e08a8a"
            font.family: "monospace"
            font.pixelSize: 9
        }

        Flickable {
            id: serverScroll
            Layout.fillWidth: true
            Layout.preferredHeight: page.serversOpen ? Math.min(240, page.rowsHeight) : 0
            visible: page.serversOpen && page.rows.length > 0
            clip: true
            contentWidth: width
            contentHeight: serverCol.implicitHeight
            boundsBehavior: Flickable.StopAtBounds

            ColumnLayout {
                id: serverCol
                width: serverScroll.width
                spacing: 4

                Repeater {
                    model: page.rows

                    delegate: Item {
                        id: rowItem
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: modelData.kind === "header" ? 24 : 42

                        RowLayout {
                            visible: rowItem.modelData.kind === "header"
                            anchors.fill: parent
                            spacing: 6

                            Text {
                                readonly property var label: page.splitFlag(rowItem.modelData.name)
                                visible: label.flag !== ""
                                text: label.flag
                                font.family: "Noto Color Emoji"
                                font.pixelSize: 12
                            }
                            Text {
                                Layout.fillWidth: true
                                text: {
                                    const label = page.splitFlag(rowItem.modelData.name)
                                    return (rowItem.modelData.collapsed ? "▸ " : "▾ ")
                                        + label.text.toUpperCase() + " · " + rowItem.modelData.count
                                }
                                color: rowItem.modelData.error ? "#c9a86a" : "#777777"
                                font.family: "monospace"
                                font.letterSpacing: 1
                                font.pixelSize: 8
                                elide: Text.ElideRight
                            }
                            Text {
                                visible: !!rowItem.modelData.error
                                text: "!"
                                color: "#c9a86a"
                                font.family: "monospace"
                                font.pixelSize: 9
                            }
                        }

                        MouseArea {
                            visible: rowItem.modelData.kind === "header"
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.toggleProfile(rowItem.modelData.profile)
                        }

                        ListRow {
                            visible: rowItem.modelData.kind === "node"
                            anchors.fill: parent
                            readonly property var node: rowItem.modelData.node ?? null
                            readonly property var label: page.splitFlag(node ? node.name : "")
                            readonly property string lat: node ? page.latencyText(node.id) : ""
                            readonly property bool current: node ? page.isActiveNode(rowItem.modelData.profile, node.id) : false
                            readonly property bool chosen: node ? page.isPendingNode(rowItem.modelData.profile, node.id) : false

                            leading: label.flag
                            title: label.text
                            subtitle: node ? node.host + ":" + node.port + " · "
                                    + node.transport + " · " + node.security : ""
                            trailing: chosen ? (lat === "" ? "→ SELECTED" : "→ " + lat)
                                    : (current ? "ACTIVE" + (lat === "" ? "" : " · " + lat) : lat)
                            highlighted: current
                            selected: chosen
                            onClicked: {
                                if (!node || current) return
                                page.pending = { profile: rowItem.modelData.profile,
                                                 node: node.id,
                                                 name: node.name }
                            }
                            onDoubleClicked: {
                                if (node)
                                    page.applyNode(rowItem.modelData.profile, node.id, node.name)
                            }
                            onSecondaryClicked: {
                                if (node)
                                    page.removeNode(rowItem.modelData.profile, node.id)
                            }
                        }
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.profiles.length === 0 && page.listError === ""
            text: "Серверов нет. Добавь vless:// ссылку или подписку ниже."
            color: "#555555"
            font.family: "monospace"
            font.pixelSize: 9
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.rows.length > 0 && page.serversOpen
            text: "Клик — выделить · двойной клик — применить · ПКМ — удалить"
            color: "#555555"
            font.family: "monospace"
            font.pixelSize: 9
        }

        Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; height: 1; color: "#292929" }

        Text {
            Layout.fillWidth: true
            text: "IMPORT · VLESS / ПОДПИСКА"
            color: "#777777"
            font.family: "monospace"
            font.letterSpacing: 1.4
            font.pixelSize: 9
        }

        RowLayout {
            Layout.fillWidth: true
            Field {
                id: linkField
                Layout.fillWidth: true
                placeholder: "vless://…"
                onAccepted: page.importLink()
            }
            Btn { label: "ADD"; onClicked: page.importLink() }
        }

        RowLayout {
            Layout.fillWidth: true
            Field {
                id: subField
                Layout.fillWidth: true
                placeholder: "https://… (subscription)"
                echoMode: TextInput.Password
                onAccepted: page.importSubscription()
            }
            Btn { label: "ADD SUB"; onClicked: page.importSubscription() }
        }

        Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; height: 1; color: "#292929" }

        // ── Приложения: запуск мимо туннеля ──
        Text {
            text: "APPS · ЗАПУСК МИМО VPN"
            color: "#777777"
            font.family: "monospace"
            font.letterSpacing: 1.4
            font.pixelSize: 9
        }

        Repeater {
            model: page.bypassApps

            delegate: ListRow {
                required property var modelData
                Layout.fillWidth: true
                title: modelData.label
                subtitle: modelData.cmd
                trailing: "RUN"
                onClicked: {
                    const argv = modelData.cmd.trim().split(/\s+/).filter(part => part !== "")
                    Quickshell.execDetached([page.bin + "novpn"].concat(argv))
                }
            }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.bypassApps.length === 0
            text: "Пусто. Добавь строки «Название|команда» в ~/.config/vpn-bypass/apps.txt"
            color: "#555555"
            font.family: "monospace"
            font.pixelSize: 9
        }

        Rectangle { Layout.fillWidth: true; Layout.topMargin: 6; height: 1; color: "#292929" }

        // ── IP / подсети / домены ──
        RowLayout {
            Layout.fillWidth: true

            Text {
                Layout.fillWidth: true
                text: "BYPASS · IP / ДОМЕНЫ"
                color: "#777777"
                font.family: "monospace"
                font.letterSpacing: 1.4
                font.pixelSize: 9
                elide: Text.ElideRight
            }
            Btn {
                label: "+ CLIPBOARD"
                onClicked: {
                    Quickshell.execDetached([page.bin + "vpn-bypass", "clip"])
                    settle.restart()
                }
            }
            Btn {
                label: "RELOAD"
                onClicked: {
                    Quickshell.execDetached([page.bin + "vpn-bypass", "reload"])
                    settle.restart()
                }
            }
        }

        Repeater {
            model: page.bypassEntries

            delegate: ListRow {
                required property var modelData
                Layout.fillWidth: true
                title: modelData.value
                subtitle: modelData.kind === "domain" ? "Домен" : "IP / подсеть"
                onSecondaryClicked: {
                    Quickshell.execDetached([page.bin + "vpn-bypass", "rm", modelData.value])
                    settle.restart()
                }
            }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: page.bypassEntries.length === 0
                ? "Скопируй домен или IP и нажми + CLIPBOARD."
                : "ПКМ по записи — удалить. Скопируй домен или IP и нажми + CLIPBOARD."
            color: "#555555"
            font.family: "monospace"
            font.pixelSize: 9
        }
    }
}
