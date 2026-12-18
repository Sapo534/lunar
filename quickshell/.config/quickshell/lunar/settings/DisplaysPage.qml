pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../components"
import "../services"

ColumnLayout {
    id: page
    spacing: 12
    property var before: []
    property var layout: []
    property int current: 0
    property string message: ""
    property int seconds: 0
    property bool answering: false
    property bool testing: false
    readonly property bool dirty: JSON.stringify(before) !== JSON.stringify(layout)
    readonly property bool canTest: dirty && !map.overlap && !testing && !Preferences.pending
    readonly property var output: layout[current] ?? ({})
    readonly property var resolutions: Array.from(new Set((output.modes ?? []).map(mode => mode.split("@")[0])))
    readonly property string resolution: (output.mode ?? "").split("@")[0]
    readonly property var rates: (output.modes ?? []).filter(mode => mode.startsWith(resolution + "@"))
    readonly property var scales: Array.from(new Set([0.75, 1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3, 4,
                                                      output.scale ?? 1])).sort((a, b) => a - b)
    readonly property var helper: ["/usr/bin/env", "python", "-B", Quickshell.shellPath("scripts/displays.py")]

    function refresh() {
        if (visible && !testing && !probe.running) probe.running = true
    }

    function receive(outputs) {
        if (testing || JSON.stringify(outputs) === JSON.stringify(before)) return
        const name = output.name
        if (dirty) message = "Displays changed. Review the new layout."
        else if (!before.length) message = ""
        before = outputs
        layout = outputs
        current = Math.max(0, outputs.findIndex(o => o.name === name))
    }

    function update(patch, index = current) {
        if (testing) return
        message = ""
        layout = layout.map((item, i) => i === index ? Object.assign({}, item, patch) : item)
    }

    function align() {
        let x = 0
        layout = layout.map((item, i) => {
            const next = Object.assign({}, item, { x, y: 0 })
            x += map.boxes[i].w
            return next
        })
        message = ""
    }

    function cancel() {
        if (testing) answer(false)
        else {
            layout = before
            message = ""
        }
    }

    function test(automatic = false) {
        if (testing || !layout.length || Preferences.pending || (!automatic && !canTest)) return
        message = ""
        testing = true
        answering = false
        seconds = 0
        trial.request = JSON.stringify({ before, layout, automatic }) + "\n"
        trial.running = true
    }

    function answer(keep) {
        if (!testing || answering || (keep && !seconds)) return
        answering = true
        trial.write(keep ? "keep\n" : "revert\n")
    }

    onVisibleChanged: if (visible) refresh()
    Timer {
        interval: 3000
        running: page.visible && !page.testing
        repeat: true
        onTriggered: page.refresh()
    }
    Process {
        id: probe
        command: page.helper.concat(["list"])
        stdout: SplitParser {
            onRead: line => page.receive(JSON.parse(line))
        }
        onExited: (code, status) => {
            if ((code !== 0 || status !== 0) && !page.testing) {
                page.receive([])
                page.message = code === 3 ? "This display layout is unsupported." : "Cannot reach Hyprland."
            }
        }
    }
    Process {
        id: trial
        property string request
        command: page.helper.concat(["test"])
        stdinEnabled: true
        onStarted: write(request)
        stdout: SplitParser {
            onRead: line => page.seconds = Number(line)
        }
        onExited: (code, status) => {
            page.testing = false
            page.seconds = 0
            page.layout = page.before
            page.message = status !== 0 ? "Display test interrupted."
                : code === 0 ? "Display layout saved."
                : code === 2 ? "Display changes reverted."
                : code === 3 ? "Check display settings and managed files."
                : code === 4 ? "Displays changed. Review the new layout."
                : "Display test failed. Check the current layout."
            page.refresh()
        }
    }

    Hint {
        visible: !!page.message || !page.layout.length
        text: I18n.t(page.message || "Reading displays…")
    }
    ColumnLayout {
        visible: page.layout.length > 0
        Layout.fillWidth: true
        spacing: 12
        DisplayMap {
            id: map
            outputs: page.layout
            current: page.current
            onSelected: index => page.current = index
            onMoved: (index, x, y) => page.update({ x, y }, index)
        }
        Hint {
            visible: map.overlap
            color: Theme.warning
            text: I18n.t("Displays overlap. Move them apart or arrange them in a row.")
        }
        GridLayout {
            Layout.fillWidth: true
            columns: page.width < 520 ? 1 : 2
            Choice {
                Accessible.name: I18n.t("Display")
                model: page.layout.map(item => item.name + (item.model ? " · " + item.model : ""))
                currentIndex: page.current
                onActivated: index => page.current = index
            }
            ActionButton {
                Layout.fillWidth: true
                text: I18n.t("Arrange in a row")
                enabled: page.layout.length > 1
                onClicked: page.align()
            }
        }
        Panel {
            Layout.fillWidth: true
            GridLayout {
                Layout.fillWidth: true
                columns: page.width < 480 ? 1 : 2
                columnSpacing: 12
                Hint { text: I18n.t("Resolution") }
                Choice {
                    Accessible.name: I18n.t("Resolution")
                    model: page.resolutions
                    currentIndex: page.resolutions.indexOf(page.resolution)
                    onActivated: index => {
                        const prefix = page.resolutions[index] + "@"
                        page.update({ mode: page.output.modes.find(mode => mode.startsWith(prefix)) })
                    }
                }
                Hint { text: I18n.t("Refresh rate") }
                Choice {
                    Accessible.name: I18n.t("Refresh rate")
                    model: page.rates.map(mode => mode.split("@")[1])
                    currentIndex: page.rates.indexOf(page.output.mode)
                    onActivated: index => page.update({ mode: page.rates[index] })
                }
                Hint { text: I18n.t("Scale") }
                Choice {
                    Accessible.name: I18n.t("Scale")
                    model: page.scales.map(scale => Math.round(scale * 100) + "%")
                    currentIndex: page.scales.indexOf(page.output.scale)
                    onActivated: index => page.update({ scale: page.scales[index] })
                }
                Hint { text: I18n.t("Rotation") }
                Choice {
                    Accessible.name: I18n.t("Rotation")
                    model: ["0°", "90°", "180°", "270°"].concat(
                        ["0°", "90°", "180°", "270°"].map(angle => I18n.t("Flipped") + " · " + angle))
                    currentIndex: page.output.transform ?? 0
                    onActivated: index => page.update({ transform: index })
                }
                Hint { text: "VRR" }
                Choice {
                    Accessible.name: "VRR"
                    enabled: !!page.output.vrrCapable
                    model: enabled ? [I18n.t("Hyprland default"), I18n.t("Off"), I18n.t("On"), I18n.t("Fullscreen only")]
                                   : [I18n.t("Unsupported")]
                    currentIndex: enabled ? (page.output.vrr ?? -1) + 1 : 0
                    onActivated: index => page.update({ vrr: index - 1 })
                }
            }
            SwitchRow {
                text: page.output.hdrCapable ? "HDR" : "HDR · " + I18n.t("Unsupported")
                enabled: !!page.output.hdrCapable
                active: !!page.output.hdr
                onSelected: value => page.update({ hdr: value })
            }
        }
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Test automatic layout")
            enabled: !page.testing && !page.dirty && !Preferences.pending
            onClicked: page.test(true)
        }
        Hint { text: I18n.t("Confirm within 15 seconds to save. Keeping the automatic layout removes saved display rules.") }
    }
}
