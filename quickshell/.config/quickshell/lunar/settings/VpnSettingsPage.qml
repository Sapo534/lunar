pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell
import Quickshell.Io
import "../controlcenter" as Center
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    readonly property var sections: ["general", "subscriptions", "bypass", "security", "statistics", "diagnostics"]
    readonly property var titles: ["General", "Subscriptions", "Bypass", "Security", "Statistics", "Diagnostics"]
    property string section: "general"
    readonly property bool busy: vpn.busy
    readonly property bool compact: width < 760
    readonly property VpnService backend: vpn
    readonly property alias statistics: stats
    onSectionChanged: {
        confirm.close()
        vpn.notice = ""
    }
    onVisibleChanged: if (!visible) confirm.close()

    VpnService {
        id: vpn
        active: page.visible
        manageBypass: page.section === "bypass" || page.section === "diagnostics"
        manageDiagnostics: page.section === "diagnostics"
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
    function ask(question, args) {
        confirm.question = question
        confirm.args = args
        confirm.open()
    }
    VpnConfirmation {
        id: confirm
        parent: page.Controls.Overlay.overlay
        onConfirmed: args => {
            if (args[0] === "bypass") vpn.updateBypass(args.slice(1))
            else if (args[0] === "traffic") stats.change(args[1])
            else vpn.command(args, args[0] === "remove"
                ? (args.length === 2 ? "SUBSCRIPTION REMOVED" : "SERVER REMOVED") : "VPN settings updated")
        }
    }

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: summary.implicitHeight + 28
        color: Theme.surface
        radius: 9
        border.color: Theme.border
        ColumnLayout {
            id: summary
            x: 14
            y: 14
            width: parent.width - 28
            Hint {
                font.bold: true
                font.pixelSize: 14
                color: vpn.statusColor
                text: vpn.connectionStatus + (vpn.current ? "  ·  " + vpn.current.name : "")
            }
            Hint {
                text: vpn.lockLabel
                color: vpn.lockState === "on" ? Theme.warning : Theme.secondary
            }
        }
    }
    RowLayout {
        visible: !page.compact
        Layout.fillWidth: true
        Repeater {
            model: page.titles
            delegate: ActionButton {
                required property string modelData
                required property int index
                Layout.fillWidth: true
                text: I18n.t(modelData)
                checked: page.section === page.sections[index]
                onClicked: page.section = page.sections[index]
            }
        }
    }
    Choice {
        visible: page.compact
        model: page.titles.map(title => I18n.t(title))
        currentIndex: page.sections.indexOf(page.section)
        displayText: model[page.sections.indexOf(page.section)] ?? ""
        Accessible.name: I18n.t("VPN settings")
        onActivated: index => page.section = page.sections[index]
    }
    VpnNotice { backend: vpn }
    VpnNotice {
        backend: vpn
        listError: true
        retryVisible: true
        onRetry: vpn.reload()
    }
    ColumnLayout {
        Layout.fillWidth: true
        visible: page.section === "general"
        Repeater {
            model: [
                {key: "showTraffic", title: "Show tunnel traffic"},
                {key: "showEndpoints", title: "Show server addresses"},
                {key: "groupServers", title: "Group servers with the same name"}
            ]
            delegate: SwitchRow {
                required property var modelData
                text: I18n.t(modelData.title)
                active: vpn.options[modelData.key] !== false
                enabled: vpn.ready && !vpn.busy
                onSelected: value => {
                    checked = Qt.binding(() => active)
                    vpn.command(["interface", modelData.key, value ? "on" : "off"], "VPN settings updated")
                }
            }
        }
        Hint { text: I18n.t("These options control the VPN list and connection card in Control Center.") }
    }
    VpnProfiles {
        visible: page.section === "subscriptions"
        Layout.fillWidth: true
        backend: vpn
        onConfirmRemoval: (question, args) => page.ask(question, args)
    }
    Hint {
        visible: vpn.manageBypass && vpn.bypassState === "failed"
        text: I18n.t("Could not read saved bypass rules.")
        color: Theme.error
    }
    VpnBypass {
        visible: page.section === "bypass"
        Layout.fillWidth: true
        backend: vpn
        onConfirmRemoval: (question, args) => page.ask(question, args)
    }
    ColumnLayout {
        Layout.fillWidth: true
        visible: page.section === "security"
        spacing: 10
        Hint { text: vpn.lockLabel; font.bold: true; color: Theme.text; font.pixelSize: 14 }
        Hint {
            text: I18n.t(vpn.lockState === "unknown" ? "Check vpn-system installation"
                : "Block direct traffic, DNS and IPv6 until reboot")
        }
        Hint { text: I18n.t("Direct traffic and bypass apps stay blocked when Xray stops."); color: Theme.warning }
        ActionButton {
            enabled: !vpn.busy && vpn.lockState !== "unknown"
            text: I18n.t(vpn.lockState === "on" ? "Disable kill switch" : "Enable kill switch")
            onClicked: {
                const enable = vpn.lockState === "off"
                page.ask(I18n.t(enable
                    ? "Confirm to block direct access for all users, including bypass apps and remote sessions. Requires an IPv4 server."
                    : "Confirm to allow traffic outside the tunnel."), ["lock", enable ? "on" : "off"])
            }
        }
        Hint {
            Layout.topMargin: 12
            text: I18n.t("Encrypt profiles") + " · " + I18n.t(!vpn.ready ? "Status unavailable" : vpn.protectedProfiles ? "On" : "Off")
            font.bold: true
            font.pixelSize: 14
            color: Theme.text
        }
        Hint { text: I18n.t("Desktop keyring · excludes the active Xray config") }
        ActionButton {
            enabled: !vpn.busy && vpn.ready
            text: I18n.t(vpn.protectedProfiles ? "Decrypt profiles" : "Encrypt profiles")
            onClicked: page.ask(I18n.t(vpn.protectedProfiles ? "Confirm to store profiles unencrypted."
                : "Confirm to encrypt saved profiles. Losing the keyring key makes them unreadable."),
                ["protect", vpn.protectedProfiles ? "off" : "on"])
        }
    }
    ColumnLayout {
        id: stats
        visible: page.section === "statistics"
        Layout.fillWidth: true
        spacing: 12
        property bool saving: false
        property bool readError: false
        property var days: ({})
        property int period: 0
        readonly property var totals: {
            const result = {rx: 0, tx: 0, ms: 0}
            const day = new Date()
            const data = days
            for (let i = 0; i < [1, 7, 30][period]; ++i) {
                const item = data[Qt.formatDate(day, "yyyy-MM-dd")]
                if (item) {
                    result.rx += item.rx
                    result.tx += item.tx
                    result.ms += item.ms
                }
                day.setDate(day.getDate() - 1)
            }
            return result
        }
        function change(action) {
            vpn.command(["traffic", action], "VPN settings updated", "", () => saved.reload())
        }
        FileView {
            id: saved
            path: stats.visible ? (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                + "/lunar-vpn/traffic.json" : ""
            watchChanges: true
            printErrors: false
            onFileChanged: reload()
            onLoaded: {
                stats.saving = true
                try {
                    const data = JSON.parse(text())
                    if (!data.days || typeof data.days !== "object" || Array.isArray(data.days)) throw new Error()
                    stats.days = data.days
                    stats.readError = false
                } catch (error) {
                    stats.days = {}
                    stats.readError = true
                }
            }
            onLoadFailed: error => {
                stats.days = {}
                stats.readError = error !== FileViewError.FileNotFound
                stats.saving = stats.readError
            }
        }
        Hint { text: I18n.t("Current session"); font.bold: true; color: Theme.text; font.pixelSize: 14 }
        Center.VpnTraffic {
            id: session
            active: stats.visible && vpn.running
            detailed: true
        }
        Hint {
            visible: !session.live
            text: I18n.t(vpn.running ? "Waiting for tunnel counters from the Lunar panel…" : "No active tunnel")
        }
        component MetricRow: RowLayout {
            id: metric
            required property string title
            required property string down
            required property string up
            Layout.fillWidth: true
            uniformCellSizes: true
            Hint { text: metric.title; font.pixelSize: 11 }
            Hint { text: metric.down; font.pixelSize: 11; color: Theme.accent; horizontalAlignment: Text.AlignRight }
            Hint { text: metric.up; font.pixelSize: 11; color: Theme.success; horizontalAlignment: Text.AlignRight }
        }
        MetricRow {
            visible: session.live
            title: I18n.t("Transferred")
            down: I18n.t("Downloaded")
            up: I18n.t("Uploaded")
        }
        MetricRow {
            visible: session.live
            title: I18n.t("Total")
            down: session.downTotalText
            up: session.upTotalText
        }
        MetricRow {
            visible: session.live
            title: I18n.t("Current speed")
            down: session.liveDownload || "—"
            up: session.liveUpload || "—"
        }
        MetricRow {
            visible: session.live
            title: I18n.t("Average speed")
            down: session.sample?.ms ? session.formatRate(session.downTotal * 1000 / session.sample.ms) : "—"
            up: session.sample?.ms ? session.formatRate(session.upTotal * 1000 / session.sample.ms) : "—"
        }
        MetricRow {
            visible: session.live
            title: I18n.t("Peak speed")
            down: session.formatRate(session.sample?.peakDown)
            up: session.formatRate(session.sample?.peakUp)
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        SwitchRow {
            text: I18n.t("Save daily totals for 30 days")
            active: stats.saving
            enabled: !vpn.busy
            onSelected: value => {
                checked = Qt.binding(() => active)
                if (value) stats.change("on")
                else page.ask(I18n.t("Stop saving and delete all daily totals?"), ["traffic", "off"])
            }
        }
        Hint {
            text: I18n.t("The panel counts tunnel traffic in the background. Only daily byte totals and duration are saved locally. No addresses or server names.")
        }
        Hint {
            visible: stats.readError || !!session.sample?.saveError
            color: Theme.error
            text: I18n.t("Could not read or save traffic statistics.")
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: stats.saving
            spacing: 10
            Choice {
                model: [I18n.t("Today"), I18n.t("Last 7 days"), I18n.t("Last 30 days")]
                Accessible.name: I18n.t("Statistics period")
                currentIndex: stats.period
                displayText: model[stats.period]
                onActivated: index => stats.period = index
            }
            MetricRow {
                title: I18n.t("Duration")
                down: I18n.t("Downloaded")
                up: I18n.t("Uploaded")
            }
            MetricRow {
                title: session.formatDuration(stats.totals.ms)
                down: session.formatBytes(stats.totals.rx)
                up: session.formatBytes(stats.totals.tx)
            }
            ActionButton {
                text: I18n.t("Clear daily totals")
                enabled: !vpn.busy
                onClicked: page.ask(I18n.t("Delete all daily totals? The current session will continue."), ["traffic", "reset"])
            }
        }
    }
    ColumnLayout {
        visible: page.section === "diagnostics"
        Layout.fillWidth: true
        spacing: 12
        Hint { text: I18n.t("Service state") + " · " + vpn.status }
        Hint { text: I18n.t("Xray version") + " · " + (vpn.diagnostic.xrayVersion || "—") }
        Hint {
            text: {
                const data = vpn.diagnostic
                const title = I18n.t("Configured tunnel") + " · "
                if (data.tun === undefined)
                    return title + (vpn.tun ? vpn.tun + " · " : "") + I18n.t("Status unavailable")
                if (!data.tun) return title + "—"
                return title + data.tun + " · " + I18n.t(data.tunPresent ? "Interface present" : "Interface absent")
            }
        }
        Hint { text: I18n.t("Last tunnel check") + " · " + vpn.lastCheckLabel }
        Hint { text: I18n.t("Servers: %1").arg(vpn.ready ? vpn.count : "—") }
        Hint {
            Layout.topMargin: 12
            text: I18n.t("Saved bypass rules") + " · " + (vpn.bypassState === "ready" ? vpn.entries.length + vpn.apps.length : "—")
            font.bold: true
            color: Theme.text
        }
        Hint {
            visible: vpn.bypassState === "ready" && !vpn.entries.length && !vpn.apps.length
            text: I18n.t("No saved bypass rules")
            color: Theme.muted
        }
        Hint {
            visible: vpn.entries.length + vpn.apps.length > 0
            text: I18n.t(vpn.lockState === "on" ? "Bypass rules are blocked while the kill switch is on."
                : "This list does not verify which rules are in effect. Apps bypass the VPN only when launched with novpn.")
            color: vpn.lockState === "on" ? Theme.warning : Theme.muted
        }
        Repeater {
            model: vpn.entries
            delegate: Hint {
                required property var modelData
                text: I18n.t(modelData.kind === "domain" ? "Domain" : "IP / subnet") + " · " + modelData.value
            }
        }
        Repeater {
            model: vpn.apps
            delegate: Hint {
                required property var modelData
                text: I18n.t("Application") + " · " + modelData.label + " · " + modelData.cmd
            }
        }
        Hint { Layout.topMargin: 12; text: I18n.t("Check HTTPS through the active tunnel using Cloudflare (1.1.1.1).") }
        ActionButton {
            enabled: vpn.running && !vpn.busy
            text: I18n.t("Check tunnel")
            onClicked: vpn.command(["probe"], "Tunnel check passed")
        }
        ActionButton {
            enabled: !vpn.busy
            text: I18n.t("Refresh")
            onClicked: vpn.refresh()
        }
        Hint { text: I18n.t("Local recovery: xray-servers lock off"); color: Theme.warning }
    }
}
