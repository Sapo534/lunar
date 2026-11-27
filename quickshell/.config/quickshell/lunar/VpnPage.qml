import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io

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
    property string serviceState: "unknown"
    property string configNode: ""
    property bool startupRefreshed: false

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

    function applyPending() {
        if (pending === null || busy) return
        const target = pending
        actionProc.run([bin + "xray-servers", "apply", target.profile, target.node, "--restart"], "", function(code) {
            if (code === 0) {
                page.pending = null
                page.message = "APPLIED · " + target.name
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
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const data = JSON.parse(text)
                    page.profiles = data.profiles || []
                    page.activeSel = data.active || null
                    page.activeKnown = data.activeKnown !== false
                    page.configNode = data.configNode || ""
                } catch (error) {
                    page.message = "LIST ERROR · " + text.trim()
                }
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
            } else if (page.active) {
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
            color: page.message.startsWith("ERROR") || page.message.endsWith("FAILED") ? "#e08a8a" : "#8fbf8f"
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
        }

        Repeater {
            model: page.profiles

            delegate: ColumnLayout {
                required property var modelData
                property string profileKey: modelData.id
                Layout.fillWidth: true
                spacing: 4

                Text {
                    Layout.fillWidth: true
                    Layout.topMargin: 2
                    text: modelData.name.toUpperCase()
                            + (modelData.kind === "subscription" ? " · SUBSCRIPTION" : " · MANUAL")
                            + (modelData.lastError ? " · " + modelData.lastError : "")
                    color: modelData.lastError ? "#c9a86a" : "#5c5c5c"
                    font.family: "monospace"
                    font.letterSpacing: 1.1
                    font.pixelSize: 8
                    elide: Text.ElideRight
                }

                Repeater {
                    model: modelData.nodes

                    delegate: ListRow {
                        required property var modelData
                        Layout.fillWidth: true
                        readonly property string lat: page.latencyText(modelData.id)
                        readonly property bool current: page.isActiveNode(profileKey, modelData.id)
                        readonly property bool chosen: page.isPendingNode(profileKey, modelData.id)

                        title: modelData.name
                        subtitle: modelData.host + ":" + modelData.port + " · "
                                + modelData.transport + " · " + modelData.security
                        trailing: chosen ? (lat === "" ? "→ SELECTED" : "→ " + lat)
                                : (current ? "ACTIVE" + (lat === "" ? "" : " · " + lat) : lat)
                        highlighted: current
                        selected: chosen
                        onClicked: {
                            if (current) return
                            page.pending = { profile: profileKey, node: modelData.id, name: modelData.name }
                        }
                        onSecondaryClicked: page.removeNode(profileKey, modelData.id)
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: page.profiles.length === 0
            text: "Серверов нет. Добавь vless:// ссылку или подписку ниже."
            color: "#555555"
            font.family: "monospace"
            font.pixelSize: 9
        }

        RowLayout {
            Layout.fillWidth: true
            visible: page.pending !== null
            Text {
                Layout.fillWidth: true
                text: "→ " + (page.pending ? page.pending.name : "")
                color: "#c9a86a"
                font.family: "monospace"
                font.pixelSize: 9
                elide: Text.ElideRight
            }
            Btn { label: page.busy ? "APPLYING…" : "APPLY"; onClicked: page.applyPending() }
            Btn { label: "CANCEL"; onClicked: page.pending = null }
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
