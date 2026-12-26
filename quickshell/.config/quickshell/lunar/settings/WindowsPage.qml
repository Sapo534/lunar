pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    enabled: Preferences.writable
    readonly property var defaults: ({
        enabled: false, border: 2, gapsIn: 3, gapsOut: 10, rounding: 5,
        activeOpacity: 100, inactiveOpacity: 90, shadow: true, shadowRange: 6,
        blur: true, blurSize: 11, blurPasses: 3
    })
    readonly property var style: Object.assign({}, defaults, Preferences.hyprland)
    readonly property var behavior: Preferences.behavior

    function update(key, value) {
        const next = Object.assign({}, style)
        next[key] = value
        Preferences.change({ hyprland: next })
    }

    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Manage window behavior")
            active: !!page.behavior.layout
            onSelected: value => Preferences.change({ behavior: value ? { layout: "dwindle", followMouse: 1 } : {} })
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: !!page.behavior.layout
            Hint { text: I18n.t("Window layout") }
            Choice {
                Accessible.name: I18n.t("Window layout")
                model: [I18n.t("Dwindle (split tiles)"), I18n.t("Master (main window and stack)")]
                currentIndex: page.behavior.layout === "master" ? 1 : 0
                onActivated: index => Preferences.change({ behavior: {
                    layout: index ? "master" : "dwindle", followMouse: page.behavior.followMouse
                } })
            }
            SwitchRow {
                text: I18n.t("Focus follows the pointer")
                active: page.behavior.followMouse === 1
                onSelected: value => Preferences.change({ behavior: {
                    layout: page.behavior.layout, followMouse: value ? 1 : 0
                } })
            }
        }
    }

    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Manage Hyprland appearance")
            active: page.style.enabled === true
            onSelected: value => page.update("enabled", value)
        }
        Text {
            Layout.fillWidth: true
            text: I18n.t("Apply reloads the Hyprland configuration automatically. Turn off management and apply to restore the defaults.")
            color: Theme.secondary
            font.family: "monospace"
            font.pixelSize: 12
            wrapMode: Text.Wrap
        }
    }

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 160
        radius: 8
        color: Theme.accentMuted
        RowLayout {
            anchors.fill: parent
            anchors.margins: 6 + page.style.gapsOut / 2
            spacing: page.style.gapsIn
            Repeater {
                model: 2
                delegate: Rectangle {
                    required property int index
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: page.style.rounding / 2
                    border.width: page.style.border
                    border.color: index === 0 ? Theme.accent : Theme.border
                    color: Theme.surface
                    opacity: (index === 0 ? page.style.activeOpacity : page.style.inactiveOpacity) / 100
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width * 0.45
                        height: 6
                        radius: 3
                        color: Theme.muted
                    }
                }
            }
        }
    }

    Panel {
        Layout.fillWidth: true
        enabled: page.style.enabled === true
        opacity: enabled ? 1 : 0.55
        Repeater {
            model: [
                { key: "border", label: "Border width", max: 10 },
                { key: "gapsIn", label: "Inner gaps", max: 30 },
                { key: "gapsOut", label: "Outer gaps", max: 60 },
                { key: "rounding", label: "Corner radius", max: 40 },
                { key: "activeOpacity", label: "Active opacity", min: 20, max: 100, unit: "%" },
                { key: "inactiveOpacity", label: "Inactive opacity", min: 20, max: 100, unit: "%" },
                { key: "shadowRange", label: "Shadow range", min: 1, max: 50, toggle: "shadow", title: "Shadows" },
                { key: "blurSize", label: "Blur size", min: 1, max: 20, toggle: "blur", title: "Blur" },
                { key: "blurPasses", label: "Blur passes", min: 1, max: 5, toggle: "blur", unit: "" }
            ]
            delegate: ColumnLayout {
                id: setting
                required property var modelData
                Layout.fillWidth: true
                spacing: 2
                SwitchRow {
                    visible: !!setting.modelData.title
                    text: I18n.t(setting.modelData.title ?? "")
                    active: page.style[setting.modelData.toggle] === true
                    onSelected: value => page.update(setting.modelData.toggle, value)
                }
                ValueSlider {
                    visible: !setting.modelData.toggle || !!page.style[setting.modelData.toggle]
                    label: I18n.t(setting.modelData.label)
                    minimum: setting.modelData.min ?? 0
                    maximum: setting.modelData.max
                    unit: setting.modelData.unit ?? " px"
                    value: page.style[setting.modelData.key]
                    onEdited: next => page.update(setting.modelData.key, next)
                }
            }
        }
        ActionButton {
            Layout.alignment: Qt.AlignRight
            text: I18n.t("Reset window settings")
            onClicked: Preferences.change({ hyprland: Object.assign({}, page.defaults, { enabled: true }) })
        }
    }
}
