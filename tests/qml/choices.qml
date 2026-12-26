import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "settings"
import "services"

ShellRoot {
    Component.onCompleted: Preferences.editor = true
    SettingsWindow {
        id: editor
        previewConnected: false
        width: 360
        height: 340
        TestEvent { id: events }
    }

    IpcHandler {
        target: "probe"

        function state(): string {
            const nav = editor.testNavigation
            const list = nav.popup.contentItem as ListView
            const point = list.mapToItem(null, 0, 0)
            const row = list.currentItem
            const profile = editor.testProfile
            return JSON.stringify({
                ready: Preferences.ready, dirty: !!Preferences.draft,
                page: editor.page, title: nav.displayText, index: nav.currentIndex,
                open: nav.popup.visible, highlighted: nav.highlightedIndex,
                inside: point.x >= 0 && point.x + list.width <= editor.width
                    && point.y >= 0 && point.y + list.height <= editor.height,
                inView: !!row && row.y >= list.contentY && row.y + row.height <= list.contentY + list.height,
                shortened: (profile.contentItem as Text).truncated, label: profile.displayText
            })
        }
        function focus(): void { editor.testNavigation.forceActiveFocus() }
        function resize(): void { editor.height = 480 }
        function language(): void { I18n.select("ru_RU") }
        function key(name: string): void { events.keyClick(Qt["Key_" + name], Qt.NoModifier, 0) }
        function hover(): void {
            const list = editor.testNavigation.popup.contentItem
            events.mouseMove(list, list.width / 2, list.height / 2, 0, Qt.NoButton, Qt.NoModifier)
        }
    }
}
