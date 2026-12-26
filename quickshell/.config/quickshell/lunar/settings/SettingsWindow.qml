pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell
import Quickshell.Io
import "../services"

Window {
    id: window
    required property bool previewConnected
    FontMetrics {
        id: navigationFont
        font.family: "monospace"
        font.pixelSize: 13
        font.bold: true
    }
    // Outer margins, delegate padding, icon and spacing.
    readonly property int sidebarWidth: Math.min(320, Math.max(220, 32 + 24 + 22 + 12
        + Math.ceil(Math.max(...pages.map(item => navigationFont.advanceWidth(I18n.t(item.title)))))))
    readonly property bool narrow: width < sidebarWidth + 560 || height < (hasVpn ? 660 : 620) + (hasClipboard ? 48 : 0)
    readonly property int margin: narrow ? 16 : 32
    readonly property var pages: [
        { title: "Appearance", icon: "appearance", hint: "Choose a theme for the Lunar interface." },
        { title: "Palette", icon: "palette", hint: "Editing a color activates the custom theme." },
        { title: "Windows", icon: "windows", hint: "Preview window geometry and opacity. Borders follow the Lunar palette." },
        { title: "Applications", icon: "settings", hint: "Sync the saved palette with selected apps. Turn off and apply to remove a palette." },
        { title: "Wallpapers", icon: "wallpaper", hint: "Choose an image and scaling for each display." },
        { title: "Desktop styles", icon: "styles", hint: "Hyprland updates the cursor on Apply. Start a new session for fonts, icons and app styles." },
        { title: "Animations", icon: "curve", hint: "Preview the timing and easing of Hyprland animations." },
        { title: "Language", icon: "language", hint: "Choose the language for Lunar and Lunar Settings." },
        { title: "Displays", icon: "displays", hint: "Drag active displays to arrange them. Test and confirm this layout separately." },
        { title: "Panel", icon: "panel", hint: "Preview the panel on all displays. Some widgets appear only when in use." }
    ].concat(hasVpn ? [{ title: "VPN", icon: "vpn", hint: "VPN actions take effect immediately, independently of appearance changes." }] : [])
     .concat(hasClipboard ? [{ title: "Clipboard history", icon: "clipboard", hint: "Clipboard rules are saved separately. Changes affect future captures only." }] : [])
    property bool hasClipboard: false
    readonly property bool clipboardPage: hasClipboard && page === pages.length - 1
    readonly property bool separatePage: vpnPage || clipboardPage
    Process {
        running: true
        command: ["test", "-x", Quickshell.env("HOME") + "/.local/bin/lunar-clipboard",
                  "-a", "-f", Quickshell.shellPath("settings/ClipboardPage.qml")]
        onExited: (code, status) => window.hasClipboard = !code && !status
    }
    property bool hasVpn: false
    property string requestedVpn: Quickshell.env("LUNAR_SETTINGS_VPN") || ""
    readonly property bool vpnPage: hasVpn && page === 10
    function openVpn(section) {
        if (displays.testing || !vpn.sections.includes(section)) return
        if (!hasVpn) {
            requestedVpn = section
            vpnCheck.running = true
            return
        }
        page = 10
        vpn.section = section
        scroll.contentY = 0
    }
    Process {
        id: vpnCheck
        running: true
        command: ["test", "-x", Quickshell.env("HOME") + "/.local/bin/xray-servers"]
        onExited: (code, status) => {
            window.hasVpn = !code && !status
            if (window.hasVpn && window.requestedVpn) window.openVpn(window.requestedVpn)
            window.requestedVpn = ""
        }
    }
    property int page: 0
    readonly property bool displayPage: page === 8
    property var resources: ({ wallpapers: [], icons: [], cursors: [], hyprcursors: [] })
    onPageChanged: if (page === 4 || page === 5) discovery.running = true
    Process {
        id: discovery
        command: ["/usr/bin/env", "python", "-B", Quickshell.shellPath("scripts/discover.py")]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    window.resources = JSON.parse(text)
                } catch (error) {
                    console.warn("Could not discover desktop resources")
                }
            }
        }
    }
    title: "Lunar Settings"
    visible: true
    color: Theme.background
    width: Math.min(1080, Screen.desktopAvailableWidth * 0.9)
    height: Math.min(720, Screen.desktopAvailableHeight * 0.9)
    minimumWidth: 360
    minimumHeight: 340
    onClosing: event => {
        event.accepted = !Preferences.pending && !vpn.busy && !appearance.exportingProfile && !clipboard.busy
        if (event.accepted && displays.testing) displays.answer(false)
        if (event.accepted) Qt.quit()
    }

    Shortcut {
        sequences: [StandardKey.Save]
        enabled: !window.separatePage && (window.displayPage ? displays.canTest : Preferences.writable && !!Preferences.draft)
        onActivated: window.displayPage ? displays.test() : Preferences.apply()
    }

    Shortcut {
        sequence: "Escape"
        enabled: !window.separatePage && (window.displayPage ? displays.dirty || displays.testing : !!Preferences.draft && !Preferences.pending)
        onActivated: window.displayPage ? displays.cancel() : Preferences.cancel()
    }

    Controls.Popup {
        parent: window.contentItem
        anchors.centerIn: parent
        width: Math.min(420, window.width - 32)
        visible: displays.testing
        modal: true
        focus: true
        closePolicy: Controls.Popup.NoAutoClose
        padding: 18
        background: Rectangle { radius: 10; color: Theme.surface; border.color: Theme.accent }
        contentItem: ColumnLayout {
            spacing: 14
            Hint {
                text: I18n.t(displays.seconds ? "Keep these display settings?" : "Testing display layout…")
                color: Theme.text
                font.bold: true
                font.pixelSize: 15
            }
            Hint {
                visible: displays.seconds > 0
                text: I18n.t("Automatic rollback in %1 s").arg(displays.seconds)
            }
            RowLayout {
                Layout.fillWidth: true
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t("Revert")
                    enabled: !displays.answering
                    onClicked: displays.answer(false)
                }
                ActionButton {
                    Layout.fillWidth: true
                    text: I18n.t("Keep")
                    primary: true
                    enabled: displays.seconds > 0 && !displays.answering
                    onClicked: displays.answer(true)
                }
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            visible: !window.narrow
            Layout.preferredWidth: window.sidebarWidth
            Layout.fillHeight: true
            color: Theme.surface

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 6
                RowLayout {
                    Layout.topMargin: 14
                    Layout.bottomMargin: 28
                    Layout.leftMargin: 10
                    spacing: 12
                    Rectangle {
                        implicitWidth: 30
                        implicitHeight: 30
                        radius: 15
                        color: Theme.accent
                        Rectangle { x: 9; y: -2; width: 25; height: 25; radius: 13; color: Theme.surface }
                    }
                    Column {
                        spacing: 3
                        Text {
                            text: "LUNAR"
                            font.family: "monospace"
                            font.pixelSize: 18
                            font.bold: true
                            font.letterSpacing: 3
                            color: Theme.text
                        }
                        Text {
                            text: I18n.t("Settings").toUpperCase()
                            font.family: "monospace"
                            font.pixelSize: 10
                            font.letterSpacing: 1.4
                            color: Theme.muted
                        }
                    }
                }
                Repeater {
                    model: window.pages
                    delegate: Controls.ItemDelegate {
                        id: tab
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true
                        implicitHeight: 42
                        verticalPadding: 8
                        spacing: 12
                        text: I18n.t(modelData.title)
                        font.family: "monospace"
                        font.pixelSize: 13
                        font.bold: checked
                        palette.text: checked ? Theme.accent : Theme.text
                        icon.source: Qt.resolvedUrl("../icons/" + modelData.icon + ".svg")
                        icon.width: 22
                        icon.height: 22
                        icon.color: palette.text
                        checked: index === window.page
                        onClicked: window.page = index
                        hoverEnabled: true
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: Rectangle {
                            radius: 7
                            color: tab.down || tab.hovered ? Theme.hover : tab.checked ? Theme.control : "transparent"
                            border.width: tab.visualFocus || tab.checked ? 1 : 0
                            border.color: Theme.accent
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Text {
                    Layout.leftMargin: 12
                    text: "Lunar Settings  /  0.5.4"
                    color: Theme.muted
                    font.family: "monospace"
                    font.pixelSize: 11
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Choice {
                id: navigation
                visible: window.narrow
                Layout.fillWidth: true
                Layout.topMargin: 12
                Layout.leftMargin: window.margin
                Layout.rightMargin: window.margin
                model: window.pages.map(item => I18n.t(item.title))
                readonly property int section: window.page
                onModelChanged: currentIndex = window.page
                onSectionChanged: currentIndex = section
                displayText: model[window.page] ?? ""
                onActivated: index => window.page = index
                Accessible.name: I18n.t("Settings")
            }

            Flickable {
                id: scroll
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: body.implicitHeight + window.margin * 2
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar {}
                Connections {
                    target: window
                    function onPageChanged() { scroll.contentY = 0 }
                }

                ColumnLayout {
                    id: body
                    y: window.margin
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: Math.min(820, scroll.width - window.margin * 2)
                    spacing: 12

                    Text {
                        text: I18n.t(window.pages[window.page].title)
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 23
                        font.bold: true
                    }
                    Text {
                        Layout.fillWidth: true
                        Layout.bottomMargin: 12
                        text: I18n.t(window.pages[window.page].hint)
                        wrapMode: Text.Wrap
                        color: Theme.secondary
                        font.family: "monospace"
                        font.pixelSize: 13
                    }
                    AppearancePage {
                        id: appearance
                        visible: window.page === 0
                        Layout.fillWidth: true
                        onEditPalette: window.page = 1
                        onProfilePreviewed: scroll.contentY = 0
                        onRevealTransfer: Qt.callLater(() => {
                            if (appearance.visible) scroll.contentY = Math.max(0, scroll.contentHeight - scroll.height)
                        })
                    }
                    PaletteEditor {
                        visible: window.page === 1
                        Layout.fillWidth: true
                        enabled: Preferences.writable
                    }
                    WindowsPage {
                        visible: window.page === 2
                        Layout.fillWidth: true
                    }
                    ApplicationsPage {
                        visible: window.page === 3
                        Layout.fillWidth: true
                    }
                    WallpapersPage {
                        visible: window.page === 4
                        Layout.fillWidth: true
                        images: window.resources.wallpapers
                        onRefresh: discovery.running = true
                        onEditPalette: window.page = 1
                    }
                    ToolkitsPage {
                        visible: window.page === 5
                        Layout.fillWidth: true
                        catalog: window.resources
                        onRefresh: discovery.running = true
                    }
                    AnimationsPage {
                        visible: window.page === 6
                        Layout.fillWidth: true
                    }
                    DisplaysPage {
                        id: displays
                        visible: window.displayPage
                        Layout.fillWidth: true
                    }
                    PanelPage {
                        visible: window.page === 9
                        Layout.fillWidth: true
                    }
                    Loader {
                        id: clipboard
                        Layout.fillWidth: true
                        visible: window.clipboardPage
                        readonly property var pageItem: item
                        readonly property bool busy: !!pageItem?.busy
                        active: visible || busy
                        source: "ClipboardPage.qml"
                    }
                    VpnSettingsPage {
                        id: vpn
                        visible: window.vpnPage
                        Layout.fillWidth: true
                        onSectionChanged: scroll.contentY = 0
                    }
                    ColumnLayout {
                        visible: window.page === 7
                        Layout.fillWidth: true
                        spacing: 10
                        Repeater {
                            model: [{ code: "", name: I18n.t("System default") }].concat(I18n.languages)
                            delegate: ActionButton {
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: 52
                                enabled: Preferences.writable
                                checked: Preferences.language === modelData.code
                                text: (checked ? "✓  " : "") + modelData.name
                                onClicked: I18n.select(modelData.code)
                            }
                        }
                    }
                }
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
            GridLayout {
                visible: !window.separatePage
                Layout.fillWidth: true
                Layout.margins: 16
                Layout.leftMargin: window.margin
                Layout.rightMargin: window.margin
                columns: window.narrow ? 2 : 3
                columnSpacing: 10
                rowSpacing: 12
                Text {
                    Layout.fillWidth: true
                    Layout.columnSpan: window.narrow ? 2 : 1
                    wrapMode: Text.Wrap
                    text: window.displayPage ? I18n.t(displays.dirty ? "Untested display changes" : "Display settings")
                        : Preferences.error ? I18n.t(Preferences.error)
                        : Preferences.conflict ? I18n.t("Settings changed elsewhere. Cancel to reload.")
                        : Preferences.pending ? I18n.t("Saving…")
                        : Preferences.warning ? I18n.t(Preferences.warning)
                        : Preferences.previewing ? I18n.t(window.previewConnected ? "Live preview" : "Local preview")
                        : Preferences.draft ? I18n.t("Unsaved changes")
                        : I18n.t("No unsaved changes")
                    color: window.displayPage ? Theme.secondary
                         : Preferences.error || Preferences.conflict ? Theme.error
                         : Preferences.warning ? Theme.warning
                         : Preferences.draft ? Theme.accent : Theme.muted
                    font.family: "monospace"
                    font.pixelSize: 12
                }
                ActionButton {
                    Layout.fillWidth: window.narrow
                    enabled: window.displayPage ? displays.dirty && !displays.testing : !!Preferences.draft && !Preferences.pending
                    text: I18n.t("Cancel")
                    onClicked: window.displayPage ? displays.cancel() : Preferences.cancel()
                }
                ActionButton {
                    Layout.fillWidth: window.narrow
                    primary: true
                    enabled: window.displayPage ? displays.canTest : !!Preferences.draft && Preferences.writable
                    text: I18n.t(window.displayPage ? "Test layout" : "Apply")
                    onClicked: window.displayPage ? displays.test() : Preferences.apply()
                }
            }
        }
    }
}
