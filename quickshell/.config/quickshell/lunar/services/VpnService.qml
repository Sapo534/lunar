pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

// Each visible client reads the CLI's public projection. Never load the
// subscription or Xray files into QML, including for change detection.
Scope {
    id: vpn
    property bool active: false
    property bool manageBypass: false
    property bool manageDiagnostics: false
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/"
    readonly property string cli: bin + "xray-servers"
    property var profiles: []
    property var options: ({})
    property var selection: null
    property bool configured: false
    property bool protectedProfiles: false
    property bool ready: false
    property string tun: ""
    property string service: "unknown"
    property string lockState: "unknown"
    property string listError: ""
    property string notice: ""
    property string detail: ""
    property string listDetail: ""
    property bool failed: false
    property var entries: []
    property var apps: []
    property string bypassState: "pending"
    property var lastCheck: null
    property var diagnostic: ({})
    readonly property bool busy: action.running
    readonly property bool running: service === "active"
    property var tunnelCheck: null
    readonly property string checkState: running && tunnelCheck && tunnelCheck.node === configNode
        ? tunnelCheck.state : ""
    property string configNode: ""
    readonly property bool showNotice: busy || (!!notice && notice !== "Tunnel check passed")
    readonly property bool blocked: lockState === "on" && ["inactive", "failed"].includes(service)
    readonly property string connectionStatus: blocked ? I18n.t("Network blocked")
        : checkState === "passed" ? I18n.t("Tunnel check passed")
        : checkState === "failed" ? I18n.t("Tunnel check failed") : status
    readonly property color statusColor: blocked ? Theme.warning
        : checkState === "failed" || service === "failed" ? Theme.error
        : checkState === "passed" ? Theme.success : Theme.secondary
    onServiceChanged: if (!running) clearCheck()
    function clearCheck() {
        tunnelCheck = null
        if (notice === "Tunnel check passed" || notice === "Tunnel check failed") notice = ""
    }
    Timer {
        id: expiry
        interval: 60000
        onTriggered: vpn.clearCheck()
    }
    readonly property int count: profiles.reduce((sum, p) => sum + p.nodes.length, 0)
    readonly property var current: {
        const profile = profiles.find(p => p.id === selection?.profile)
        return profile?.nodes.find(n => n.id === selection?.node) ?? null
    }
    readonly property string status: I18n.t(running ? "Service running"
        : service === "activating" ? "Connecting…" : service === "failed" ? "Failed"
        : service === "inactive" ? "Disconnected" : "Status unavailable")
    readonly property string lockLabel: I18n.t("Kill switch") + " · "
        + I18n.t(lockState === "on" ? "On" : lockState === "off" ? "Off" : "Status unavailable")
    readonly property string lastCheckLabel: !lastCheck ? I18n.t("Not checked yet")
        : I18n.t(lastCheck.state === "passed" ? "Passed" : "Failed") + " · "
        + Qt.formatTime(new Date(lastCheck.time), "hh:mm:ss")

    function reload() {
        if (list.running) list.again = true
        else list.running = true
    }
    function refresh() {
        reload()
        if (!statusProc.running) statusProc.running = true
        if (!lockProc.running) lockProc.running = true
        if (manageBypass && !bypass.running) bypass.running = true
        if (manageDiagnostics && !diag.running) diag.running = true
    }
    onActiveChanged: {
        if (active) refresh()
        else clearCheck()
    }
    onManageBypassChanged: if (active && manageBypass && !bypass.running) bypass.running = true
    onManageDiagnosticsChanged: if (active && manageDiagnostics && !diag.running) diag.running = true
    function sanitize(text) {
        return String(text || "").replace(/\r\n/g, "\n").replace(/\t/g, "  ")
            .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, "")
            .trim().slice(0, 800)
    }

    function run(args, success = "", input = "", callback = null) {
        if (busy) return
        failed = false
        notice = ""
        detail = ""
        action.success = success
        action.after = callback
        action.inputLine = input
        action.command = args
        action.running = true
    }
    function command(args, success = "", input = "", callback = null) {
        if (busy) return
        if (["service", "apply", "probe"].includes(args[0])) tunnelCheck = null
        action.checkedNode = args[0] === "apply" ? args[2] : configNode
        run([cli].concat(args), success, input, callback)
    }
    function updateBypass(args, callback = null) {
        run([bin + "vpn-bypass"].concat(args), "Bypass rules updated", "", callback)
    }
    function refreshSubscriptions(profile = "") {
        // Quiet mode sends batch failures to stderr for the shared Details view.
        command(profile ? ["refresh", profile] : ["refresh-all", "--quiet"], "SUBSCRIPTIONS UPDATED")
    }
    function describe(node) {
        if (!node) return ""
        return "VLESS · " + node.security.toUpperCase() + " · " + node.transport.toUpperCase()
            + (options.showEndpoints === false ? "" : " · " + node.host + ":" + node.port)
    }
    function errorKey(text, verb) {
        if (/rollback failed/i.test(text)) return "Rollback failed. Check Xray before reconnecting."
        if (/configuration restored/i.test(text)) return "Switch failed. Previous configuration restored."
        if (/keyring|decrypt/i.test(text)) return "Unlock the keyring and reload profiles."
        if (/IPv4 server|incompatible with the active kill switch/i.test(text))
            return "Use an IPv4 server on xray0, outside ports 53 and 853."
        if (/password|authentication|installation|sudo/i.test(text)) return "Check vpn-system installation"
        if (verb === "import-link") return "Check the VLESS link and TLS or REALITY settings."
        if (verb === "import-sub") return "Could not import this HTTPS subscription."
        if (verb === "refresh" || verb === "refresh-all") return "SUBSCRIPTIONS · using cached list"
        if (verb === "probe") return "Could not check the tunnel."
        return "VPN operation failed"
    }

    Process {
        id: action
        property string inputLine: ""
        property string checkedNode: ""
        property string success: ""
        property var after: null
        stdinEnabled: true
        onStarted: {
            if (inputLine) write(inputLine + "\n")
            inputLine = ""
        }
        stdout: StdioCollector { id: actionOut }
        stderr: StdioCollector { id: actionError }
        onExited: (code, status) => {
            inputLine = ""
            vpn.failed = code !== 0 || status !== 0
            vpn.notice = !vpn.failed ? success : command[0] === vpn.cli
                ? vpn.errorKey(actionError.text, command[1]) : command[1].endsWith("-app")
                ? "Check the application name and command." : "Could not update IPv4 bypass rules"
            vpn.detail = vpn.failed
                ? vpn.sanitize(actionError.text || (code ? "exit code " + code : "")) : ""
            if (vpn.active && command[0] === vpn.cli && (command[1] === "probe"
                    || (command[1] === "apply" && command.includes("--restart")))) {
                // A failed command may have stopped before HTTPS or after a successful check.
                let state = vpn.failed ? "" : "passed"
                if (vpn.failed && actionOut.text) {
                    try { state = JSON.parse(actionOut.text)?.check } catch (error) {}
                }
                if (state === "passed" || state === "failed") {
                    vpn.lastCheck = {node: checkedNode, state, time: Date.now()}
                    if (command[1] === "probe" || !vpn.failed) {
                        if (state === "failed") vpn.notice = "Tunnel check failed"
                        vpn.tunnelCheck = {node: checkedNode, state}
                        expiry.restart()
                    }
                }
            }
            const callback = after
            after = null
            if (callback) callback(!vpn.failed)
            vpn.refresh()
        }
    }
    Process {
        id: list
        property bool again: false
        command: [vpn.cli, "list", "--json"]
        stdout: StdioCollector { id: listOut }
        stderr: StdioCollector { id: listErr }
        onExited: (code, status) => {
            try {
                if (code || status) throw new Error()
                const data = JSON.parse(listOut.text)
                if (!Array.isArray(data.profiles)) throw new Error()
                vpn.options = data.interface || {}
                vpn.profiles = data.profiles
                vpn.selection = data.active || null
                vpn.configNode = data.active?.node || data.configNode || ""
                if (!again && vpn.tunnelCheck && vpn.tunnelCheck.node !== vpn.configNode) vpn.clearCheck()
                vpn.configured = !!data.configNode || !!data.active
                vpn.protectedProfiles = data.protected === true
                vpn.tun = data.tun || ""
                vpn.ready = true
                vpn.listError = ""
                vpn.listDetail = ""
            } catch (error) {
                vpn.ready = false
                vpn.profiles = []
                vpn.selection = null
                vpn.configNode = ""
                vpn.clearCheck()
                vpn.tun = ""
                vpn.configured = false
                vpn.listError = /keyring|decrypt/i.test(listErr.text)
                    ? "Unlock the keyring and reload profiles." : "LIST ERROR"
                vpn.listDetail = vpn.sanitize(listErr.text || error.message || "")
            }
            if (again) {
                again = false
                Qt.callLater(vpn.reload)
            }
        }
    }
    Process {
        id: statusProc
        command: ["systemctl", "is-active", "xray.service"]
        stdout: StdioCollector { onStreamFinished: vpn.service = text.trim() || "unknown" }
    }
    Process {
        id: lockProc
        command: [vpn.cli, "lock", "status"]
        stdout: StdioCollector { id: lockOut }
        onExited: (code, status) => {
            const value = lockOut.text.trim()
            vpn.lockState = !code && !status && ["on", "off"].includes(value) ? value : "unknown"
        }
    }
    Process {
        id: bypass
        command: [vpn.bin + "vpn-bypass", "list"]
        stdout: StdioCollector { id: bypassOut }
        stderr: StdioCollector {}
        onExited: (code, status) => {
            if (code || status) {
                vpn.bypassState = "failed"
                vpn.entries = []
                vpn.apps = []
                return
            }
            const entries = [], apps = []
            for (const line of bypassOut.text.split("\n")) {
                const tab = line.indexOf("\t")
                const kind = line.slice(0, tab)
                const value = line.slice(tab + 1).trim()
                if (tab < 1 || !value) continue
                if (kind === "app") {
                    const sep = value.indexOf("|")
                    if (sep > 0 && value.slice(sep + 1).trim())
                        apps.push({entry: value, label: value.slice(0, sep).trim(), cmd: value.slice(sep + 1).trim()})
                } else entries.push({kind, value})
            }
            vpn.entries = entries
            vpn.apps = apps
            vpn.bypassState = "ready"
        }
    }
    Process {
        id: diag
        command: [vpn.cli, "diagnostics"]
        stdout: StdioCollector { id: diagOut }
        stderr: StdioCollector {}
        onExited: (code, status) => {
            if (code || status) {
                vpn.diagnostic = {}
                return
            }
            try {
                const data = JSON.parse(diagOut.text)
                vpn.diagnostic = typeof data?.tun === "string" && typeof data.tunPresent === "boolean" ? data : {}
            } catch (error) {
                vpn.diagnostic = {}
            }
        }
    }
    // Compare metadata only. Avoid repeated Secret Service prompts while idle.
    Process {
        id: metadata
        property var previous: null
        readonly property string dir: Quickshell.env("HOME") + "/.config/xray/"
        command: ["stat", "-c", "%n %i %y", dir + "servers.json", dir + "config.json"]
        stderr: StdioCollector {}
        stdout: StdioCollector {
            onStreamFinished: {
                if (metadata.previous !== null && metadata.previous !== text && vpn.active && !vpn.busy) vpn.reload()
                metadata.previous = text
            }
        }
    }
    Timer {
        interval: 3000
        repeat: true
        running: vpn.active
        triggeredOnStart: true
        onTriggered: {
            if (!statusProc.running) statusProc.running = true
            if (!metadata.running && !vpn.busy) metadata.running = true
        }
    }
    Timer {
        interval: 15000
        repeat: true
        running: vpn.active
        onTriggered: {
            if (!lockProc.running) lockProc.running = true
            if (vpn.manageBypass && !bypass.running) bypass.running = true
            if (vpn.manageDiagnostics && !diag.running) diag.running = true
        }
    }
}
