import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import "../services"

PanelWindow {
    id: popup

    required property var barWindow
    property bool open: false
    property Item editor: null
    readonly property bool keyboardActive: open && !barWindow.hold
        && editor !== null && editor.focus && editor.visible && editor.enabled
    property string layerNamespace: "lunar-popup"
    property real centerX: 0
    property int preferredWidth: 560
    property int preferredHeight: 760
    default property alias body: card.data
    signal requestClose()

    // Keep popups on independent layers so capture rules never hide the bar.
    WlrLayershell.namespace: layerNamespace
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: keyboardActive ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    screen: barWindow.screen
    anchors { left: true; top: popup.barWindow.anchors.top; bottom: popup.barWindow.anchors.bottom }
    margins.left: barWindow.popupX(centerX, implicitWidth)
    margins.top: barWindow.height + 8
    margins.bottom: barWindow.height + 8
    implicitWidth: barWindow.screen ? Math.min(preferredWidth, barWindow.screen.width - 24) : preferredWidth
    implicitHeight: barWindow.screen
        ? Math.min(preferredHeight, barWindow.screen.height - barWindow.height - 24) : preferredHeight
    visible: !barWindow.blockPopups && (open || card.opacity > 0.01)
    color: "transparent"
    mask: Region {
        width: popup.open && !popup.barWindow.hold ? popup.width : 0
        height: popup.height
    }

    onOpenChanged: if (!open && editor) editor.focus = false

    HyprlandFocusGrab {
        windows: [popup, popup.barWindow]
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
