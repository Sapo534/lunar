import QtQuick
import "../services"

Rectangle {
    id: f
    property alias text: input.text
    property string placeholder: ""
    property alias maxLength: input.maximumLength
    property alias horizontalAlignment: input.horizontalAlignment
    property alias echoMode: input.echoMode
    signal accepted()

    function clear() { input.text = "" }
    function paste() { input.paste() }
    function focusInput() { input.forceActiveFocus() }

    implicitHeight: 28
    implicitWidth: 80
    radius: 5
    color: Theme.control
    border.width: 1
    border.color: input.activeFocus ? Theme.accent : Theme.border

    TextInput {
        id: input
        onFocusChanged: {
            if (!focus) return
            for (let item = f.parent; item; item = item.parent) {
                const popup = item as BarPopup
                if (popup) {
                    popup.editor = input
                    break
                }
            }
        }
        anchors.fill: parent
        anchors.leftMargin: 8
        anchors.rightMargin: 8
        verticalAlignment: TextInput.AlignVCenter
        color: Theme.text
        selectionColor: Theme.accent
        selectedTextColor: Theme.accentText
        selectByMouse: true
        clip: true
        font.family: "monospace"
        font.pixelSize: 11
        onAccepted: f.accepted()
    }

    Text {
        anchors.left: input.left
        anchors.verticalCenter: parent.verticalCenter
        visible: input.text === ""
        text: f.placeholder
        color: Theme.muted
        font.family: "monospace"
        font.pixelSize: 11
    }
}
