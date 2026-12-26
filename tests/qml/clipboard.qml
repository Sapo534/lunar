import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "bar"
import "bar/HistoryLayout.js" as History
import "services"

ShellRoot {
    Window {
        id: window
        width: 700
        height: 600
        visible: true
        property bool closed: false
        property bool actionStarted: false
        ClipboardHistory {
            id: view
            anchors.fill: parent
            onCloseRequested: window.closed = true
            Connections {
                target: view.testAction
                function onRunningChanged() {
                    if (view.testAction.running) window.actionStarted = true
                }
            }
        }
        TestEvent { id: events }
    }

    IpcHandler {
        target: "probe"

        function state(): string {
            const tiles = view.grid.tiles
            return JSON.stringify({
                ready: !!view.snapshot, error: view.error, closed: window.closed,
                menu: view.testSort.popup.visible, actionStarted: window.actionStarted,
                truncated: (view.testSensitivity.contentItem as Text).truncated,
                ids: tiles.map(tile => tile.row.id), current: view.current,
                revealed: view.revealed?.id ?? "", images: view.images,
                previews: Object.keys(view.thumbnails).filter(id => !!view.thumbnails[id]),
                headings: view.grid.cells.filter(cell => !cell.row).map(cell => view.dateLabel(cell.at)),
                hours: view.grid.cells.filter(cell => !cell.row).map(cell => cell.hour),
                columns: new Set(tiles.map(tile => tile.x)).size
            })
        }
        function key(name: string): void {
            events.keyClick(Qt["Key_" + name], Qt.NoModifier, 0)
        }
        function clickTile(index: int): void {
            const tile = view.grid.tiles[index]
            events.mouseClick(view.testViewport, tile.x + 14, tile.y + 14 - view.testViewport.contentY,
                              Qt.LeftButton, Qt.NoModifier, 0)
        }
        function toggleSort(): void {
            const sort = view.testSort
            events.mouseClick(sort, sort.width / 2, sort.height / 2, Qt.LeftButton, Qt.NoModifier, 0)
        }
        function dismissOnTile(): bool {
            const menu = view.testSort.popup
            const list = menu.contentItem
            const p = list.mapToItem(view.testViewport, list.width / 2, list.height + menu.bottomPadding + 4)
            const cell = view.grid.tiles[0]
            if (p.x <= cell.x || p.x >= cell.x + cell.width || p.y <= cell.y || p.y >= cell.y + cell.height)
                return false
            events.mousePress(view.testViewport, p.x, p.y, Qt.LeftButton, Qt.NoModifier, 0)
            events.mouseRelease(view.testViewport, p.x, p.y, Qt.LeftButton, Qt.NoModifier, 0)
            return true
        }
        function filter(name: string, value: string): void {
            if (name === "search") view.testSearch.text = value
            if (name === "type") view.testType.currentIndex = Number(value)
            if (name === "date") view.testDate.currentIndex = Number(value)
            if (name === "sensitivity") view.testSensitivity.currentIndex = Number(value)
            if (name === "sort") view.testSort.currentIndex = Number(value)
            if (name === "tab") view.images = value === "images"
            if (name === "width") window.width = Number(value)
            if (name === "scroll") view.testViewport.contentY = Number(value)
            view.testSearch.forceActiveFocus()
        }
        function midnight(): string {
            const before = new Date(2026, 11, 31, 23, 58).getTime()
            const after = new Date(2027, 0, 1, 0, 2).getTime()
            const sample = [after, before, before - 3600000, 0].map(at => ({ at, preview: "x" }))
            const hours = now => History.layout(sample, 360, History.day(now), "", 0, null, 0, false)
                .cells.filter(cell => !cell.row).map(cell => cell.hour)
            return JSON.stringify([hours(before), hours(after)])
        }
    }
}
