import QtQuick
import QtQuick.Controls.Basic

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
    icon.color: active ? "#111111" : (hovered ? "#ffffff" : "#bcbcbc")
    opacity: enabled ? 1 : 0.4
    Accessible.name: text
    ToolTip.text: text
    ToolTip.delay: 450
    ToolTip.visible: hovered && !pressed

    background: Rectangle {
        radius: 7
        color: button.active ? "#eeeeee" : button.down ? "#383838"
             : button.hovered ? "#292929" : "#1c1c1c"
        border.width: button.visualFocus ? 1 : 0
        border.color: "#888888"
    }

    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
