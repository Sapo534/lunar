import QtQuick
import QtQuick.Layouts
import "../services"

Rectangle {
    id: r
    property string title: ""
    property string subtitle: ""
    property string leading: ""
    property string trailing: ""
    property bool highlighted: false
    property bool selected: false
    signal clicked()
    signal doubleClicked()
    signal secondaryClicked()

    implicitHeight: 42
    radius: 6
    color: m.containsMouse ? Theme.hover : Theme.surface
    border.width: 1
    border.color: highlighted ? Theme.accent : selected ? Theme.muted : Theme.border

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 11
        anchors.rightMargin: 11
        spacing: 8

        Text {
            visible: r.leading !== ""
            text: r.leading
            font.family: "Noto Color Emoji"
            font.pixelSize: 13
            Layout.alignment: Qt.AlignVCenter
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1

            Text {
                Layout.fillWidth: true
                text: r.title
                textFormat: Text.PlainText
                color: Theme.text
                font.family: "monospace"
                font.pixelSize: 11
                elide: Text.ElideRight
            }
            Text {
                Layout.fillWidth: true
                visible: r.subtitle !== ""
                text: r.subtitle
                textFormat: Text.PlainText
                color: Theme.muted
                font.family: "monospace"
                font.pixelSize: 9
                elide: Text.ElideRight
            }
        }

        Text {
            text: r.trailing
            color: Theme.muted
            font.family: "monospace"
            font.pixelSize: 10
        }
    }

    MouseArea {
        id: m
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: mouse => mouse.button === Qt.RightButton ? r.secondaryClicked() : r.clicked()
        onDoubleClicked: mouse => {
            if (mouse.button === Qt.LeftButton) r.doubleClicked()
        }
    }
}
