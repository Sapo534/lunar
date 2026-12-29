import QtQuick
import Quickshell
import Quickshell.Io
import "clock"
import "services"

ShellRoot {
    ClockService { id: service }
    FloatingWindow {
        id: bar
        readonly property alias menuLayer: bar
        visible: false
        property bool hold: true
        property bool blockPopups: false
        function popupX(center, width) { return 0 }
        function popupY(height) { return 0 }
    }
    ClockPopup {
        id: calendar
        svc: service
        centerX: 0
        barWindow: bar
    }
    IpcHandler {
        target: "probe"
        function state(): string {
            return JSON.stringify({ready: !!calendar.selected, saved: service.events[0]?.date})
        }
        function move(day: string, delta: int): string {
            const parts = day.split("-").map(Number)
            calendar.selection = new Date(parts[0], parts[1] - 1, parts[2], 12)
            calendar.moveMonth(delta)
            return calendar.selected + " " + calendar.fmtDate(calendar.viewMonth)
        }
        function add(): void {
            calendar.testText.text = "Example"
            calendar.testAdd.clicked()
        }
    }
}
