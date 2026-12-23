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
        function vpn(section: string): void {
            window.openVpn(section)
            show()
        }
        function show(): void {
            window.show()
            window.raise()
            window.requestActivate()
        }
    }
}
