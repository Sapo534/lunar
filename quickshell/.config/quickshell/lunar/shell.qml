import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import QtQuick
import "bar"
import "services"

ShellRoot {
    id: shell
    property int popup: Bar.Closed
    property bool hold: false   // true = меню не закрываются при потере фокуса (скриншот)

    // Таймер/будильники/планировщик: один на все мониторы
    ClockService { id: clockSvc }
    PreviewServer {}

    // One active popup and one GPU sampling decision across all screens.
    Binding { target: SysStats; property: "pageActive"; value: shell.popup === Bar.Monitor }

    function togglePopup(which) {
        popup = popup === which ? Bar.Closed : which
    }

    // qs -c lunar ipc call lunar toggleControlCenter
    IpcHandler {
        target: "lunar"
        function toggleControlCenter(): void { shell.togglePopup(Bar.Center) }
        function toggleClipboard(): void { shell.togglePopup(Bar.Clipboard) }
        function toggleMonitor(): void { shell.togglePopup(Bar.Monitor) }
        function hold(): void { shell.hold = true }
        function release(): void { shell.hold = false }
    }

    // страховка, если release не позвали
    Timer { interval: 30000; running: shell.hold; onTriggered: shell.hold = false }

    Variants {
        model: Quickshell.screens

        Bar {
            required property var modelData
            screen: modelData
            svc: clockSvc
            hold: shell.hold
            popup: (Hyprland.focusedMonitor?.name ?? Quickshell.screens[0]?.name) === modelData.name
                ? shell.popup : Bar.Closed
            onToggleRequested: which => shell.togglePopup(which)
            onCloseRequested: which => {
                if (shell.popup === which) shell.popup = Bar.Closed
            }
        }
    }
}
