import QtQuick
import Quickshell
import Quickshell.Io
import "services"
import "settings"

ShellRoot {
    Component.onCompleted: Preferences.editor = true
    PreviewClient { id: preview }
    SettingsWindow {
        id: window
        previewConnected: preview.connected
    }

    IpcHandler {
        target: "settings"
        function show(): void {
            window.show()
            window.raise()
            window.requestActivate()
        }
    }
}
