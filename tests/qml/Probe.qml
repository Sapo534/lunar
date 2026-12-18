pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "services"

Scope {
    id: probe
    property var editorWindow: null

    function clickButton(item, label) {
        if (item.text === label && item.visible && item.enabled && typeof item.click === "function") {
            item.click()
            return true
        }
        for (const child of item.children)
            if (clickButton(child, label)) return true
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
                conflict: Preferences.conflict, error: Preferences.error,
                theme: Theme.mode, accent: Theme.colors.accent, language: I18n.language,
                label: I18n.t("Apply"), narrow: probe.editorWindow?.narrow,
                images: probe.editorWindow?.resources.wallpapers.length
            })
        }

        function change(json: string): void { Preferences.change(JSON.parse(json)) }
        function color(hex: string): void { Theme.setColor("accent", hex) }
        function reset(): void { Theme.reset() }
        function cancel(): void { Preferences.cancel() }
        function apply(): void { Preferences.apply() }
        function resize(width: int): void {
            probe.editorWindow.width = width
            probe.editorWindow.height = 640
        }
        function click(label: string): bool { return probe.clickButton(probe.editorWindow.contentItem, label) }
        function select(label: string, index: int): bool {
            return probe.choose(probe.editorWindow.contentItem, label, index)
        }
        function close(): void { probe.editorWindow.close() }
    }
}
