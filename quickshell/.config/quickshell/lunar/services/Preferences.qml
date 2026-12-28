pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property string dir: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/lunar"
    readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR") || ""
    readonly property string previewPath: runtime ? runtime + "/lunar-preview-"
        + (Quickshell.env("WAYLAND_DISPLAY") || "default").replace(/\//g, "_") + ".sock" : ""
    property bool editor: false
    property bool directoryReady: false
    property bool ready: false
    property var saved: ({})
    property var sourceText: null
    property var draft: null
    property var pending: null
    property bool conflict: false
    property string error: ""
    property string warning: ""
    readonly property bool writable: ready && !pending && !conflict && (editor || !draft)
    readonly property string language: draft?.language ?? saved.language ?? ""
    readonly property string theme: draft?.theme ?? saved.theme ?? "dark"
    readonly property var palette: draft?.palette ?? saved.palette ?? null
    readonly property var hyprland: draft?.hyprland ?? saved.hyprland ?? ({})
    readonly property var sync: draft?.sync ?? saved.sync ?? ({})
    readonly property var wallpapers: draft?.wallpapers ?? saved.wallpapers ?? ({})
    readonly property var animations: draft?.animations ?? saved.animations ?? ({})
    readonly property var toolkits: draft?.toolkits ?? saved.toolkits ?? ({})
    readonly property var behavior: draft?.behavior ?? saved.behavior ?? ({})
    readonly property var notifications: draft?.notifications ?? saved.notifications ?? ({})
    readonly property var panel: draft?.panel ?? saved.panel ?? ({})
    readonly property var emptyProfiles: ({ version: 1, selected: "", items: [] })
    readonly property var appearanceProfiles: draft?.appearanceProfiles ?? saved.appearanceProfiles ?? emptyProfiles
    readonly property var widgets: ["center", "workspaces", "window", "player", "tray", "stats", "clipboard", "volume", "clock"]
    // A malformed external edit must not remove or duplicate a widget.
    readonly property var panelOrder: Array.isArray(panel.order) && panel.order.length === widgets.length
        && widgets.every(key => panel.order.includes(key)) ? panel.order : widgets
    readonly property bool previewing: !!draft && ("theme" in draft || "palette" in draft
        || "language" in draft || "panel" in draft)

    // The editor stages a delta. Quick controls commit immediately.
    function change(patch) {
        if (!writable) return
        const next = Object.assign({}, draft, patch)
        const baseline = Object.assign({ theme: "dark", language: "", wallpapers: {}, animations: {},
            toolkits: {}, panel: {}, hidePanelPopups: false, behavior: {}, notifications: {}, hyprland: {},
            appearanceProfiles: emptyProfiles }, saved)
        // A profile may carry inactive window values for later reactivation.
        if (!saved.hyprland && !next.appearanceProfiles && next.hyprland?.enabled === false) delete next.hyprland
        if (!saved.sync && next.sync && !Object.values(next.sync).some(Boolean)) delete next.sync
        for (const key of Object.keys(next))
            if (JSON.stringify(next[key]) === JSON.stringify(baseline[key])) delete next[key]
        draft = Object.keys(next).length ? next : null
        warning = ""
        if (!draft) error = ""
        if (!editor) apply()
    }

    function cancel() {
        draft = null
        conflict = false
        if (ready) error = ""
    }

    function apply() {
        if (!ready || pending || conflict || !draft) return
        error = ""
        pending = Object.assign({}, saved, draft)
        writer.request = JSON.stringify({ baseline: sourceText, draft, colors: Theme.colors }) + "\n"
        writer.running = true
    }

    function load(data, source) {
        if (editor && draft && !pending && JSON.stringify(saved) !== JSON.stringify(data))
            conflict = true
        sourceText = source
        saved = data
        ready = true
        error = ""
    }

    function readError() {
        ready = false
        error = "Could not read settings"
    }

    Process {
        id: writer
        property string request
        command: ["/usr/bin/env", "python", "-B", Quickshell.shellPath("scripts/lunar_apply.py")]
        stdinEnabled: true
        onStarted: write(request)
        onExited: (code, status) => {
            if ([0, 5, 6, 7].includes(code) && status === 0) {
                root.saved = root.pending
                root.pending = null
                root.cancel()
                root.warning = code === 5 ? "Settings saved. Hyprland reload failed. Run hyprctl reload config-only."
                    : code === 6 ? "Settings saved. Could not update the cursor. Start a new Hyprland session."
                    : code === 7 ? "Settings saved. Hyprland reload and cursor update failed. Start a new Hyprland session."
                    : ""
                root.ready = false
                file.reload()
                return
            }
            root.pending = null
            if (!root.editor) root.cancel()
            if (code === 10) {
                root.conflict = root.editor
                file.reload()
            } else {
                root.error = code === 4 ? "Linked configuration directory. Reinstall the affected Stow package."
                    : code === 3 ? "Check settings and managed files" : "Could not save settings"
            }
        }
    }

    Process {
        running: true
        command: ["mkdir", "-p", root.dir]
        onExited: code => {
            if (code === 0) root.directoryReady = true
            else root.readError()
        }
    }

    // Staging a hard-link backup and replacing the file can generate a burst
    // of notifications. Read the final path once the replacement settles.
    Timer {
        id: refresh
        interval: 50
        onTriggered: if (!root.pending) file.reload()
    }

    FileView {
        id: file
        path: root.directoryReady ? root.dir + "/settings.json" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: if (!root.pending) refresh.restart()
        onLoadFailed: error => {
            if (error === FileViewError.FileNotFound) root.load({}, null)
            else if (path) root.readError()
        }
        onLoaded: {
            try {
                const source = text()
                const data = JSON.parse(source)
                if (!data || typeof data !== "object" || Array.isArray(data)) root.readError()
                else root.load(data, source)
            } catch (e) {
                root.readError()
            }
        }
    }
}
