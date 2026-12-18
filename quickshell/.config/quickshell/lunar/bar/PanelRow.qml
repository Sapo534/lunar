import QtQuick
import "../services"

// Keep widget instances alive while moving them. Each screen measures its own
// tray, player and workspace buttons; only the requested order is shared.
Flickable {
    id: row
    required property var widgets
    readonly property bool atBottom: Preferences.panel.edge === "bottom"
    readonly property var positions: {
        const order = Preferences.panelOrder.filter(key => widgets[key].visible
            && (key === "window" || widgets[key].implicitWidth > 0))
        const fixed = order.reduce((sum, key) => sum + (key === "window" ? 0 : widgets[key].implicitWidth), 0)
        const gap = Math.min(16, Math.max(4, Math.floor((width - fixed) / Math.max(1, order.length - 1))))
        const remaining = Math.max(0, width - fixed - gap * (order.length - 1))
        const result = { titleWidth: remaining, total: 0 }
        let x = 0
        for (let i = 0; i < order.length; ++i) {
            const key = order[i]
            result[key] = x
            if (key === "window") {
                // Center the default player when space permits, leaving the
                // rest of the free space between the player and the tray.
                if (order[i + 1] === "player") {
                    const centered = Math.round((width - widgets.player.implicitWidth) / 2)
                    result.titleWidth = Math.max(0, Math.min(remaining, centered - x - gap))
                }
                x += result.titleWidth
            } else {
                x += widgets[key].implicitWidth
                if (key === "player") x += remaining - result.titleWidth
            }
            x += gap
        }
        result.total = Math.max(0, x - gap)
        return result
    }

    function centerOf(widget: Item): real {
        return x + widget.x + widget.width / 2 - contentX
    }

    contentWidth: Math.max(width, positions.total)
    contentHeight: height
    interactive: contentWidth > width
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    onContentWidthChanged: returnToBounds()
}
