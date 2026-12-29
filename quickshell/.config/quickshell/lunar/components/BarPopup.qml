import QtQuick
import Quickshell.Hyprland
import "../services"

Item {
    id: popup

    required property var barWindow
    property bool open: false
    property Item editor: null
    readonly property bool keyboardActive: open && !barWindow.hold
        && editor !== null && editor.focus && editor.visible && editor.enabled
    property real centerX: 0
    property int preferredWidth: 560
    property int preferredHeight: 760
    default property alias body: card.data
    signal requestClose()

    parent: barWindow.menuLayer.contentItem
    x: barWindow.popupX(centerX, width)
    y: barWindow.popupY(height)
    z: open ? 2 : 1
    implicitWidth: barWindow.screen ? Math.min(preferredWidth, barWindow.screen.width - 24) : preferredWidth
    implicitHeight: barWindow.screen
        ? Math.min(preferredHeight, barWindow.screen.height - barWindow.height - 24) : preferredHeight
    readonly property bool showing: open || card.opacity > 0.01
    visible: !barWindow.blockPopups && showing

    onOpenChanged: if (!open && editor) editor.focus = false

    // OnDemand alone cannot focus a field on the first click in a passive popup.
    HyprlandFocusGrab {
        windows: [popup.barWindow.menuLayer, popup.barWindow]
        active: popup.keyboardActive
        onCleared: if (popup.keyboardActive) popup.requestClose()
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
        Keys.onEscapePressed: popup.requestClose()
        TapHandler {
            acceptedButtons: Qt.AllButtons
            onPressedChanged: {
                const field = popup.editor
                if (pressed && field?.focus && !field.contains(field.mapFromItem(card, point.position)))
                    field.focus = false
            }
        }
        opacity: popup.open ? 1 : 0
        scale: popup.open ? 1 : 0.97
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
    }
}
