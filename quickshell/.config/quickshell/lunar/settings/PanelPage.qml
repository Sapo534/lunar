pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    enabled: Preferences.writable

    function update(key, value, fallback) {
        const next = Object.assign({}, Preferences.panel)
        if (JSON.stringify(value) === JSON.stringify(fallback)) delete next[key]
        else next[key] = value
        Preferences.change({ panel: next })
    }

    Panel {
        Layout.fillWidth: true
        Repeater {
            model: [
                { key: "edge", label: "Panel position", values: ["top", "bottom"], names: ["Top", "Bottom"] },
                { key: "indicator", label: "Workspace indicators", values: ["numbers", "dots", "names"],
                  names: ["Numbers", "Dots", "Workspace names"] },
                { key: "title", label: "Active window", values: ["both", "app", "title"],
                  names: ["Application and title", "Application only", "Title only"] }
            ]
            delegate: ColumnLayout {
                id: option
                required property var modelData
                Layout.fillWidth: true
                Hint { text: I18n.t(option.modelData.label) }
                Choice {
                    Accessible.name: I18n.t(option.modelData.label)
                    model: option.modelData.names.map(name => I18n.t(name))
                    currentIndex: Math.max(0, option.modelData.values.indexOf(Preferences.panel[option.modelData.key]))
                    onActivated: index => page.update(option.modelData.key, option.modelData.values[index],
                                                       option.modelData.values[0])
                }
            }
        }
    }
    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Hide other panel menus during screen sharing")
            active: (Preferences.draft?.hidePanelPopups ?? Preferences.saved.hidePanelPopups) === true
            onSelected: value => Preferences.change({ hidePanelPopups: value })
        }
        Hint {
            text: I18n.t("Clipboard history is always hidden with Lunar’s Hyprland rules. Share a workspace to avoid black boxes. Changes take effect on Apply.")
        }
    }
    Panel {
        Layout.fillWidth: true
        Hint {
            text: I18n.t("Drag widgets or use the arrows. The first widget appears on the left.")
        }
        WidgetOrder {
            Layout.fillWidth: true
            order: Preferences.panelOrder
            onReordered: next => page.update("order", next, Preferences.widgets)
        }
    }
    ActionButton {
        Layout.alignment: Qt.AlignRight
        text: I18n.t("Reset panel")
        onClicked: Preferences.change({ panel: {}, hidePanelPopups: false })
    }
}
