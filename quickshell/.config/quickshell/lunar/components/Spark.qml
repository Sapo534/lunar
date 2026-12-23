import QtQuick
import "../services"

// Keep one extra sample to scroll the oldest segment off the left edge.
Canvas {
    id: c

    property var values: []
    property var values2: []
    property int points: 60
    property real maxValue: 100
    property bool dashed: true
    property color lineColor: Theme.accent
    property color line2Color: Theme.muted
    readonly property color gridColor: Theme.track
    property bool live: true

    implicitHeight: 56

    readonly property bool drawing: live && visible && available
    property real progress: 1
    property real reveal: 1
    property real scaleTop: Math.max(1, maxValue)
    Behavior on scaleTop {
        enabled: c.drawing && c.values.length > 1
        NumberAnimation { duration: 450; easing.type: Easing.InOutSine }
    }
    NumberAnimation { id: advance; target: c; property: "progress"; from: 0; to: 1; duration: 1000 }
    NumberAnimation { id: open; target: c; property: "reveal"; from: 0; to: 1; duration: 480; easing.type: Easing.OutCubic }
    onDrawingChanged: {
        advance.stop()
        open.stop()
        progress = reveal = 1
        if (drawing) {
            if (values.length > 1) open.restart()
            requestPaint()
        }
    }
    onValuesChanged: {
        if (!drawing) return
        if (values.length > 1) advance.restart()
        else {
            advance.stop()
            progress = 1
        }
        requestPaint()
    }
    onProgressChanged: if (drawing) requestPaint()
    onRevealChanged: if (drawing) requestPaint()
    onScaleTopChanged: if (drawing) requestPaint()
    onLineColorChanged: if (drawing) requestPaint()
    onLine2ColorChanged: if (drawing) requestPaint()
    onGridColorChanged: if (drawing) requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()

    function series(ctx, arr, color, dotted) {
        const n = arr.length
        if (!n) return
        const step = (width - 4) / (points - 1)
        const start = 2 - Math.max(0, n - points - 1 + progress) * step
        const y = v => height - 2 - Math.max(0, Math.min(1, v / scaleTop)) * (height - 4)
        let x = start, last = y(arr[0])

        ctx.setLineDash(dotted ? [3, 3] : [])
        ctx.lineWidth = dotted ? 1.2 : 1.8
        ctx.strokeStyle = color
        ctx.beginPath()
        ctx.moveTo(x, last)
        for (let i = 1; i < n; i++) {
            // Draw only the elapsed fraction of the newest cubic. Linear x,
            // horizontal tangents at each sample and no overshoot at peaks.
            const t = i === n - 1 ? progress : 1
            const dx = step * t, dy = (y(arr[i]) - last) * t * t
            ctx.bezierCurveTo(x + dx / 3, last, x + 2 * dx / 3, last + dy,
                              x + dx, last + dy * (3 - 2 * t))
            x += dx
            last += dy * (3 - 2 * t)
        }
        ctx.stroke()
        if (!dotted) {
            const fill = ctx.createLinearGradient(0, 0, 0, height)
            fill.addColorStop(0, Qt.rgba(color.r, color.g, color.b, 0.26))
            fill.addColorStop(1, Qt.rgba(color.r, color.g, color.b, 0.02))
            ctx.fillStyle = fill
            ctx.lineTo(x, height)
            ctx.lineTo(start, height)
            ctx.closePath()
            ctx.fill()
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(x, last, 2, 0, Math.PI * 2)
            ctx.fill()
        }
    }

    onPaint: {
        if (!drawing || width <= 4 || height <= 4) return
        const ctx = getContext("2d")
        ctx.reset()
        ctx.clearRect(0, 0, width, height)

        ctx.lineWidth = 1
        ctx.strokeStyle = gridColor
        for (const f of [0.25, 0.5, 0.75]) {
            const gy = Math.round(height * f) + 0.5
            ctx.beginPath()
            ctx.moveTo(0, gy)
            ctx.lineTo(width, gy)
            ctx.stroke()
        }

        ctx.save()
        ctx.beginPath()
        ctx.rect(0, 0, width * reveal, height)
        ctx.clip()
        ctx.lineJoin = "round"
        series(ctx, values2, line2Color, dashed)
        series(ctx, values, lineColor, false)
        ctx.restore()
    }
}
