import QtQuick
import QtQuick.Controls.Basic
import "../services"

Button {
    id: button

    required property string glyph
    property bool active: false

    implicitWidth: 36
    implicitHeight: 36
    padding: 0
    hoverEnabled: true
    display: AbstractButton.IconOnly
    icon.source: Qt.resolvedUrl("../icons/" + glyph + ".svg")
    icon.width: 20
    icon.height: 20
    icon.color: active ? Theme.accentText : (hovered ? Theme.text : Theme.secondary)
    opacity: enabled ? 1 : 0.4
    Accessible.name: text
    ToolTip.text: text
    ToolTip.delay: 450
    ToolTip.visible: hovered && !pressed

    background: Rectangle {
        radius: 7
        color: button.active ? Theme.accent : (button.hovered || button.down ? Theme.hover : Theme.control)
        border.width: button.visualFocus ? 1 : 0
        border.color: Theme.muted
    }

    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
