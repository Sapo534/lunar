import QtQuick
import QtQuick.Controls.Basic
import "../services"

AbstractButton {
    id: button
    property bool primary: false
    property bool navigation: false
    readonly property bool filled: primary && enabled
    implicitWidth: contentItem.implicitWidth + 32
    implicitHeight: navigation ? 42 : 36
    hoverEnabled: true
    opacity: enabled ? 1 : 0.5
    Accessible.name: text
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    background: Rectangle {
        radius: 7
        color: button.filled ? Theme.accent : button.down || button.hovered ? Theme.hover
             : button.navigation && !button.checked ? "transparent" : Theme.control
        border.width: button.visualFocus || button.checked ? 1 : 0
        border.color: Theme.accent
    }

    contentItem: Text {
        text: button.text
        textFormat: Text.PlainText
        color: button.filled ? Theme.accentText : button.checked ? Theme.accent : Theme.text
        horizontalAlignment: button.navigation ? Text.AlignLeft : Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        leftPadding: button.navigation ? 14 : 0
        font.family: "monospace"
        font.pixelSize: 13
        font.bold: button.filled || button.checked
        elide: Text.ElideRight
    }
}
