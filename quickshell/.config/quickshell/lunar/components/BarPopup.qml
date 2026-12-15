import QtQuick
import Quickshell
import Quickshell.Hyprland
import "../services"

PopupWindow {
    id: popup

    required property var barWindow
    property bool open: false
    property real centerX: 0
    property int preferredWidth: 560
    property int preferredHeight: 760
    default property alias body: card.data
    signal requestClose()

    anchor.window: barWindow
    anchor.rect.x: Math.round(Math.max(12, Math.min(centerX - width / 2, barWindow.width - width - 12)))
    anchor.rect.y: barWindow.height + 8
    implicitWidth: barWindow.screen ? Math.min(preferredWidth, barWindow.screen.width - 24) : preferredWidth
    implicitHeight: barWindow.screen
        ? Math.min(preferredHeight, barWindow.screen.height - barWindow.height - 24) : preferredHeight
    visible: open || card.opacity > 0.01
    color: "transparent"

    HyprlandFocusGrab {
        windows: [popup, popup.barWindow]
        active: popup.open && !popup.barWindow.hold
        onCleared: if (popup.open && !popup.barWindow.hold) popup.requestClose()
    }

    Rectangle {
        id: card
        anchors.fill: parent
        anchors.margins: 1
        radius: 11
        color: Theme.background
        border.width: 1
        border.color: Theme.border
        enabled: popup.open
        opacity: popup.open ? 1 : 0
        scale: popup.open ? 1 : 0.97
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }
}
