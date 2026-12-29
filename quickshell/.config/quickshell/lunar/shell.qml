//@ pragma UseQApplication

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
    readonly property var focusedMonitor: Hyprland.focusedMonitor
    property var popupMonitor: null
    readonly property var targetMonitor: popupMonitor ?? focusedMonitor
    readonly property bool blockPopups: {
        const active = Hyprland.activeToplevel
        if (active && active.monitor === targetMonitor)
            return isFullscreen(active)
        // A layer (such as the screenshot selector) can take focus.
        return targetMonitor?.activeWorkspace?.toplevels.values.some(isFullscreen) ?? false
    }

    function isFullscreen(window) {
        // The workspace flag also includes maximized windows (IPC mode 1).
        return window.wayland?.fullscreen ?? ((window.lastIpcObject?.fullscreen & 2) !== 0)
    }

    onBlockPopupsChanged: if (blockPopups) popup = Bar.Closed
    onPopupChanged: if (popup === Bar.Closed) popupMonitor = null
    onFocusedMonitorChanged: if (!hold) popup = Bar.Closed
    onHoldChanged: if (!hold && popupMonitor !== focusedMonitor) popup = Bar.Closed

    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name === "fullscreen" && !Hyprland.activeToplevel?.wayland)
                Hyprland.refreshToplevels()
        }
    }

    // Таймер/будильники/планировщик: один на все мониторы
    ClockService { id: clockSvc }
    PreviewServer {}

    // One TUN sampler across all displays. EOF also stops it on shell crashes.
    Process {
        id: trafficCheck
        command: ["test", "-x", Quickshell.env("HOME") + "/.local/bin/xray-servers"]
        running: true
        onExited: (code, status) => {
            if (!code && !status) traffic.running = true
        }
    }
    Process {
        id: traffic
        command: [Quickshell.env("HOME") + "/.local/bin/xray-servers", "traffic", "watch"]
        stdinEnabled: true
        onExited: trafficRetry.restart()
    }
    Timer { id: trafficRetry; interval: 10000; onTriggered: trafficCheck.running = true }

    // One active popup and one GPU sampling decision across all screens.
    Binding { target: SysStats; property: "pageActive"; value: shell.popup === Bar.Monitor }

    function togglePopup(which) {
        if (blockPopups || hold) return
        popupMonitor = focusedMonitor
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
            blockPopups: shell.blockPopups
            popup: !blockPopups && (shell.targetMonitor?.name ?? Quickshell.screens[0]?.name) === modelData.name
                ? shell.popup : Bar.Closed
            onToggleRequested: which => shell.togglePopup(which)
            onCloseRequested: which => {
                if (shell.popup === which) shell.popup = Bar.Closed
            }
        }
    }
}
