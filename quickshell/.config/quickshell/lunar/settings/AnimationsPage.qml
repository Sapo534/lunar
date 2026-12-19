pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    enabled: Preferences.writable
    readonly property var groups: ["windows", "workspaces", "layers", "fade", "border"]
    property string group: "windows"
    readonly property var defaults: ({ duration: 400, x1: 23, y1: 100, x2: 32, y2: 100 })
    readonly property var curve: Object.assign({}, defaults, Preferences.animations[group])
    readonly property bool managed: !!Preferences.animations[group]
    readonly property var points: [curve.x1 / 100, curve.y1 / 100, curve.x2 / 100, curve.y2 / 100, 1, 1]

    function change(patch) {
        const next = Object.assign({}, Preferences.animations)
        if (patch) next[group] = Object.assign({}, curve, patch)
        else delete next[group]
        Preferences.change({ animations: next })
    }

    onPointsChanged: {
        graph.requestPaint()
        if (visible) delayed.restart()
    }
    onVisibleChanged: {
        if (visible) delayed.restart()
        else motion.stop()
    }
    Timer { id: delayed; interval: 180; onTriggered: if (page.visible) motion.restart() }

    Panel {
        Layout.fillWidth: true
        Choice {
            Accessible.name: I18n.t("Animation group")
            model: [I18n.t("Windows"), I18n.t("Workspaces"), I18n.t("Layers"), I18n.t("Fades"), I18n.t("Borders")]
            currentIndex: page.groups.indexOf(page.group)
            onActivated: index => page.group = page.groups[index]
        }
        SwitchRow {
            text: I18n.t("Override this group")
            active: page.managed
            onSelected: value => page.change(value ? {} : null)
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 52
            radius: 8
            color: Theme.background
            Rectangle {
                id: sample
                property real progress: 0
                x: 8 + (parent.width - width - 16) * progress
                y: 8
                width: 60
                height: 36
                radius: 6
                color: Theme.control
                border.color: Theme.accent
                Rectangle {
                    x: 8; y: 8
                    width: 25; height: 4; radius: 2
                    color: Theme.accent
                }
                NumberAnimation on progress {
                    id: motion
                    running: false
                    from: 0
                    to: 1
                    duration: page.curve.duration
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: page.points
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            ValueSlider {
                label: I18n.t("Duration")
                value: page.curve.duration
                minimum: 50
                maximum: 2000
                step: 5
                unit: " ms"
                onEdited: next => page.change({ duration: next })
            }
            ActionButton {
                text: I18n.t("Replay")
                onClicked: motion.restart()
            }
        }
    }

    Panel {
        Layout.fillWidth: true
        Hint { text: I18n.t("Drag the Bézier handles or adjust the coordinates below.") }
        Canvas {
            id: graph
            Layout.fillWidth: true
            implicitHeight: 208
            readonly property real pad: 14
            readonly property color ink: Theme.accent
            readonly property color grid: Theme.border
            readonly property color handle: Theme.success
            onInkChanged: requestPaint()
            onGridChanged: requestPaint()
            onHandleChanged: requestPaint()
            function px(value) { return pad + value * (width - 2 * pad) }
            function py(value) { return height - pad - value * (height - 2 * pad) }
            onPaint: {
                const ctx = getContext("2d")
                const p = page.points
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = grid
                ctx.lineWidth = 1
                ctx.beginPath()
                for (let i = 0; i <= 4; ++i) {
                    ctx.moveTo(px(0), py(i / 4))
                    ctx.lineTo(px(1), py(i / 4))
                    ctx.moveTo(px(i / 4), py(0))
                    ctx.lineTo(px(i / 4), py(1))
                }
                ctx.stroke()
                ctx.strokeStyle = handle
                ctx.beginPath()
                ctx.moveTo(px(0), py(0))
                ctx.lineTo(px(p[0]), py(p[1]))
                ctx.moveTo(px(1), py(1))
                ctx.lineTo(px(p[2]), py(p[3]))
                ctx.stroke()
                ctx.strokeStyle = ink
                ctx.lineWidth = 3
                ctx.beginPath()
                ctx.moveTo(px(0), py(0))
                ctx.bezierCurveTo(px(p[0]), py(p[1]), px(p[2]), py(p[3]), px(1), py(1))
                ctx.stroke()
                ctx.fillStyle = handle
                for (let i = 0; i < 4; i += 2) {
                    ctx.beginPath()
                    ctx.arc(px(p[i]), py(p[i + 1]), 7, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.CrossCursor
                preventStealing: true
                property bool first
                function percent(v) { return Math.max(0, Math.min(100, Math.round(v * 100))) }
                function move(x, y) {
                    const u = percent((x - graph.pad) / (width - graph.pad * 2))
                    const v = percent((height - graph.pad - y) / (height - graph.pad * 2))
                    page.change(first ? { x1: u, y1: v } : { x2: u, y2: v })
                }
                onPressed: mouse => {
                    const p = page.points
                    first = Math.hypot(mouse.x - graph.px(p[0]), mouse.y - graph.py(p[1]))
                         <= Math.hypot(mouse.x - graph.px(p[2]), mouse.y - graph.py(p[3]))
                    move(mouse.x, mouse.y)
                }
                onPositionChanged: mouse => { if (pressed) move(mouse.x, mouse.y) }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 20
            Repeater {
                model: ["x1", "y1", "x2", "y2"]
                delegate: ValueSlider {
                    required property string modelData
                    label: modelData.toUpperCase()
                    unit: "%"
                    maximum: 100
                    value: page.curve[modelData]
                    onEdited: next => {
                        const patch = {}
                        patch[modelData] = next
                        page.change(patch)
                    }
                }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: page.width < 460 ? 1 : 3
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Linear")
                onClicked: page.change({ x1: 0, y1: 0, x2: 100, y2: 100 })
            }
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Ease out")
                onClicked: page.change({ x1: 23, y1: 100, x2: 32, y2: 100 })
            }
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Ease in-out")
                onClicked: page.change({ x1: 65, y1: 5, x2: 36, y2: 100 })
            }
        }
    }
    Hint { text: I18n.t("Editing enables the override. Turn it off and apply to restore the original timing. Hyprland reloads the configuration automatically.") }
}
