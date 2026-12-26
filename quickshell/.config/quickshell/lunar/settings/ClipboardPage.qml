pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell
import Quickshell.Io
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    property var snapshot: null
    property var rules: null
    property string message: ""
    property bool failed: false
    property bool confirming: false
    readonly property bool busy: worker.running
    readonly property bool dirty: !!rules && JSON.stringify(rules) !== JSON.stringify(snapshot.settings)
    readonly property int excess: rules ? Math.max(0, snapshot.count - rules.limit) : 0
    readonly property bool valid: limit.acceptableInput && rules?.patterns.length <= 32
        && rules.patterns.every(value => Array.from(value).length <= 128)

    function edit(key, value) {
        rules = Object.assign({}, rules, { [key]: value })
        message = ""
        confirming = false
    }
    function fill(settings) {
        rules = settings
        limit.text = String(settings.limit)
        patterns.text = settings.patterns.join("\n")
        confirming = false
        message = ""
    }
    function run(action) {
        if (busy) return
        confirming = false
        message = ""
        worker.action = action
        worker.request = action === "status" ? "" : JSON.stringify({
            revision: snapshot.revision, settings: rules,
            confirmation: action === "trim" ? snapshot.confirmation : ""
        }) + "\n"
        worker.running = true
    }
    Component.onCompleted: run("status")
    Process {
        id: worker
        property string action
        property string request
        command: [Quickshell.env("HOME") + "/.local/bin/lunar-clipboard", action]
        stdinEnabled: true
        onStarted: if (request) write(request)
        stdout: StdioCollector { id: response }
        onExited: (code, status) => {
            if (!code && !status) {
                try {
                    page.snapshot = JSON.parse(response.text)
                    page.fill(page.snapshot.settings)
                    page.failed = false
                    if (action !== "status") page.message = "Saved"
                    return
                } catch (error) {}
            }
            page.failed = true
            page.message = code === 3 ? "History or rules changed. Refresh before trying again."
                : "Could not update clipboard history. Check cliphist and clipboard.json, then refresh."
        }
    }

    Panel {
        Layout.fillWidth: true
        Hint {
            text: I18n.t("After upgrading, start a new Hyprland session to replace the old clipboard watchers.")
        }
        Hint {
            visible: !!page.snapshot
            text: I18n.t("Stored entries: %1").arg(page.snapshot?.count ?? 0)
        }
        Hint {
            visible: page.busy || !!page.message
            color: page.failed ? Theme.error : Theme.secondary
            text: page.busy ? I18n.t("Working…") : I18n.t(page.message)
        }
        ActionButton {
            text: I18n.t("Refresh")
            enabled: !page.busy
            onClicked: page.run("status")
        }
    }
    Panel {
        Layout.fillWidth: true
        visible: !!page.rules
        enabled: !page.busy && !page.confirming
        Hint { text: I18n.t("Maximum entries (1–10,000)") }
        Controls.TextField {
            id: limit
            Layout.fillWidth: true
            Accessible.name: I18n.t("Maximum entries (1–10,000)")
            color: Theme.text
            font.family: "monospace"
            inputMethodHints: Qt.ImhDigitsOnly
            validator: RegularExpressionValidator { regularExpression: /[1-9][0-9]{0,3}|10000/ }
            onTextEdited: page.edit("limit", Number(text))
            background: Rectangle {
                color: Theme.control
                radius: 6
                border.color: !limit.acceptableInput ? Theme.error : limit.activeFocus ? Theme.accent : Theme.border
            }
        }
        SwitchRow {
            text: I18n.t("Exclude text")
            active: page.rules?.excludeText ?? false
            onSelected: value => page.edit("excludeText", value)
        }
        SwitchRow {
            text: I18n.t("Exclude images")
            active: page.rules?.excludeImages ?? false
            onSelected: value => page.edit("excludeImages", value)
        }
        SwitchRow {
            text: I18n.t("Exclude potentially sensitive text")
            active: page.rules?.excludeSensitive ?? true
            onSelected: value => page.edit("excludeSensitive", value)
        }
        Hint {
            text: I18n.t("Detection can miss secrets. Items marked sensitive by the source are always skipped.")
        }
        SwitchRow {
            text: I18n.t("Mask sensitive previews")
            active: page.rules?.maskSensitive ?? true
            onSelected: value => page.edit("maskSensitive", value)
        }
        Hint {
            text: I18n.t("Masking hides only the preview. Activate once to reveal, then again to copy.")
        }
        SwitchRow {
            text: I18n.t("Use static dots for reduced motion")
            active: page.rules?.reducedMotion ?? false
            enabled: page.rules?.maskSensitive ?? true
            onSelected: value => page.edit("reducedMotion", value)
        }
        SwitchRow {
            text: I18n.t("Show images in a separate tab")
            active: page.rules?.separateImages ?? false
            onSelected: value => page.edit("separateImages", value)
        }
        Hint {
            text: I18n.t("Exclude text containing any of these phrases. One per line, case insensitive. Up to 32 lines of 128 characters each.")
            color: page.valid ? Theme.secondary : Theme.warning
        }
        Controls.TextArea {
            id: patterns
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 80
            Accessible.name: I18n.t("Excluded phrases")
            placeholderText: Accessible.name
            placeholderTextColor: Theme.muted
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.Wrap
            color: Theme.text
            font.family: "monospace"
            onTextChanged: if (page.rules && text !== page.rules.patterns.join("\n"))
                page.edit("patterns", text.split("\n").filter(value => value.trim()))
            background: Rectangle {
                color: Theme.control
                border.color: patterns.activeFocus ? Theme.accent : Theme.border
                radius: 6
            }
        }
        Hint {
            visible: page.excess > 0 && limit.acceptableInput
            color: Theme.warning
            text: I18n.t("Entries over the limit: %1. Capture pauses while over the limit. Raise it or review removal after saving.").arg(page.excess)
        }
        GridLayout {
            columns: page.width < 520 ? 1 : 2
            Layout.fillWidth: true
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Reset rules")
                onClicked: page.fill(page.snapshot.defaults)
            }
            ActionButton {
                Layout.fillWidth: true
                primary: true
                text: I18n.t("Save rules")
                enabled: page.valid && page.dirty
                onClicked: page.run("save")
            }
        }
    }
    Panel {
        Layout.fillWidth: true
        visible: !page.dirty && page.excess > 0 && !page.failed
        enabled: !page.busy
        Hint {
            visible: page.confirming
            color: Theme.warning
            text: I18n.t("Permanently delete the oldest entries (%1)? This cannot be undone.").arg(page.excess)
        }
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t(page.confirming ? "Cancel" : "Review removal")
            onClicked: page.confirming = !page.confirming
        }
        ActionButton {
            Layout.fillWidth: true
            visible: page.confirming
            text: I18n.t("Confirm deletion")
            onClicked: page.run("trim")
        }
    }
}
