import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import "../services"

AbstractButton {
    id: tile
    required property string mode
    required property string title
    required property var preview
    readonly property bool current: Theme.mode === mode

    Layout.fillWidth: true
    Layout.preferredWidth: 1
    implicitHeight: 90
    hoverEnabled: true
    Accessible.name: title
    Accessible.checked: current
    enabled: Preferences.writable
    onClicked: Preferences.change({ theme: mode })
    HoverHandler { cursorShape: Qt.PointingHandCursor }

    background: Rectangle {
        radius: 7
        color: tile.hovered ? Theme.hover : Theme.surface
        border.color: tile.current || tile.visualFocus ? Theme.accent : Theme.border
    }

    contentItem: ColumnLayout {
        spacing: 6
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 6
            Layout.bottomMargin: 0
            color: tile.preview.background
            border.color: tile.preview.border
            radius: 4

            RowLayout {
                anchors.fill: parent
                anchors.margins: 8
                spacing: 7
                Rectangle {
                    Layout.preferredWidth: 15
                    Layout.fillHeight: true
                    color: tile.preview.control
                    radius: 3
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 4
                        width: 7; height: 7; radius: 2
                        color: tile.preview.accent
                    }
                }
                Column {
                    Layout.fillWidth: true
                    spacing: 5
                    Rectangle { width: parent.width * 0.6; height: 4; radius: 2; color: tile.preview.text }
                    Rectangle { width: parent.width; height: 3; radius: 2; color: tile.preview.muted }
                    Rectangle { width: parent.width * 0.36; height: 8; radius: 2; color: tile.preview.accent }
                }
            }
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            Layout.bottomMargin: 8
            text: (tile.current ? "✓  " : "") + tile.title
            color: Theme.text
            font.family: "monospace"
            font.pixelSize: Preferences.editor ? 13 : 11
        }
    }
}
