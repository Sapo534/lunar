pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    enabled: Preferences.writable
    readonly property var style: Preferences.notifications
    readonly property var corners: ["top-right", "top-left", "bottom-right", "bottom-left"]

    function update(key, value) {
        const next = Object.assign({}, style)
        next[key] = value
        Preferences.change({ notifications: next })
    }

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

    Panel {
        Layout.fillWidth: true
        SwitchRow {
            text: I18n.t("Style Dunst notifications")
            active: !!page.style.origin
            onSelected: value => Preferences.change({ notifications: value
                ? { origin: "top-right", width: 300, radius: 8, frame: 1 } : {} })
        }
        Hint {
            text: I18n.t("Independent of palette sync. After applying, run dunstctl reload.")
        }
        ColumnLayout {
            visible: !!page.style.origin
            Layout.fillWidth: true
            spacing: 8
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 116
                color: Theme.background
                radius: 6
                Rectangle {
                    width: Math.min(parent.width - 16, page.style.width ?? 300)
                    height: 66
                    x: page.style.origin?.endsWith("left") ? 8 : parent.width - width - 8
                    y: page.style.origin?.startsWith("bottom") ? parent.height - height - 8 : 8
                    radius: page.style.radius ?? 8
                    border.width: page.style.frame ?? 1
                    border.color: Preferences.sync.dunst ? Theme.accent : "#555555"
                    color: Preferences.sync.dunst ? Theme.surface : "#1a1a1a"
                    Text {
                        anchors.centerIn: parent
                        text: I18n.t("Notification preview")
                        color: Preferences.sync.dunst ? Theme.text : "#aaaaaa"
                        font.family: "monospace"
                        font.pixelSize: 13
                    }
                }
            }
            Hint { text: I18n.t("Notification position") }
            Choice {
                Accessible.name: I18n.t("Notification position")
                model: [I18n.t("Top right"), I18n.t("Top left"), I18n.t("Bottom right"), I18n.t("Bottom left")]
                currentIndex: page.corners.indexOf(page.style.origin)
                onActivated: index => page.update("origin", page.corners[index])
            }
            Repeater {
                model: [
                    { key: "width", label: "Notification width", min: 240, max: 600 },
                    { key: "radius", label: "Corner radius", max: 32 },
                    { key: "frame", label: "Border width", max: 8 }
                ]
                delegate: ValueSlider {
                    required property var modelData
                    label: I18n.t(modelData.label)
                    minimum: modelData.min ?? 0
                    maximum: modelData.max
                    value: page.style[modelData.key] ?? minimum
                    unit: " px"
                    onEdited: next => page.update(modelData.key, next)
                }
            }
        }
    }
}
