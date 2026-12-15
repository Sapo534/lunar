import QtQuick
import "../services"

Rectangle {
    id: b
    property string label: ""
    property bool active: false
    signal clicked()

    implicitHeight: 28
    implicitWidth: t.implicitWidth + 22
    radius: 5
    color: active ? Theme.accent : (m.containsMouse ? Theme.hover : Theme.control)
    border.width: 1
    border.color: Theme.border

    Text {
        id: t
        anchors.centerIn: parent
        text: b.label
        color: b.active ? Theme.accentText : Theme.text
        font.family: "monospace"
        font.pixelSize: 10
    }

    MouseArea {
        id: m
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: b.clicked()
    }
}
