import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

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
                text: I18n.t("SYSTEM MONITOR")
                color: Theme.text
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
