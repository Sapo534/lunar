pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: editor

    property string role: "accent"
    readonly property string hex: Theme.user[role]
    spacing: 8

    RowLayout {
        Layout.fillWidth: true
        Text {
            Layout.fillWidth: true
            text: I18n.t("CUSTOM PALETTE")
            color: Theme.muted
            font.family: "monospace"
            font.pixelSize: 12
            elide: Text.ElideRight
        }
        ActionButton {
            text: I18n.t("Reset palette")
            onClicked: {
                editor.forceActiveFocus()
                Theme.reset()
            }
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: editor.width < 470 ? 1 : 2
        columnSpacing: 10
        rowSpacing: 10

        Repeater {
            model: [
                { key: "background", label: "Background" }, { key: "surface", label: "Surface" },
                { key: "control", label: "Controls" }, { key: "border", label: "Borders" },
                { key: "text", label: "Text" }, { key: "muted", label: "Muted text" },
                { key: "accent", label: "Accent" }, { key: "success", label: "Success" },
                { key: "warning", label: "Warning" }, { key: "error", label: "Error" }
            ]
            delegate: ActionButton {
                id: swatch
                required property var modelData
                readonly property string hex: Theme.user[modelData.key]
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                implicitHeight: 44
                checked: editor.role === modelData.key
                text: I18n.t(modelData.label)
                onClicked: {
                    editor.forceActiveFocus()
                    editor.role = modelData.key
                }

                contentItem: RowLayout {
                    spacing: 10
                    Rectangle {
                        Layout.leftMargin: 12
                        implicitWidth: 23
                        implicitHeight: 23
                        radius: 4
                        color: swatch.hex
                        border.color: Qt.alpha(Theme.text, 0.18)
                    }
                    Text {
                        Layout.fillWidth: true
                        text: swatch.text
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 13
                        elide: Text.ElideRight
                    }
                    Text {
                        Layout.rightMargin: 12
                        visible: swatch.width > 275
                        text: swatch.hex.toUpperCase()
                        color: Theme.muted
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                }
            }
        }
    }

    Panel {
        Layout.fillWidth: true
        RowLayout {
            Layout.fillWidth: true
            spacing: 16
            ColumnLayout {
                Layout.fillWidth: false
                spacing: 6
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 44
                    radius: 5
                    color: editor.hex
                    border.color: Theme.border
                }
                Rectangle {
                    implicitWidth: 108
                    implicitHeight: 36
                    radius: 5
                    color: Theme.control
                    border.color: !hexInput.valid ? Theme.error : hexInput.activeFocus ? Theme.accent : Theme.border

                    TextInput {
                        id: hexInput
                        readonly property string normalized: text.startsWith("#") ? text : "#" + text
                        readonly property bool valid: Theme.valid(normalized)
                        anchors.fill: parent
                        horizontalAlignment: TextInput.AlignHCenter
                        verticalAlignment: TextInput.AlignVCenter
                        selectByMouse: true
                        maximumLength: 7
                        color: Theme.text
                        selectionColor: Theme.accent
                        selectedTextColor: Theme.accentText
                        font.family: "monospace"
                        font.pixelSize: 14
                        Accessible.name: "HEX"
                        onTextEdited: if (valid) Theme.setColor(editor.role, normalized)
                        onAccepted: if (valid) editor.forceActiveFocus()
                        Keys.onEscapePressed: editor.forceActiveFocus()
                    }
                    Binding {
                        target: hexInput
                        property: "text"
                        value: editor.hex.toUpperCase()
                        when: !hexInput.activeFocus
                        restoreMode: Binding.RestoreNone
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Repeater {
                    model: ["R", "G", "B"]
                    delegate: RowLayout {
                        id: channel
                        required property int index
                        required property string modelData
                        readonly property int offset: 1 + index * 2
                        Layout.fillWidth: true
                        spacing: 6
                        Text {
                            text: channel.modelData
                            color: Theme.secondary
                            font.family: "monospace"
                            font.pixelSize: 13
                        }
                        Sld {
                            id: slider
                            Layout.fillWidth: true
                            to: 255
                            stepSize: 1
                            value: parseInt(editor.hex.slice(channel.offset, channel.offset + 2), 16)
                            Accessible.name: channel.modelData
                            onMoved: {
                                const part = Math.round(value).toString(16).padStart(2, "0")
                                Theme.setColor(editor.role, editor.hex.slice(0, channel.offset)
                                    + part + editor.hex.slice(channel.offset + 2))
                            }
                        }
                        Text {
                            Layout.preferredWidth: 32
                            horizontalAlignment: Text.AlignRight
                            text: Math.round(slider.value)
                            color: Theme.text
                            font.family: "monospace"
                            font.pixelSize: 13
                        }
                    }
                }
            }
        }
    }
}
