pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: page
    required property var catalog
    signal refresh()
    readonly property var options: Preferences.toolkits
    readonly property var fonts: visible ? Qt.fontFamilies().filter(name => /^[\w .+()\u0080-\uffff-]{1,128}$/.test(name)) : []
    readonly property var icons: catalog.icons
    readonly property var cursors: catalog.cursors
    readonly property string family: options.font ?? "Sans Serif"
    readonly property string cursor: options.cursor || cursors[0] || ""
    readonly property bool managingCursor: options.cursorEnabled === true || !!options.hyprcursor
    spacing: 12
    enabled: Preferences.writable

    function update(key, value) {
        const next = Object.assign({}, options)
        next[key] = value
        if (next.cursorEnabled) {
            next.cursor = next.cursor || cursor
            next.cursorSize = next.cursorSize ?? 24
        }
        Preferences.change({ toolkits: next })
    }

    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Sync GTK 3 and 4")
            active: page.options.gtk === true
            onSelected: value => page.update("gtk", value)
        }
        SwitchRow {
            text: I18n.t("Sync Qt 6 via qt6ct")
            active: page.options.qt === true
            onSelected: value => page.update("qt", value)
        }
        Hint {
            text: I18n.t("Sync the palette, font and icons. Existing personal GTK CSS or qt6ct files block saving.")
        }
    }
    Panel {
        Layout.fillWidth: true
        Hint { text: I18n.t("Interface font") }
        Choice {
            Accessible.name: I18n.t("Interface font")
            model: page.fonts
            currentIndex: page.fonts.indexOf(page.family)
            displayText: page.family
            onActivated: index => page.update("font", page.fonts[index])
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: 8
            Layout.bottomMargin: 8
            text: "Lunar  ·  Aa Бб 0123456789"
            color: Theme.text
            font.family: page.family
            font.pointSize: page.options.fontSize ?? 11
            elide: Text.ElideRight
        }
        ValueSlider {
            label: I18n.t("Font size")
            value: page.options.fontSize ?? 11
            minimum: 8
            maximum: 24
            unit: " pt"
            onEdited: next => page.update("fontSize", next)
        }
        Hint { text: I18n.t("Icon theme") }
        Choice {
            Accessible.name: I18n.t("Icon theme")
            model: [I18n.t("System default")].concat(page.icons)
            currentIndex: page.icons.indexOf(page.options.icons) + 1
            displayText: page.options.icons || I18n.t("System default")
            onActivated: index => page.update("icons", page.icons[index - 1] ?? "")
        }
    }
    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Set Xcursor theme")
            enabled: !!page.cursor || active
            active: page.options.cursorEnabled === true
            onSelected: value => page.update("cursorEnabled", value)
        }
        Choice {
            Accessible.name: I18n.t("Cursor theme")
            model: page.cursors
            enabled: page.options.cursorEnabled === true && page.cursors.length > 0
            currentIndex: page.cursors.indexOf(page.cursor)
            displayText: page.cursor || I18n.t("No cursor themes found")
            onActivated: index => page.update("cursor", page.cursors[index])
        }
        Hint { text: I18n.t("Hyprcursor theme") }
        Choice {
            Accessible.name: I18n.t("Hyprcursor theme")
            model: [I18n.t("System default")].concat(page.catalog.hyprcursors)
            currentIndex: page.catalog.hyprcursors.indexOf(page.options.hyprcursor) + 1
            displayText: page.options.hyprcursor || I18n.t("System default")
            onActivated: index => page.update("hyprcursor", page.catalog.hyprcursors[index - 1] ?? "")
        }
        ValueSlider {
            enabled: page.managingCursor
            label: I18n.t("Cursor size")
            minimum: 16
            maximum: 64
            value: page.options.cursorSize ?? 24
            unit: " px"
            onEdited: next => page.update("cursorSize", next)
        }
        Hint {
            text: I18n.t("Hyprcursor takes priority in Hyprland. Some apps need a restart. Disable both themes and apply to restore the previous cursor.")
        }
        Hint {
            visible: page.managingCursor && !!page.catalog.cursorOverrides?.length
            color: Theme.warning
            text: I18n.t("hardware.lua may override your cursor at login: %1").arg((page.catalog.cursorOverrides ?? []).join(", "))
        }
    }
    GridLayout {
        Layout.fillWidth: true
        columns: page.width < 440 ? 1 : 2
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Refresh")
            onClicked: page.refresh()
        }
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Reset desktop styles")
            enabled: Object.keys(page.options).length > 0
            onClicked: Preferences.change({ toolkits: {} })
        }
    }
}
