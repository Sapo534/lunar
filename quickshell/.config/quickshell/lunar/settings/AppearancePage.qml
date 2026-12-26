pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import QtQuick.Dialogs
import Quickshell
import Quickshell.Io
import "../components"
import "../controlcenter"
import "../services"

ColumnLayout {
    id: page
    signal editPalette()
    signal revealTransfer()
    signal profilePreviewed()
    readonly property bool exportingProfile: worker.running && worker.exporting
    spacing: 16

    // A miniature of the shell, also available without a running bar.
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: Math.min(230, Math.max(150, width * 0.32))
        radius: 10
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: Theme.control }
            GradientStop { position: 1; color: Theme.accentMuted }
        }
        Rectangle {
            anchors.top: Preferences.panel.edge === "bottom" ? undefined : parent.top
            anchors.bottom: Preferences.panel.edge === "bottom" ? parent.bottom : undefined
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 10
            height: 30
            radius: 5
            color: Theme.background
            Row {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 7
                Repeater {
                    model: 4
                    delegate: Rectangle {
                        required property int index
                        width: index === 0 ? 18 : 6
                        height: 6
                        radius: 3
                        color: index === 0 ? Theme.accent : Theme.muted
                    }
                }
            }
            Text {
                anchors.centerIn: parent
                text: "12:45"
                color: Theme.text
                font.family: "monospace"
                font.pixelSize: 11
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                text: "♫   ◴   ◉"
                color: Theme.secondary
                font.pixelSize: 12
            }
        }
        Rectangle {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: Preferences.panel.edge === "bottom" ? -20 : 20
            width: Math.min(parent.width * 0.78, 368)
            height: Math.min(parent.height - 64, 122)
            radius: 8
            color: Theme.surface
            border.color: Theme.accent
            Column {
                anchors.centerIn: parent
                spacing: 12
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "L U N A R"
                    color: Theme.text
                    font.pixelSize: 16
                    font.family: "monospace"
                    font.bold: true
                }
                Row {
                    spacing: 6
                    Repeater {
                        model: [Theme.control, Theme.muted, Theme.accent, Theme.success, Theme.warning, Theme.error]
                        delegate: Rectangle {
                            required property color modelData
                            width: 22
                            height: 12
                            radius: 4
                            color: modelData
                        }
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        ThemeTile { mode: "light"; title: I18n.t("Light"); preview: Theme.light; implicitHeight: 116 }
        ThemeTile { mode: "dark"; title: I18n.t("Dark"); preview: Theme.dark; implicitHeight: 116 }
        ThemeTile { mode: "user"; title: I18n.t("Custom"); preview: Theme.user; implicitHeight: 116 }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: page.width < 460 ? 1 : 2
        Choice {
            id: profileChoice
            readonly property int selection: profiles.personal >= 0
                ? profiles.presets.length + profiles.personal : profiles.preset
            Accessible.name: I18n.t("Appearance profile")
            enabled: Preferences.writable && profiles.supported
            model: profiles.presets.map(p => I18n.t("Preset: %1").arg(p.title))
                .concat(profiles.items.map(item => I18n.t("Profile: %1").arg(item.name)))
            // ComboBox resets its index when replacing a JavaScript model.
            onModelChanged: currentIndex = selection
            onSelectionChanged: currentIndex = selection
            Component.onCompleted: currentIndex = selection
            displayText: selection < 0 ? I18n.t("Choose a profile…")
                : profiles.modified ? I18n.t("%1 (modified)").arg(currentText) : currentText
            FontMetrics { id: metrics; font: profileChoice.font }
            suffix: selection >= 0 && profiles.modified && metrics.advanceWidth(displayText) > availableWidth
                ? I18n.t("%1 (modified)").arg("") : ""
            onActivated: index => profiles.choose(index)
        }
        ActionButton {
            Layout.alignment: Qt.AlignRight
            text: I18n.t("Edit palette") + "  →"
            onClicked: page.editPalette()
        }
    }

    Panel {
        id: profiles
        Layout.fillWidth: true
        enabled: Preferences.writable
        readonly property var library: Preferences.appearanceProfiles
        readonly property bool supported: library.version === 1 && Array.isArray(library.items)
            && library.items.every(item => typeof item?.name === "string"
                && ["dark", "light", "user"].includes(item.settings?.theme)
                && ["panel", "hyprland", "toolkits", "animations", "notifications"].every(key => {
                    const value = item.settings[key]
                    return value && typeof value === "object" && !Array.isArray(value)
                }))
        readonly property var items: supported ? library.items : []
        readonly property var presets: [
            { id: "preset:nightfall", title: I18n.t("Nightfall"), theme: "dark", edge: "top", indicator: "dots" },
            { id: "preset:daybreak", title: I18n.t("Daybreak"), theme: "light", edge: "bottom", indicator: "names" }
        ]
        readonly property int personal: items.findIndex(item => "user:" + item.name === library.selected)
        readonly property int preset: presets.findIndex(item => item.id === library.selected)
        readonly property string newName: nameInput.text.trim()
        readonly property bool duplicate: items.some(item => item.name.toLowerCase() === newName.toLowerCase())
        readonly property bool modified: personal >= 0
            ? JSON.stringify(items[personal].settings) !== JSON.stringify(snapshot())
            : preset >= 0 && (Theme.mode !== presets[preset].theme
                || (Preferences.panel.edge ?? "top") !== presets[preset].edge
                || Preferences.panel.indicator !== presets[preset].indicator)
        onLibraryChanged: removal.stop()
        onVisibleChanged: removal.stop()
        Timer { id: removal; interval: 8000 }

        function styles(source) {
            const result = {}
            for (const key of ["font", "fontSize", "icons", "cursor", "cursorEnabled", "cursorSize", "hyprcursor"])
                if (key in source) result[key] = source[key]
            return result
        }

        function snapshot(source = Preferences) {
            const settings = { theme: source.theme, panel: source.panel, hyprland: source.hyprland,
                animations: source.animations, notifications: source.notifications,
                toolkits: styles(source.toolkits) }
            if (settings.theme === "user")
                settings.palette = source === Preferences ? Theme.user : Theme.normalize(source.palette)
            return settings
        }

        function stage(selected, entries, patch = {}) {
            removal.stop()
            patch.appearanceProfiles = { version: 1, selected, items: entries }
            Preferences.change(patch)
        }

        function choose(index) {
            if (index < presets.length) {
                const choice = presets[index]
                const panel = Object.assign({}, Preferences.panel, { edge: choice.edge, indicator: choice.indicator })
                stage(choice.id, items, { theme: choice.theme, panel })
                return
            }
            restore(items[index - presets.length], items)
        }

        function restore(item, entries) {
            const data = item.settings
            const toolkits = styles(data.toolkits)
            for (const key of ["gtk", "qt"])
                if (key in Preferences.toolkits) toolkits[key] = Preferences.toolkits[key]
            const patch = { theme: data.theme, panel: data.panel, hyprland: data.hyprland,
                notifications: data.notifications, animations: data.animations, toolkits }
            if (data.theme === "user") patch.palette = data.palette
            stage("user:" + item.name, entries, patch)
        }

        function save() {
            const entry = { name: newName, settings: snapshot() }
            stage("user:" + newName, items.concat([entry]))
            nameInput.clear()
        }

        Hint {
            text: I18n.t("Personal profiles")
            font.bold: true
            color: Theme.text
        }
        Hint {
            visible: !profiles.supported
            color: Theme.warning
            text: I18n.t("Unsupported profile collection. Check settings.json.")
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: profiles.supported
            spacing: 8
            Hint {
                text: I18n.t("Presets change the theme and panel. Personal profiles also save window styles, animations, notifications and desktop styles. Apply to keep changes.")
            }
            GridLayout {
                Layout.fillWidth: true
                columns: page.width < 460 ? 1 : 2
                Controls.TextField {
                    id: nameInput
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    implicitHeight: 36
                    maximumLength: 48
                    validator: RegularExpressionValidator { regularExpression: /(?:[^\p{C}\p{Z}<>]| )*/ }
                    Accessible.name: placeholderText
                    placeholderText: I18n.t("New profile name")
                    font.family: "monospace"
                    font.pixelSize: 13
                    color: Theme.text
                    placeholderTextColor: Theme.muted
                    selectByMouse: true
                    background: Rectangle {
                        radius: 6
                        color: Theme.control
                        border.color: nameInput.activeFocus ? Theme.accent : Theme.border
                    }
                    onAccepted: if (addProfile.enabled) profiles.save()
                }
                ActionButton {
                    id: addProfile
                    Layout.fillWidth: page.width < 460
                    text: I18n.t("Save as new profile")
                    enabled: nameInput.acceptableInput && !!profiles.newName && !profiles.duplicate
                    onClicked: profiles.save()
                }
            }
            Hint {
                visible: profiles.duplicate
                color: Theme.warning
                text: I18n.t("A profile with this name already exists.")
            }
            GridLayout {
                Layout.fillWidth: true
                visible: profiles.personal >= 0
                columns: page.width < 460 ? 1 : 2
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t("Update profile")
                    enabled: profiles.modified
                    onClicked: {
                        const entries = profiles.items.slice()
                        entries[profiles.personal] = { name: entries[profiles.personal].name, settings: profiles.snapshot() }
                        profiles.stage(profiles.library.selected, entries)
                    }
                }
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t(removal.running ? "Confirm removal" : "Remove profile")
                    onClicked: {
                        if (!removal.running) removal.start()
                        else profiles.stage("", profiles.items.filter((item, index) => index !== profiles.personal))
                    }
                }
            }
        }
    }

    Panel {
        id: transfer
        Layout.fillWidth: true
        visible: profiles.supported
        enabled: Preferences.writable && !worker.running
        property var incoming: null
        property string message: ""
        onHeightChanged: if (visible && (incoming || message)) page.revealTransfer()
        readonly property string importName: incoming ? availableName(incoming.name) : ""
        readonly property var colors: incoming?.settings.palette
            ?? (incoming?.settings.theme === "light" ? Theme.light : Theme.dark)

        function availableName(name) {
            const used = profiles.items.map(item => item.name.toLowerCase())
            let candidate = name
            for (let i = 2; used.includes(candidate.toLowerCase()); ++i) {
                const suffix = " (" + i + ")"
                candidate = Array.from(name).slice(0, 48 - suffix.length).join("") + suffix
            }
            return candidate
        }

        function exchange(action, file) {
            if (!enabled) return
            incoming = null
            message = ""
            const url = file.toString()
            if (!url.startsWith("file:///")) {
                message = "Choose a local JSON file."
                return
            }
            const request = { action }
            try {
                request.path = decodeURIComponent(url.slice(7))
            } catch (error) {
                message = "Choose a local JSON file."
                return
            }
            if (action === "export") {
                request.name = profiles.items[profiles.personal]?.name ?? profiles.presets[profiles.preset]?.title ?? "Lunar"
                request.settings = profiles.snapshot()
            }
            worker.request = JSON.stringify(request) + "\n"
            worker.exporting = action === "export"
            worker.running = true
        }

        function review(result) {
            const options = result.settings.toolkits
            if (options.font && options.font !== "Sans Serif" && !Qt.fontFamilies().includes(options.font))
                result.missing.unshift("font")
            incoming = result
        }

        function preview() {
            const settings = profiles.snapshot(incoming.settings)
            const missing = incoming.missing
            const keep = []
            if (missing.includes("font")) keep.push("font", "fontSize")
            if (missing.includes("icons")) keep.push("icons")
            if (missing.includes("cursor") || missing.includes("hyprcursor"))
                keep.push("cursorEnabled", "cursor", "hyprcursor", "cursorSize")
            for (const key of keep) {
                if (key in Preferences.toolkits) settings.toolkits[key] = Preferences.toolkits[key]
                else delete settings.toolkits[key]
            }
            const entry = { name: importName, settings }
            profiles.restore(entry, profiles.items.concat([entry]))
            incoming = null
            page.profilePreviewed()
        }

        Process {
            id: worker
            property string request
            property bool exporting
            command: ["/usr/bin/env", "python", "-B", Quickshell.shellPath("scripts/lunar_apply.py"), "--profile"]
            stdinEnabled: true
            onStarted: write(request)
            stdout: StdioCollector { id: response }
            onExited: (code, status) => {
                if (code || status) {
                    transfer.message = code === 2 ? "Unsupported profile version."
                        : code === 3 ? "Invalid profile. Check the name, format and settings."
                        : code === 4 ? "This file is protected. Choose another filename."
                        : exporting ? "Could not export the profile." : "Could not read the profile."
                } else if (exporting) {
                    transfer.message = "Profile exported."
                } else {
                    try {
                        transfer.review(JSON.parse(response.text))
                    } catch (error) {
                        transfer.message = "Could not read the profile."
                    }
                }
            }
        }
        FileDialog {
            id: openFile
            title: I18n.t("Import profile")
            options: FileDialog.DontResolveSymlinks
            nameFilters: [I18n.t("Appearance profiles") + " (*.json)"]
            onAccepted: transfer.exchange("import", selectedFile)
        }
        FileDialog {
            id: saveFile
            title: I18n.t("Export profile")
            fileMode: FileDialog.SaveFile
            options: FileDialog.DontResolveSymlinks
            defaultSuffix: "json"
            nameFilters: openFile.nameFilters
            onAccepted: transfer.exchange("export", selectedFile)
        }
        Hint {
            text: I18n.t("Export the current appearance, including unsaved edits. Imported profiles open for review.")
        }
        GridLayout {
            Layout.fillWidth: true
            columns: page.width < 460 ? 1 : 2
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Import profile") + "…"
                onClicked: openFile.open()
            }
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Export profile") + "…"
                onClicked: saveFile.open()
            }
        }
        Hint {
            visible: !!transfer.message
            text: I18n.t(transfer.message)
            color: transfer.message === "Profile exported." ? Theme.success : Theme.warning
        }
        ColumnLayout {
            visible: !!transfer.incoming
            Layout.fillWidth: true
            Hint {
                text: I18n.t("Import as: %1").arg(transfer.importName)
                color: Theme.text
                font.bold: true
            }
            RowLayout {
                Layout.fillWidth: true
                Repeater {
                    model: Object.keys(Theme.userDefaults)
                    delegate: Rectangle {
                        required property string modelData
                        Layout.fillWidth: true
                        implicitHeight: 24
                        radius: 4
                        color: transfer.colors[modelData]
                        border.color: Theme.border
                    }
                }
            }
            Hint {
                visible: !!transfer.incoming?.missing.length
                color: Theme.warning
                text: I18n.t("Unavailable resources: %1. The affected settings will keep their local values.")
                    .arg((transfer.incoming?.missing ?? []).map(key => transfer.incoming.settings.toolkits[key]).join(", "))
            }
            Hint {
                text: I18n.t("Preview replaces the visual settings in your draft. Apply to save the profile and appearance together.")
            }
            RowLayout {
                Layout.fillWidth: true
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t("Dismiss")
                    onClicked: transfer.incoming = null
                }
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t("Preview profile")
                    primary: true
                    onClicked: transfer.preview()
                }
            }
        }
    }
}
