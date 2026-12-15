import QtQuick
import QtQuick.Layouts
import Quickshell
import "../components"
import "../services"

Flickable {
    id: page
    Layout.fillWidth: true
    Layout.fillHeight: true
    clip: true
    contentWidth: width
    contentHeight: col.implicitHeight
    boundsBehavior: Flickable.StopAtBounds

    property bool active: false
    property string armed: ""   // id действия, ожидающего подтверждения

    onActiveChanged: if (!active) armed = ""

    readonly property var actions: [
        { id: "logout",   label: "LOG OUT",  hint: "End session",
          cmd: ["sh", "-c", "loginctl terminate-session \"$XDG_SESSION_ID\" 2>/dev/null || hyprctl dispatch exit"] },
        { id: "reboot",   label: "REBOOT",   hint: "Restart computer",
          cmd: ["systemctl", "reboot"] },
        { id: "poweroff", label: "SHUTDOWN", hint: "Turn off computer",
          cmd: ["systemctl", "poweroff"] }
    ]

    // Подтверждение сбрасывается само
    Timer { id: disarm; interval: 4000; onTriggered: page.armed = "" }

    ColumnLayout {
        id: col
        width: page.width
        spacing: 8

        Text {
            text: I18n.t("POWER")
            color: Theme.muted
            font.family: "monospace"
            font.letterSpacing: 1.4
            font.pixelSize: 9
        }

        Repeater {
            model: page.actions

            delegate: ListRow {
                required property var modelData
                readonly property bool isArmed: page.armed === modelData.id

                Layout.fillWidth: true
                implicitHeight: 50
                title: I18n.t(modelData.label)
                subtitle: I18n.t(isArmed ? "Click again to confirm" : modelData.hint)
                trailing: isArmed ? I18n.t("CONFIRM") : ""
                highlighted: isArmed

                onClicked: {
                    if (isArmed) {
                        page.armed = ""
                        Quickshell.execDetached(modelData.cmd)
                    } else {
                        page.armed = modelData.id
                        disarm.restart()
                    }
                }
            }
        }
    }
}
