import QtQuick
import QtQuick.Layouts
import "../components"

BarPopup {
    id: monitor

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 17
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                text: "SYSTEM MONITOR"
                color: "#f2f2f2"
                font.family: "monospace"
                font.bold: true
                font.letterSpacing: 1.2
                font.pixelSize: 13
            }
            Btn { label: "×"; implicitWidth: 28; onClicked: monitor.requestClose() }
        }

        MonitorPage { active: monitor.open }
    }
}
