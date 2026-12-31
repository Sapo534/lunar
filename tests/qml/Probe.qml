pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "services"

Scope {
    id: probe
    property var editorWindow: null
    property var panels: []

    function button(item, label, click = false) {
        if (item.text === label && item.visible && item.enabled && typeof item.click === "function") {
            if (click) item.click()
            return true
        }
        for (const child of item.children)
            if (button(child, label, click)) return true
        return false
    }

    function choose(item, label, index) {
        if (item.visible && item.enabled && typeof item.activated === "function"
                && item.Accessible.name === label && item.count > index) {
            item.activated(index)
            return true
        }
        for (const child of item.children)
            if (choose(child, label, index)) return true
        return false
    }

    IpcHandler {
        target: "probe"

        function state(): string {
            return JSON.stringify({
                ready: Preferences.ready, writable: Preferences.writable,
                dirty: !!Preferences.draft, pending: !!Preferences.pending,
                conflict: Preferences.conflict, error: Preferences.error, warning: Preferences.warning,
                hyprlandEnabled: Preferences.hyprland.enabled === true,
                theme: Theme.mode, accent: Theme.colors.accent, colors: Theme.colors, language: I18n.language,
                panel: Preferences.panel, previewing: Preferences.previewing,
                selectedProfile: Preferences.appearanceProfiles.selected,
                transferMessage: probe.editorWindow?.testAppearance.testTransfer.message,
                importName: probe.editorWindow?.testAppearance.testTransfer.importName,
                profileNames: Preferences.appearanceProfiles.items?.map(item => item.name),
                panels: probe.panels.map(row => [row.atBottom, row.positions.center, row.positions.workspaces,
                                                  row.positions.player, row.positions.clock]),
                hasClipboard: probe.editorWindow?.hasClipboard,
                clipboardReady: !!probe.editorWindow?.clipboardPage && probe.button(probe.editorWindow.contentItem, I18n.t("Refresh")),
                label: I18n.t("Apply"), narrow: probe.editorWindow?.narrow,
                vpnSection: probe.editorWindow?.vpnPage ? probe.editorWindow.testVpn.section : "",
                vpnReady: probe.editorWindow?.testVpn.backend.ready,
                vpnNotice: probe.editorWindow?.testVpn.backend.notice,
                vpnProfiles: probe.editorWindow?.testVpn.backend.profiles.length,
                lock: probe.editorWindow?.testVpn.backend.lockState,
                encrypted: probe.editorWindow?.testVpn.backend.protectedProfiles,
                showEndpoints: probe.editorWindow?.testVpn.backend.options.showEndpoints,
                vpnXray: probe.editorWindow?.testVpn.backend.diagnostic.xrayVersion,
                vpnTunPresent: probe.editorWindow?.testVpn.backend.diagnostic.tunPresent ?? null,
                vpnBypassState: probe.editorWindow?.testVpn.backend.bypassState,
                vpnLastCheck: probe.editorWindow?.testVpn.backend.lastCheck?.state ?? "",
                vpnRules: probe.editorWindow?.testVpn.backend.entries.length,
                vpnSaving: probe.editorWindow?.testVpn.statistics.saving,
                vpnDownloaded: probe.editorWindow?.testVpn.statistics.totals.rx,
                images: probe.editorWindow?.resources.wallpapers.length,
                canGenerate: probe.editorWindow?.page === 4 && probe.button(probe.editorWindow.contentItem, I18n.t("Generate palette")),
                cursorOverrides: probe.editorWindow?.resources.cursorOverrides,
                displaysReady: !!probe.editorWindow?.displayPage && probe.button(probe.editorWindow.contentItem, I18n.t("Test automatic layout")),
                confirming: !!probe.editorWindow?.displayPage && probe.button(probe.editorWindow.contentItem, I18n.t("Keep"))
            })
        }

        function change(json: string): void { Preferences.change(JSON.parse(json)) }
        function color(hex: string): void { Theme.setColor("accent", hex) }
        function reset(): void { Theme.reset() }
        function cancel(): void { Preferences.cancel() }
        function apply(): void { Preferences.apply() }
        function resize(width: int): void {
            probe.editorWindow.width = width
            probe.editorWindow.height = width >= 780 && probe.editorWindow.hasClipboard ? 720 : 640
        }
        function click(label: string): bool { return probe.button(probe.editorWindow.contentItem, label, true) }
        function editField(label: string, value: string): bool {
            function fill(item) {
                if (item.visible && item.enabled && item.Accessible.name === label && "text" in item) {
                    item.text = value
                    if (typeof item.textEdited === "function") item.textEdited()
                    return true
                }
                return item.children.some(fill)
            }
            return fill(probe.editorWindow.contentItem)
        }
        function profileFile(action: string, url: string): void {
            const page = probe.editorWindow.testAppearance
            const dialog = action === "export" ? page.testSave : page.testOpen
            dialog.selectedFile = url
            dialog.accepted()
        }
        function enterName(value: string): bool {
            function fill(item) {
                if (item.visible && item.enabled && item.placeholderText === I18n.t("New profile name")) {
                    item.text = value
                    return true
                }
                return item.children.some(fill)
            }
            return fill(probe.editorWindow.contentItem)
        }
        function hasText(label: string): bool {
            function contains(item) {
                if (!item.visible) return false
                if (item.text === label) return true
                return item.children.some(contains)
            }
            return contains(probe.editorWindow.contentItem)
        }
        function select(label: string, index: int): bool {
            return probe.choose(probe.editorWindow.contentItem, label, index)
        }
        function close(): void { probe.editorWindow.close() }
    }
}
