import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "bar"
import "components"

ShellRoot {
    id: shell

    // Replace the real panels and Hyprland connection in the disposable shell.
    QtObject {
        id: compositor
        property var focusedMonitor: first
        property var activeToplevel: client
        property int mode: 0
        signal rawEvent(var event)
        function refreshToplevels() { client.lastIpcObject = {fullscreen: mode} }
    }
    QtObject {
        id: first
        property var activeWorkspace: ({toplevels: {values: [client]}})
    }
    QtObject {
        id: second
        property var activeWorkspace: ({toplevels: {values: []}})
    }
    QtObject {
        id: client
        property var monitor: first
        property var wayland: ({fullscreen: false})
        property var lastIpcObject: ({fullscreen: 0})
    }
    FloatingWindow {
        id: bar
        readonly property alias menuLayer: bar
        property bool hold: shell.hold
        property bool blockPopups: shell.blockPopups
        function popupX(center, width) { return 0 }
        function popupY(height) { return 0 }
    }
    BarPopup {
        id: menu
        barWindow: bar
        open: shell.popup !== Bar.Closed
        preferredHeight: 180
        preferredWidth: 250
        Field { id: field; anchors.centerIn: parent }
        TestEvent { id: events }
    }
    IpcHandler {
        target: "probe"
        function state(): string {
            return JSON.stringify({ready: true, blocked: shell.blockPopups, open: menu.open,
                visible: menu.visible, inLayer: menu.parent === bar.menuLayer.contentItem,
                keyboard: menu.keyboardActive, held: shell.hold,
                first: shell.targetMonitor === first})
        }
        function fullscreen(value: bool): void { client.wayland = {fullscreen: value} }
        function mode(value: int): void {
            client.wayland = null
            compositor.mode = value
            compositor.rawEvent({name: "fullscreen"})
        }
        function monitor(value: int): void { compositor.focusedMonitor = value === 1 ? first : second }
        function focus(value: bool): void { compositor.activeToplevel = value ? client : null }
        function clickField(): void { events.mouseClick(field, 16, 14, Qt.LeftButton, Qt.NoModifier, 0) }
        function clickCard(): void { events.mouseClick(menu, 16, 14, Qt.LeftButton, Qt.NoModifier, 0) }
    }
}
