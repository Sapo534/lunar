pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property string dir: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/lunar"
    property bool ready: false
    property alias language: config.language
    property alias theme: config.theme

    Process {
        running: true
        command: ["mkdir", "-p", root.dir]
        onExited: code => root.ready = code === 0
    }

    JsonAdapter {
        id: config
        property string language: ""
        property string theme: "dark"
    }

    FileView {
        path: root.ready ? root.dir + "/settings.json" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onAdapterUpdated: if (path) writeAdapter()
        adapter: config
    }
}
