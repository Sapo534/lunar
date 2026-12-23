pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import Quickshell
import "../components"
import "../services"

ColumnLayout {
    id: view
    required property VpnService backend
    signal confirmRemoval(string question, var args)
    enabled: !backend.busy
    spacing: 10
    property bool picking: false
    onVisibleChanged: if (!visible) picking = false
    readonly property var launchers: {
        if (!picking || !visible) return []
        const items = []
        for (const entry of DesktopEntries.applications.values) {
            if (entry.noDisplay || entry.runInTerminal || entry.workingDirectory) continue
            const name = entry.name.trim()
            const args = Array.from(entry.command)
            // apps.txt and novpn must round-trip each argument without shell parsing.
            if (!name || /[#|\x00-\x1f]/.test(name) || !args.length
                || args.some(arg => !arg || /[\s#|%'"`\\\x00-\x1f]/.test(arg))
                || args.some(arg => /(^|\/)(ba|da|z|fi|k)?sh$/.test(arg))) continue
            items.push({name, command: args.join(" ")})
        }
        return items.sort((a, b) => a.name.localeCompare(b.name))
    }
    readonly property var matches: launchers.filter(item =>
        (item.name + " " + item.command).toLowerCase().includes(search.text.trim().toLowerCase()))
    function addEntry() {
        if (address.text.trim()) backend.updateBypass(["add", address.text.trim()], ok => {
            if (ok) address.clear()
        })
    }
    Hint {
        visible: view.backend.lockState === "on"
        color: Theme.warning
        text: I18n.t("Bypass rules are blocked while the kill switch is on.")
    }
    Hint { text: I18n.t("BYPASS · IP / DOMAINS"); color: Theme.text; font.bold: true }
    RowLayout {
        Field {
            id: address
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            placeholder: "example.com / 192.0.2.0/24"
            onAccepted: view.addEntry()
        }
        ActionButton {
            text: I18n.t("ADD")
            primary: true
            enabled: !!address.text.trim()
            onClicked: view.addEntry()
        }
    }
    RowLayout {
        ActionButton { text: I18n.t("+ CLIPBOARD"); onClicked: view.backend.updateBypass(["clip"]) }
        ActionButton { text: I18n.t("RELOAD"); onClicked: view.backend.updateBypass(["reload"]) }
    }
    Hint { text: I18n.t("Copy a domain or IPv4 address and click + CLIPBOARD. Wildcard learning requires DNS logging.") }
    Repeater {
        model: view.backend.entries
        delegate: RowLayout {
            id: entry
            required property var modelData
            Layout.fillWidth: true
            Hint { text: entry.modelData.value + " · " + I18n.t(entry.modelData.kind === "domain" ? "Domain" : "IP / subnet") }
            ActionButton {
                text: I18n.t("Remove")
                onClicked: view.confirmRemoval(I18n.t("Remove this bypass rule?") + "\n" + entry.modelData.value,
                    ["bypass", "rm", entry.modelData.value])
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
    Hint { text: I18n.t("APPS · BYPASS VPN"); color: Theme.text; font.bold: true }
    Hint { text: I18n.t("Only new processes launched here use the bypass. Close existing instances first.") }
    ActionButton {
        text: I18n.t("Installed applications")
        checked: view.picking
        onClicked: {
            view.picking = !view.picking
            search.clear()
            if (view.picking) search.focusInput()
        }
    }
    ColumnLayout {
        visible: view.picking
        Layout.fillWidth: true
        Field {
            id: search
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            placeholder: I18n.t("Search applications…")
        }
        Choice {
            id: picker
            enabled: view.matches.length > 0
            Accessible.name: I18n.t("Choose application")
            model: [I18n.t(view.matches.length ? "Choose application" : "No matches")]
                .concat(view.matches.map(item => item.name))
            onActivated: index => {
                if (!index) return
                const item = view.matches[index - 1]
                app.text = item.name + "|" + item.command
                view.picking = false
                picker.currentIndex = 0
            }
        }
        Hint { text: I18n.t("Only compatible launchers are listed. Review the command before adding it.") }
    }
    Field {
        id: app
        Layout.fillWidth: true
        Layout.preferredHeight: 36
        placeholder: I18n.t("Name|command and arguments")
    }
    Hint {
        visible: !!app.text.trim()
        text: app.text
        color: Theme.muted
    }
    ActionButton {
        text: I18n.t("Add application")
        enabled: !!app.text.trim()
        onClicked: view.backend.updateBypass(["add-app", app.text.trim()], ok => { if (ok) app.clear() })
    }
    Repeater {
        model: view.backend.apps
        delegate: RowLayout {
            id: program
            required property var modelData
            Layout.fillWidth: true
            Hint { text: program.modelData.label + "\n" + program.modelData.cmd }
            ActionButton {
                text: I18n.t("RUN")
                enabled: view.backend.lockState === "off"
                onClicked: Quickshell.execDetached([view.backend.bin + "novpn"].concat(program.modelData.cmd.split(/\s+/)))
            }
            IconButton {
                glyph: "close"
                text: I18n.t("Remove")
                onClicked: view.confirmRemoval(I18n.t("Remove this bypass rule?") + "\n" + program.modelData.label,
                    ["bypass", "rm-app", program.modelData.entry])
            }
        }
    }
}
