import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: row
    required property string label
    required property real value
    required property real maximum
    property real minimum: 0
    property int step: 1
    property string unit: ""
    signal edited(int next)
    Layout.fillWidth: true
    spacing: 2
    RowLayout {
        Layout.fillWidth: true
        Hint { text: row.label; color: Theme.text }
        Text {
            text: row.value + row.unit
            font.family: "monospace"
            font.pixelSize: 12
            color: Theme.accent
        }
    }
    Sld {
        Layout.fillWidth: true
        Accessible.name: row.label
        from: row.minimum
        to: row.maximum
        stepSize: row.step
        value: row.value
        onMoved: row.edited(Math.round(value))
    }
}
