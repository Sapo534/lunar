import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import "../services"

Controls.Popup {
    id: popup
    property string question: ""
    property var args: []
    signal confirmed(var args)
    anchors.centerIn: parent
    width: Math.min(420, parent.width - 32)
    modal: true
    focus: true
    padding: 18
    background: Rectangle { radius: 10; color: Theme.surface; border.color: Theme.warning }
    contentItem: ColumnLayout {
        spacing: 16
        Hint {
            text: popup.question
            color: Theme.warning
            font.pixelSize: 14
            maximumLineCount: 9
            elide: Text.ElideRight
        }
        RowLayout {
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Cancel")
                onClicked: popup.close()
            }
            ActionButton {
                Layout.fillWidth: true
                primary: true
                text: I18n.t("Confirm")
                onClicked: {
                    popup.close()
                    popup.confirmed(popup.args)
                }
            }
        }
    }
}
