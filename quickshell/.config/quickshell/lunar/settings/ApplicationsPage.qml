pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    spacing: 12
    enabled: Preferences.writable

    Repeater {
        model: [
            { key: "kitty", name: "Kitty", hint: "Open a new terminal or reload the Kitty configuration." },
            { key: "wofi", name: "Wofi", hint: "Applies next time you open Wofi with Super+R or Super+Space." },
            { key: "dunst", name: "Dunst", hint: "Restart Dunst or run dunstctl reload." }
        ]
        delegate: Panel {
            id: app
            required property var modelData
            Layout.fillWidth: true
            SwitchRow {
                text: app.modelData.name
                active: Preferences.sync[app.modelData.key] === true
                onSelected: value => {
                    const sync = Object.assign({}, Preferences.sync)
                    sync[app.modelData.key] = value
                    Preferences.change({ sync })
                }
            }
            Text {
                Layout.fillWidth: true
                text: I18n.t(app.modelData.hint)
                color: Theme.secondary
                font.family: "monospace"
                font.pixelSize: 12
                wrapMode: Text.Wrap
            }
        }
    }
}
