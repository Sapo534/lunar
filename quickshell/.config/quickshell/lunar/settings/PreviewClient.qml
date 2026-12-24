import QtQuick
import Quickshell.Io
import "../services"

Socket {
    id: client
    path: Preferences.previewPath
    property double retryAfter: 0

    function send() {
        if (!connected) return
        // The panel only needs the applied visual values, never the profile library.
        const preview = Preferences.draft && Object.assign({}, Preferences.draft)
        if (preview) delete preview.appearanceProfiles
        write(JSON.stringify(preview) + "\n")
        flush()
    }

    function updatePreview() {
        if (connected) send()
        // An absent shell must not cause a connection attempt per slider tick.
        else if (path && Preferences.draft && Date.now() >= retryAfter) {
            retryAfter = Date.now() + 2000
            connected = true
        }
    }

    onConnectionStateChanged: if (connected) send()

    property Connections updates: Connections {
        target: Preferences
        function onDraftChanged() { client.updatePreview() }
    }
}
