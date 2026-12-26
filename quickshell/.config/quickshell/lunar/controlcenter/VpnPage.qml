pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import Quickshell.Io
import "../components"
import "../services"
import "../settings"

Item {
    id: page
    property bool active: false
    signal openSettings(string section)
    readonly property VpnService backend: vpn
    readonly property alias servers: servers
    readonly property alias traffic: liveTraffic
    property var pending: null
    property var retryRow: null
    property bool unlocking: false
    property var latency: ({})
    property int checkedCount: 0
    property int total: 0
    property var speedResult: null
    readonly property bool testing: check.running || speed.running
    readonly property bool idle: !vpn.busy && !testing
    readonly property real contentHeight: viewport.contentHeight + footer.height
    onActiveChanged: if (!active) {
        if (check.running) cancelCheck()
        unlocking = false
        retryRow = null
        if (!vpn.failed) vpn.notice = ""
    }

    VpnService {
        id: vpn
        active: page.active
        onLockStateChanged: page.unlocking = false
        onNoticeChanged: if (!notice) page.retryRow = null
    }
    component VpnNotice: ColumnLayout {
        id: root
        property var backend: null
        property bool listError: false
        property bool retryVisible: false
        property bool detailsOpen: false
        signal retry()
        readonly property bool showing: !!backend && (listError ? !!backend.listError : backend.showNotice)
        readonly property bool failure: !!backend && (listError ? !!backend.listError : backend.failed)
        readonly property string detail: backend ? (listError ? backend.listDetail : backend.detail) : ""
        readonly property string message: listError ? I18n.t(backend.listError)
            : backend.busy ? I18n.t("Working…") : I18n.t(backend.notice)
        readonly property color tone: listError ? Theme.error
            : backend.busy ? Theme.accent : backend.failed ? Theme.error : Theme.success
        Layout.fillWidth: true
        visible: showing
        spacing: 4
        onShowingChanged: if (!showing) detailsOpen = false
        RowLayout {
            Layout.fillWidth: true
            Hint {
                visible: root.message !== root.backend.connectionStatus
                font.pixelSize: 11
                color: root.tone
                text: root.message
            }
            ActionButton {
                visible: root.retryVisible
                text: I18n.t("Retry")
                onClicked: root.retry()
            }
            ActionButton {
                visible: root.failure && !!root.detail
                text: I18n.t(root.detailsOpen ? "Hide details" : "Details")
                onClicked: root.detailsOpen = !root.detailsOpen
            }
        }
        Hint {
            visible: root.detailsOpen && !!root.detail
            text: root.detail
            font.pixelSize: 10
            color: Theme.muted
        }
    }
    function activateRow(row) {
        if (!idle || !row.node) return
        retryRow = null
        pending = row.node
        speedResult = null
        vpn.command(["apply", row.profile, row.node.id, "--restart"], "Tunnel check passed",
            "", ok => {
                page.pending = null
                if (!ok && page.active && vpn.notice !== "Rollback failed. Check Xray before reconnecting.")
                    page.retryRow = {profile: row.profile, node: row.node, error: vpn.notice}
            })
    }
    function checkAll() {
        if (!idle || !vpn.count) return
        checkedCount = 0
        total = vpn.count
        latency = {}
        speedResult = null
        vpn.failed = false
        vpn.notice = ""
        vpn.detail = ""
        check.cancelled = false
        check.running = true
    }
    function cancelCheck() {
        if (!check.running || check.cancelled) return
        check.cancelled = true
        check.running = false
    }
    Process {
        id: check
        property bool cancelled: false
        command: [vpn.cli, "check", "--json-lines", "--jobs", "6", "--timeout", "5"]
        stdinEnabled: false
        stdout: SplitParser {
            onRead: line => {
                try {
                    const item = JSON.parse(line)
                    page.latency[item.profile + "\n" + item.id] = item
                    page.checkedCount++
                } catch (error) {
                    vpn.failed = true
                    vpn.notice = "PARSE ERROR"
                    vpn.detail = vpn.sanitize(line)
                }
            }
        }
        stderr: StdioCollector { id: checkErr }
        onExited: (code, status) => {
            if (cancelled) {
                cancelled = false
                vpn.failed = false
                vpn.detail = ""
                vpn.notice = page.active ? "Check cancelled" : ""
            } else if (code || status) {
                vpn.failed = true
                vpn.notice = "CHECK ERROR"
                vpn.detail = vpn.sanitize(checkErr.text || (code ? "exit code " + code : ""))
            }
        }
    }
    Process {
        id: speed
        property string server: ""
        stdout: StdioCollector { id: speedOut }
        stderr: StdioCollector { id: speedErr }
        onExited: (code, status) => {
            try {
                const result = JSON.parse(speedOut.text)
                if (code || status || result.state !== "OK") throw new Error()
                page.speedResult = result
            } catch (error) {
                vpn.failed = true
                vpn.notice = "SPEEDTEST ERROR"
                vpn.detail = vpn.sanitize(speedErr.text || (code ? "exit code " + code : ""))
            }
        }
    }
    Timer { id: disarm; interval: 8000; onTriggered: page.unlocking = false }

    // Keep the action row reachable even when the status card needs scrolling.
    Flickable {
        id: viewport
        width: page.width
        height: Math.max(0, page.height - footer.height)
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, body.implicitHeight)
        boundsBehavior: Flickable.StopAtBounds
        Controls.ScrollBar.vertical: Controls.ScrollBar {}
    }

    ColumnLayout {
        id: body
        parent: viewport.contentItem
        anchors.fill: parent
        anchors.rightMargin: viewport.contentHeight > viewport.height ? 10 : 0
        spacing: 8
        Rectangle {
            Layout.fillWidth: true
            readonly property int inset: viewport.height < 300 ? 7 : 12
            implicitHeight: card.implicitHeight + 2 * inset
            color: Theme.surface
            radius: 9
            border.color: page.pending ? Theme.accent : vpn.blocked || vpn.checkState ? vpn.statusColor : Theme.border
            ColumnLayout {
                id: card
                x: parent.inset
                y: parent.inset
                width: parent.width - 2 * parent.inset
                spacing: viewport.height < 300 ? 4 : 7
                RowLayout {
                    spacing: 9
                    Rectangle {
                        id: statusDot
                        implicitWidth: 6
                        implicitHeight: 6
                        radius: 3
                        color: statusText.color
                        SequentialAnimation on opacity {
                            running: !!page.pending || vpn.service === "activating"
                            loops: Animation.Infinite
                            NumberAnimation { from: 1; to: 0.35; duration: 500 }
                            NumberAnimation { from: 0.35; to: 1; duration: 500 }
                            onStopped: statusDot.opacity = 1
                        }
                    }
                    Hint {
                        id: statusText
                        color: page.pending ? Theme.accent : vpn.statusColor
                        text: page.pending ? I18n.t(vpn.running ? "Switching server…" : "Connecting…") : vpn.connectionStatus
                    }
                    Hint {
                        Layout.fillWidth: false
                        visible: !!text && !page.pending && vpn.running && servers.result(vpn.selection?.profile, vpn.current)?.state === "ALIVE"
                        text: servers.latencyText(vpn.selection?.profile, vpn.current)
                        color: servers.latencyColor(vpn.selection?.profile, vpn.current)
                    }
                    IconButton {
                        visible: vpn.running
                        enabled: page.idle
                        glyph: "network"
                        implicitWidth: 30
                        implicitHeight: 28
                        icon.width: 16
                        icon.height: 16
                        text: I18n.t("Check tunnel")
                        onClicked: vpn.command(["probe"], "Tunnel check passed")
                    }
                    IconButton {
                        glyph: "settings"
                        icon.width: 17
                        icon.height: 17
                        implicitWidth: 34
                        implicitHeight: 28
                        text: I18n.t("VPN settings")
                        onClicked: page.openSettings("general")
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 3
                        Hint {
                            Layout.minimumWidth: 0
                            visible: !page.pending || vpn.configured
                            text: vpn.current?.name
                                || I18n.t(vpn.configured ? "custom config" : "Choose a server")
                            font.pixelSize: 16
                            font.bold: true
                            color: Theme.text
                            maximumLineCount: 1
                            elide: Text.ElideRight
                        }
                        Hint {
                            Layout.minimumWidth: 0
                            text: vpn.describe(vpn.current)
                            visible: !!text
                            maximumLineCount: 1
                            elide: Text.ElideRight
                            font.pixelSize: 10
                        }
                    }
                    ActionButton {
                        visible: vpn.running || vpn.configured
                        enabled: !vpn.busy && (vpn.running || ["inactive", "failed"].includes(vpn.service))
                        primary: !vpn.running
                        text: I18n.t(vpn.running ? "Disconnect" : "Connect")
                        onClicked: vpn.command(["service", vpn.running ? "stop" : "start"],
                            vpn.running ? "SERVICE STOPPED" : "SERVICE STARTED")
                    }
                }
                VpnTraffic {
                    id: liveTraffic
                    active: page.active && vpn.running && vpn.options.showTraffic !== false && !!vpn.tun
                }
                RowLayout {
                    Hint {
                        font.pixelSize: 11
                        color: vpn.lockState === "on" ? Theme.warning : Theme.muted
                        text: page.unlocking ? I18n.t("Confirm to allow traffic outside the tunnel.") : vpn.lockLabel
                    }
                    ActionButton {
                        visible: vpn.lockState === "on"
                        enabled: !vpn.busy
                        implicitHeight: 28
                        text: I18n.t(page.unlocking ? "Confirm" : "Disable")
                        onClicked: {
                            if (page.unlocking) vpn.command(["lock", "off"])
                            page.unlocking = !page.unlocking
                            disarm.restart()
                        }
                    }
                }
            }
        }
        VpnNotice {
            backend: vpn
            listError: true
            retryVisible: true
            onRetry: vpn.reload()
        }
        VpnNotice {
            backend: vpn
            retryVisible: page.idle && page.retryRow?.error === vpn.notice
                && vpn.profiles.some(p => p.id === page.retryRow.profile && p.nodes.some(n => n.id === page.retryRow.node.id))
            onRetry: page.activateRow(page.retryRow)
        }
        RowLayout {
            visible: !!page.speedResult && !vpn.busy && !vpn.notice
            Hint {
                Layout.minimumWidth: 0
                maximumLineCount: 1
                elide: Text.ElideRight
                text: speed.server + (page.speedResult?.down_partial || page.speedResult?.up_partial
                    ? " · " + I18n.t("8s sample") : "")
            }
            VpnTraffic {
                download: I18n.decimal(page.speedResult?.down_mbps ?? 0) + " " + I18n.t("Mbps")
                upload: I18n.decimal(page.speedResult?.up_mbps ?? 0) + " " + I18n.t("Mbps")
            }
        }
        ActionButton {
            visible: vpn.ready && !vpn.count
            Layout.fillWidth: true
            primary: true
            text: I18n.t("Add a connection")
            onClicked: page.openSettings("subscriptions")
        }
        VpnServers {
            id: servers
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: vpn.count > 0
            backend: vpn
            latency: page.latency
            completed: page.checkedCount
            checking: check.running
            interactive: page.idle
            onFiltersOpenChanged: if (filtersOpen) Qt.callLater(() => {
                viewport.contentY = Math.max(0, Math.min(servers.y, viewport.contentHeight - viewport.height))
            })
            onSelected: row => page.activateRow(row)
        }
    }
    Item {
        id: footer
        anchors.bottom: parent.bottom
        width: page.width
        height: visible ? actions.implicitHeight + 8 : 0
        visible: vpn.count > 0
        RowLayout {
            id: actions
            anchors.bottom: parent.bottom
            width: parent.width
            ActionButton {
                Layout.fillWidth: true
                enabled: !check.running && page.idle
                text: check.running ? page.checkedCount + " / " + page.total : I18n.t("CHECK ALL")
                onClicked: page.checkAll()
            }
            ActionButton {
                visible: check.running
                Layout.fillWidth: false
                text: I18n.t("Cancel")
                onClicked: page.cancelCheck()
            }
            ActionButton {
                Layout.fillWidth: true
                enabled: page.idle && !!vpn.current
                text: I18n.t(speed.running ? "testing…" : "SPEED")
                onClicked: {
                    vpn.failed = false
                    vpn.notice = ""
                    vpn.detail = ""
                    page.speedResult = null
                    speed.server = vpn.current.name
                    speed.exec([vpn.cli, "speedtest", vpn.selection.profile, vpn.selection.node])
                }
            }
            IconButton {
                glyph: "windows"
                text: I18n.t("Bypass")
                onClicked: page.openSettings("bypass")
            }
            IconButton {
                glyph: "clipboard"
                text: I18n.t("Subscriptions")
                onClicked: page.openSettings("subscriptions")
            }
            IconButton {
                visible: vpn.profiles.some(p => p.kind === "subscription")
                enabled: page.idle
                glyph: "refresh"
                icon.width: 17
                icon.height: 17
                text: I18n.t("Refresh subscriptions")
                onClicked: vpn.refreshSubscriptions()
            }
        }
    }
}
