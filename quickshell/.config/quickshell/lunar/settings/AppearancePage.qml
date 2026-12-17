pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../controlcenter"
import "../services"

ColumnLayout {
    id: page
    signal editPalette()
    spacing: 16

    // A miniature of the shell, also available without a running bar.
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: Math.min(230, Math.max(150, width * 0.32))
        radius: 10
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Theme.control }
            GradientStop { position: 1; color: Theme.accentMuted }
        }
        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 10
            height: 30
            radius: 5
            color: Theme.background
            Row {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 7
                Repeater {
                    model: 4
                    delegate: Rectangle {
                        required property int index
                        width: index === 0 ? 18 : 6
                        height: 6
                        radius: 3
                        color: index === 0 ? Theme.accent : Theme.muted
                    }
                }
            }
            Text {
                anchors.centerIn: parent
                text: "12:45"
                color: Theme.text
                font.family: "monospace"
                font.pixelSize: 11
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "♫   ◴   ◉"
                color: Theme.secondary
                font.pixelSize: 12
            }
        }
        Rectangle {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: 20
            width: Math.min(parent.width * 0.78, 368)
            height: Math.min(parent.height - 64, 122)
            radius: 8
            color: Theme.surface
            border.color: Theme.accent
            Column {
                anchors.centerIn: parent
                spacing: 12
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "L U N A R"
                    color: Theme.text
                    font.pixelSize: 16
                    font.family: "monospace"
                    font.bold: true
                }
                Row {
                    spacing: 6
                    Repeater {
                        model: [Theme.control, Theme.muted, Theme.accent, Theme.success, Theme.warning, Theme.error]
                        delegate: Rectangle {
                            required property color modelData
                            width: 22
                            height: 12
                            radius: 4
                            color: modelData
                        }
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        ThemeTile { mode: "light"; title: I18n.t("Light"); preview: Theme.light; implicitHeight: 116 }
        ThemeTile { mode: "dark"; title: I18n.t("Dark"); preview: Theme.dark; implicitHeight: 116 }
        ThemeTile { mode: "user"; title: I18n.t("Custom"); preview: Theme.user; implicitHeight: 116 }
    }

    ActionButton {
        Layout.alignment: Qt.AlignRight
        text: I18n.t("Edit palette") + "  →"
        onClicked: page.editPalette()
    }
}
