pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import "../services"

Rectangle {
    id: canvas
    required property var outputs
    required property int current
    signal selected(int index)
    signal moved(int index, int x, int y)
    Layout.fillWidth: true
    implicitHeight: 208
    color: Theme.surface
    border.color: overlap ? Theme.warning : Theme.border
    radius: 8
    clip: true

    readonly property var boxes: outputs.map(output => {
        const mode = output.mode.split("@")[0].split("x")
        const flip = output.transform % 2
        const w = Math.round(Number(mode[flip]) / output.scale)
        const h = Math.round(Number(mode[1 - flip]) / output.scale)
        return { x: output.x, y: output.y, w, h, right: output.x + w, bottom: output.y + h }
    })
    readonly property bool overlap: boxes.some((a, i) => boxes.some((b, j) =>
        i < j && a.x < b.right && b.x < a.right && a.y < b.bottom && b.y < a.bottom))
    readonly property real leftEdge: boxes.length ? Math.min(...boxes.map(b => b.x)) : 0
    readonly property real topEdge: boxes.length ? Math.min(...boxes.map(b => b.y)) : 0
    readonly property real spanX: boxes.length ? Math.max(...boxes.map(b => b.right)) - leftEdge : 1
    readonly property real spanY: boxes.length ? Math.max(...boxes.map(b => b.bottom)) - topEdge : 1
    readonly property real factor: Math.max(0.0001, Math.min((width - 44) / spanX, (height - 44) / spanY))

    function snap(index, value, axis, dimension) {
        const size = boxes[index][dimension]
        let best = value
        let distance = 10 / factor
        for (let i = 0; i < boxes.length; ++i) {
            if (i === index) continue
            const start = boxes[i][axis]
            const end = start + boxes[i][dimension]
            for (const edge of [start, end, start - size, end - size]) {
                if (Math.abs(value - edge) < distance) {
                    best = edge
                    distance = Math.abs(value - edge)
                }
            }
        }
        return Math.round(best)
    }

    Repeater {
        model: canvas.boxes.length
        delegate: Controls.AbstractButton {
            id: tile
            required property int index
            readonly property var box: canvas.boxes[index]
            readonly property int nextX: drag.persistentTranslation.x
                ? canvas.snap(index, box.x + drag.persistentTranslation.x / canvas.factor, "x", "w") : box.x
            readonly property int nextY: drag.persistentTranslation.y
                ? canvas.snap(index, box.y + drag.persistentTranslation.y / canvas.factor, "y", "h") : box.y
            x: (canvas.width - canvas.spanX * canvas.factor) / 2 + (nextX - canvas.leftEdge) * canvas.factor
            y: (canvas.height - canvas.spanY * canvas.factor) / 2 + (nextY - canvas.topEdge) * canvas.factor
            width: box.w * canvas.factor
            height: box.h * canvas.factor
            z: drag.active ? 2 : checked ? 1 : 0
            checked: index === canvas.current
            text: canvas.outputs[index].name
            Accessible.name: text
            onClicked: canvas.selected(index)
            clip: true
            HoverHandler { cursorShape: Qt.OpenHandCursor }
            DragHandler {
                id: drag
                target: null
                enabled: canvas.boxes.length > 1
                cursorShape: Qt.ClosedHandCursor
                onActiveChanged: {
                    if (active) {
                        canvas.selected(tile.index)
                    } else if (tile.box) {
                        const x = tile.nextX
                        const y = tile.nextY
                        persistentTranslation = Qt.vector2d(0, 0)
                        canvas.moved(tile.index, x, y)
                    }
                }
            }
            background: Rectangle {
                radius: 6
                color: tile.checked ? Theme.accentMuted : Theme.control
                border.width: 2
                border.color: tile.checked || tile.visualFocus ? Theme.accent : Theme.border
            }
            contentItem: Text {
                text: tile.text + (tile.height > 54 ? "\n" + tile.nextX + ", " + tile.nextY : "")
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                color: Theme.text
                font.family: "monospace"
                font.pixelSize: 12
            }
        }
    }
}
