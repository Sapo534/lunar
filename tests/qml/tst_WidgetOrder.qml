import QtQuick
import QtTest

Flickable {
    id: view
    width: 340
    height: 220
    contentHeight: 600

    WidgetOrder {
        id: list
        width: view.width
        order: ["center", "clock", "volume", "tray"]
        onReordered: next => order = next
    }

    TestCase {
        name: "WidgetOrder"
        when: windowShown

        function test_drop() {
            mouseDrag(list, 19, 20, 0, 84)
            compare(list.order, ["clock", "volume", "center", "tray"])
            mouseDrag(list, 50, 148, 0, -126)
            compare(list.order, ["tray", "clock", "volume", "center"])
            compare(view.contentY, 0)
        }
    }
}
