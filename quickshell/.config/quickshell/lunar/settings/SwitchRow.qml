import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import "../services"

Controls.Switch {
    id: control
    required property bool active
    signal selected(bool value)
    Layout.fillWidth: true
    implicitHeight: Math.max(38, contentItem.implicitHeight + 8)
    checked: active
    onToggled: selected(checked)
    leftPadding: 0
    rightPadding: 0
    hoverEnabled: true
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    contentItem: Text {
        rightPadding: 56
        verticalAlignment: Text.AlignVCenter
        text: control.text
        font.family: "monospace"
        font.pixelSize: 13
        color: Theme.text
        wrapMode: Text.Wrap
    }

    indicator: Rectangle {
        x: control.width - width
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 42
        implicitHeight: 24
        radius: 12
        color: control.checked ? Theme.accent : Theme.control
        border.color: control.visualFocus || control.hovered ? Theme.text : Theme.border
        Rectangle {
            x: control.checked ? 22 : 4
            y: 4
            width: 16
            height: 16
            radius: 8
            color: control.checked ? Theme.accentText : Theme.muted
        }
    }
}
