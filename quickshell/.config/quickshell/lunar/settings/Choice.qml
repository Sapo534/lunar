import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import "../services"

Controls.ComboBox {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.preferredWidth: 180
    implicitHeight: 36
    font.family: "monospace"
    font.pixelSize: 13
    palette.button: Theme.control
    palette.buttonText: Theme.text
    palette.base: Theme.surface
    palette.text: Theme.text
    palette.window: Theme.surface
    palette.windowText: Theme.text
    palette.highlight: Theme.accent
    palette.highlightedText: Theme.accentText
}
