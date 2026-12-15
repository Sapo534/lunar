import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell.Services.Pipewire
import "../components"
import "../services"

BarPopup {
    preferredWidth: 142
    preferredHeight: 246

    component Channel: ColumnLayout {
        id: channel
        required property var node
        required property string glyph
        required property string label
        readonly property var audio: node?.audio ?? null
        readonly property bool muted: audio?.muted ?? false

        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 9
        enabled: audio !== null

        Text {
            Layout.alignment: Qt.AlignHCenter
            text: channel.audio ? Math.round(channel.audio.volume * 100) + "%" : "—"
            color: channel.muted ? Theme.muted : Theme.text
            font.family: "monospace"
            font.pixelSize: 11
        }

        Controls.Slider {
            id: slider
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 36
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            orientation: Qt.Vertical
            padding: 0
            wheelEnabled: true
            stepSize: 0.01
            value: channel.audio?.volume ?? 0
            Accessible.name: channel.label
            onMoved: if (channel.audio) channel.audio.volume = value

            background: Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                implicitWidth: 16
                width: 16
                height: slider.height
                radius: 8
                color: Theme.track

                Rectangle {
                    anchors.bottom: parent.bottom
                    width: parent.width
                    height: slider.position * parent.height
                    radius: 8
                    color: channel.muted ? Theme.muted : Theme.accent
                }
            }
            handle: Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                y: slider.visualPosition * (slider.availableHeight - height)
                width: 24
                height: 6
                radius: 3
                color: slider.pressed ? Theme.text : Theme.secondary
                border.color: Theme.background
            }
        }

        IconButton {
            Layout.alignment: Qt.AlignHCenter
            glyph: channel.glyph + (channel.muted ? "-muted" : "")
            text: I18n.t(channel.muted ? "Unmute" : "Mute") + ": "
                  + (channel.node?.description || channel.label)
            active: channel.muted
            onClicked: if (channel.audio) channel.audio.muted = !channel.muted
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 15
        spacing: 12

        Channel { node: Pipewire.defaultAudioSink; glyph: "speaker"; label: I18n.t("Audio output") }
        Rectangle { Layout.preferredWidth: 1; Layout.fillHeight: true; color: Theme.border }
        Channel { node: Pipewire.defaultAudioSource; glyph: "mic"; label: I18n.t("Microphone") }
    }
}
