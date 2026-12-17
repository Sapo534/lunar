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
    property var draft: null
    property var pending: null
    property bool conflict: false
    property string error: ""
    readonly property bool writable: ready && !pending && !conflict && (editor || !draft)
    readonly property string language: draft?.language ?? saved.language ?? ""
    readonly property string theme: draft?.theme ?? saved.theme ?? "dark"
    readonly property var palette: draft?.palette ?? saved.palette ?? null

    // The editor stages a delta. Quick controls commit immediately.
    function change(patch) {
        if (!writable) return
        const next = Object.assign({}, draft, patch)
        const baseline = Object.assign({ theme: "dark", language: "" }, saved)
        for (const key of Object.keys(next))
            if (JSON.stringify(next[key]) === JSON.stringify(baseline[key])) delete next[key]
        draft = Object.keys(next).length ? next : null
        if (!editor) apply()
    }

    function cancel() {
        draft = null
        conflict = false
        if (ready) error = ""
    }

    function apply() {
        if (!ready || pending || conflict || !draft) return
        pending = Object.assign({}, saved, draft)
        file.setText(JSON.stringify(pending, null, 2) + "\n")
    }

    function load(data) {
        if (editor && draft && !pending && JSON.stringify(saved) !== JSON.stringify(data))
            conflict = true
        saved = data
        ready = true
        error = ""
    }

    function readError() {
        ready = false
        error = "Could not read settings"
    }

    Process {
        running: true
        command: ["mkdir", "-p", root.dir]
        onExited: code => {
            if (code === 0) root.directoryReady = true
            else root.readError()
        }
    }

    FileView {
        id: file
        path: root.directoryReady ? root.dir + "/settings.json" : ""
        watchChanges: true
        atomicWrites: true
        printErrors: false
        onFileChanged: if (!root.pending) reload()
        onLoadFailed: error => {
            if (error === FileViewError.FileNotFound) root.load({})
            else if (path) root.readError()
        }
        onLoaded: {
            try {
                const data = JSON.parse(text())
                if (!data || typeof data !== "object" || Array.isArray(data)) root.readError()
                else root.load(data)
            } catch (e) {
                root.readError()
            }
        }
        onSaved: {
            root.saved = root.pending
            root.pending = null
            root.cancel()
        }
        onSaveFailed: {
            root.pending = null
            if (!root.editor) root.cancel()
            root.error = "Could not save settings"
        }
    }
}
