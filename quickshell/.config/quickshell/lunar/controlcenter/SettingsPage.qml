import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    spacing: 8

    Text {
        text: I18n.t("INTERFACE LANGUAGE")
        color: "#777777"
        font.family: "monospace"
        font.letterSpacing: 1.4
        font.pixelSize: 9
    }

    Repeater {
        model: I18n.languages
        delegate: ListRow {
            required property var modelData
            Layout.fillWidth: true
            title: modelData.name
            highlighted: I18n.language === modelData.code
            trailing: highlighted ? "✓" : ""
            onClicked: I18n.select(modelData.code)
        }
    }

    Item { Layout.fillHeight: true }
}
