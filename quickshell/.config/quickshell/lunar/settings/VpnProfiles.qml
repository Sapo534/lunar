pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: view
    required property VpnService backend
    signal confirmRemoval(string question, var args)
    property string expanded: ""
    property bool importing: false
    property string actions: ""
    readonly property bool subscriptionLink: link.text.trim().startsWith("https://")
    spacing: 12
    enabled: backend.ready && !backend.busy
    onVisibleChanged: if (!visible) {
        closeImport()
        actions = ""
    }

    function closeImport() {
        link.clear()
        label.clear()
        importing = false
    }

    function importConnection() {
        const value = link.text.trim()
        if (!value || !enabled || !importing) return
        if ((!subscriptionLink && !value.startsWith("vless://")) || /[\r\n]/.test(value)) {
            backend.failed = true
            backend.notice = "Expected a VLESS link or HTTPS subscription."
            return
        }
        const named = subscriptionLink && !!label.text.trim()
        const args = [subscriptionLink ? "import-sub" : "import-link"]
        if (named) args.push("--stdin-name")
        backend.command(args, subscriptionLink ? "SUBSCRIPTION ADDED" : "SERVER ADDED",
            named ? value + "\n" + label.text.trim() : value, ok => {
                if (ok) view.closeImport()
            })
    }

    ActionButton {
        visible: !view.importing
        text: I18n.t("Add a connection")
        primary: true
        onClicked: {
            view.importing = true
            link.focusInput()
        }
    }
    ColumnLayout {
        visible: view.importing
        Layout.fillWidth: true
        Hint { text: I18n.t("Add a VLESS link or HTTPS subscription"); font.bold: true; color: Theme.text }
        RowLayout {
            Field {
                id: link
                Layout.fillWidth: true
                Layout.preferredHeight: 36
                clip: true
                placeholder: "vless://…  /  https://…"
                echoMode: TextInput.Password
                onAccepted: view.importConnection()
            }
            IconButton {
                glyph: "clipboard"
                text: I18n.t("Paste")
                onClicked: link.paste()
            }
        }
        Field {
            id: label
            visible: view.subscriptionLink
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            maxLength: 80
            placeholder: I18n.t("Subscription name (optional)")
            onAccepted: view.importConnection()
        }
        RowLayout {
            ActionButton {
                text: I18n.t("Import")
                primary: true
                enabled: !!link.text.trim()
                onClicked: view.importConnection()
            }
            ActionButton { text: I18n.t("Cancel"); onClicked: view.closeImport() }
        }
    }
    Repeater {
        model: view.visible ? view.backend.profiles : []
        delegate: ColumnLayout {
            id: profile
            required property var modelData
            readonly property bool subscription: modelData.kind === "subscription"
            readonly property bool opened: view.expanded === modelData.id
            Layout.fillWidth: true
            spacing: 8
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
            RowLayout {
                Hint { text: profile.modelData.name; font.pixelSize: 15; color: Theme.text; font.bold: true }
                IconButton {
                    visible: profile.subscription
                    active: view.actions === profile.modelData.id
                    glyph: active ? "chevron-up" : "chevron-down"
                    text: I18n.t("Subscription actions")
                    onClicked: view.actions = active ? "" : profile.modelData.id
                }
            }
            Hint {
                visible: !!profile.modelData.updated
                text: I18n.t("Last updated") + " · " + (profile.modelData.updated
                    ? new Date(profile.modelData.updated).toLocaleString(I18n.locale, "dd MMM yyyy hh:mm") : "")
            }
            Hint {
                visible: !!profile.modelData.lastError
                text: I18n.t("SUBSCRIPTIONS · using cached list")
                color: Theme.warning
            }
            RowLayout {
                visible: profile.subscription && view.actions === profile.modelData.id
                Field {
                    id: newName
                    Layout.fillWidth: true
                    Layout.preferredHeight: 36
                    text: profile.modelData.name
                    maxLength: 80
                    placeholder: I18n.t("Name")
                }
                ActionButton {
                    text: I18n.t("Rename")
                    enabled: !!newName.text.trim() && newName.text.trim() !== profile.modelData.name
                    onClicked: view.backend.command(["rename", profile.modelData.id],
                        "Subscription renamed", newName.text.trim(), ok => { if (ok) view.actions = "" })
                }
            }
            RowLayout {
                visible: profile.subscription && view.actions === profile.modelData.id
                ActionButton {
                    text: I18n.t("Refresh")
                    onClicked: view.backend.refreshSubscriptions(profile.modelData.id)
                }
                ActionButton {
                    text: I18n.t("Remove")
                    onClicked: view.confirmRemoval(I18n.t("Remove this subscription and all its servers?")
                        + "\n" + profile.modelData.name, ["remove", profile.modelData.id])
                }
            }
            ActionButton {
                text: I18n.t("Servers: %1").arg(profile.modelData.nodes.length)
                checked: profile.opened
                onClicked: view.expanded = profile.opened ? "" : profile.modelData.id
            }
            Repeater {
                model: profile.opened ? profile.modelData.nodes : []
                delegate: RowLayout {
                    id: server
                    required property var modelData
                    Layout.fillWidth: true
                    Hint {
                        text: server.modelData.name + " · " + server.modelData.id.slice(-6)
                            + "\n" + view.backend.describe(server.modelData)
                    }
                    ActionButton {
                        text: I18n.t("Remove")
                        onClicked: view.confirmRemoval(I18n.t("Remove this saved server?")
                            + "\n" + server.modelData.name + " · " + server.modelData.id.slice(-6),
                            ["remove", profile.modelData.id, server.modelData.id])
                    }
                }
            }
        }
    }
}
