import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

Flickable {
    id: page
    signal openSettings()
    clip: true
    contentWidth: width
    contentHeight: column.implicitHeight
    boundsBehavior: Flickable.StopAtBounds

    ColumnLayout {
        id: column
        width: page.width
        spacing: 8

        SettingsHeading { text: I18n.t("THEME") }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            ThemeTile { mode: "light"; title: I18n.t("Light"); preview: Theme.light }
            ThemeTile { mode: "dark"; title: I18n.t("Dark"); preview: Theme.dark }
            ThemeTile { mode: "user"; title: I18n.t("Custom"); preview: Theme.user }
        }

        Text {
            Layout.fillWidth: true
            visible: !!Preferences.draft || !!Preferences.error || !!Preferences.warning
            text: I18n.t(Preferences.error || Preferences.warning || "Preview in Lunar Settings")
            color: Preferences.error ? Theme.error : Preferences.warning ? Theme.warning : Theme.muted
            wrapMode: Text.Wrap
            font.family: "monospace"
            font.pixelSize: 11
        }

        SettingsHeading { Layout.topMargin: 12; text: I18n.t("INTERFACE LANGUAGE") }

        Repeater {
            model: I18n.languages
            delegate: ListRow {
                required property var modelData
                Layout.fillWidth: true
                title: modelData.name
                highlighted: I18n.language === modelData.code
                enabled: Preferences.writable
                trailing: highlighted ? "✓" : ""
                onClicked: I18n.select(modelData.code)
            }
        }

        Btn {
            Layout.fillWidth: true
            Layout.topMargin: 8
            label: I18n.t("Open Lunar Settings") + "  ↗"
            onClicked: page.openSettings()
        }
    }
}
