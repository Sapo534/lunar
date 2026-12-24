pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import QtQuick.Dialogs
import Quickshell
import "../services"

ColumnLayout {
    id: page
    required property var images
    signal refresh()
    signal editPalette()
    property string output: ""
    readonly property var assignments: Preferences.wallpapers
    readonly property var outputs: unique([""].concat(Quickshell.screens.map(screen => screen.name),
                                                     Object.keys(assignments)))
    readonly property var gallery: unique(images.concat(Object.values(assignments).map(entry => entry?.path)))
    readonly property var selection: assignments[output] ?? assignments[""] ?? ({})
    readonly property string current: selection.path ?? ""
    readonly property var modes: ["cover", "contain", "tile"]
    readonly property int mode: Math.max(0, modes.indexOf(selection.fit))
    spacing: 12
    enabled: Preferences.writable

    function unique(values) {
        return values.filter((item, index) => typeof item === "string" && values.indexOf(item) === index)
    }

    function url(path) {
        return path ? "file://" + path.split("/").map(encodeURIComponent).join("/") : ""
    }

    function select(path, fit) {
        const next = Object.assign({}, assignments)
        if (path) next[output] = { path, fit }
        else delete next[output]
        Preferences.change({ wallpapers: next })
    }

    function paletteFrom(samples) {
        // Prefer a distinct color over the most frequent neutral in a photograph.
        let hue = 0, chroma = 0
        for (const c of samples) {
            const range = Math.max(c.r, c.g, c.b) - Math.min(c.r, c.g, c.b)
            if (range > chroma) {
                hue = c.hslHue
                chroma = range
            }
        }
        const dark = Theme.background.hslLightness < 0.5
        const saturation = chroma < 0.02 ? 0 : Math.min(0.82, 0.36 + chroma)
        function neutral(lightness) {
            return Qt.hsla(hue, saturation * 0.25, lightness, 1).toString()
        }
        function luminance(c) {
            function linear(v) {
                return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
            }
            return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b)
        }
        // Control is the least contrasting of the three backgrounds. Leave
        // headroom above 4.5:1 for rounding to eight-bit color channels.
        const control = Qt.hsla(hue, saturation * 0.25, dark ? 0.16 : 0.89, 1)
        const base = luminance(control) + 0.05
        function foreground(h, s) {
            for (let step = 0; step < 25; ++step) {
                const color = Qt.hsla(h, s, 0.5 + (dark ? step : -step) / 50, 1)
                const ratio = (luminance(color) + 0.05) / base
                if ((dark ? ratio : 1 / ratio) >= 4.6) return color.toString()
            }
            return dark ? "#ffffff" : "#000000"
        }
        return {
            background: neutral(dark ? 0.075 : 0.96), surface: neutral(dark ? 0.115 : 0.995),
            control: control.toString(), border: neutral(dark ? 0.28 : 0.76),
            text: neutral(dark ? 0.94 : 0.12), muted: foreground(hue, saturation * 0.18),
            accent: saturation ? foreground(hue, saturation) : neutral(dark ? 0.78 : 0.22),
            success: foreground(0.41, 0.54),
            warning: foreground(0.105, 0.85), error: foreground(0.99, 0.79)
        }
    }

    // Each request owns its quantizer. Discard its result if the draft or view changes.
    property bool generationFailed: false
    function stopGeneration() {
        generator.active = false
        generationFailed = false
    }
    function failGeneration() {
        generator.active = false
        generationFailed = true
    }
    onCurrentChanged: stopGeneration()
    onOutputChanged: stopGeneration()
    onVisibleChanged: stopGeneration()
    onEnabledChanged: stopGeneration()
    Connections {
        target: Preferences
        function onDraftChanged() { page.stopGeneration() }
        function onSavedChanged() { page.stopGeneration() }
    }
    Loader {
        id: generator
        active: false
        visible: false
        sourceComponent: ColorQuantizer {
            source: page.url(page.current)
            depth: 4
            rescaleSize: 128
            onColorsChanged: {
                if (!generator.active) return
                if (!colors.length) return page.failGeneration()
                const result = page.paletteFrom(colors)
                generator.active = false
                Preferences.change({ theme: "user", palette: result })
                page.editPalette()
            }
        }
    }
    Timer {
        interval: 5000
        running: generator.active
        onTriggered: page.failGeneration()
    }

    onOutputsChanged: if (!outputs.includes(output)) output = ""

    FileDialog {
        id: chooser
        title: I18n.t("Choose a wallpaper")
        nameFilters: [I18n.t("Images") + " (*.jpg *.jpeg *.png *.webp *.bmp)"]
        onAccepted: {
            const file = selectedFile.toString()
            if (file.startsWith("file:///"))
                page.select(decodeURIComponent(file.slice(7)), page.modes[page.mode])
        }
    }

    GridLayout {
        columns: page.width < 460 ? 1 : 2
        Layout.fillWidth: true
        Choice {
            Accessible.name: I18n.t("Display")
            model: page.outputs.map(name => name || I18n.t("All displays"))
            currentIndex: page.outputs.indexOf(page.output)
            onActivated: index => page.output = page.outputs[index]
        }
        Choice {
            Accessible.name: I18n.t("Scaling")
            model: [I18n.t("Cover"), I18n.t("Contain"), I18n.t("Tile")]
            currentIndex: page.mode
            enabled: !!page.current
            onActivated: index => page.select(page.current, page.modes[index])
        }
    }

    Rectangle {
        Layout.fillWidth: true
        implicitHeight: Math.min(290, width * 0.53)
        color: Theme.surface
        radius: 8
        clip: true
        Image {
            id: preview
            anchors.fill: parent
            source: page.visible ? page.url(page.current) : ""
            sourceSize.width: page.mode === 2 ? 140 : 1200
            asynchronous: true
            fillMode: [Image.PreserveAspectCrop, Image.PreserveAspectFit, Image.Tile][page.mode]
        }
        Text {
            anchors.centerIn: parent
            visible: !page.current || preview.status === Image.Error
            text: I18n.t(page.current ? "Cannot load image" : "Choose a wallpaper")
            font.family: "monospace"
            font.pixelSize: 13
            color: Theme.muted
        }
    }
    Hint {
        visible: !!page.current
        text: page.current
        elide: Text.ElideMiddle
        maximumLineCount: 1
    }
    ListView {
        Layout.fillWidth: true
        implicitHeight: 100
        visible: count > 0
        orientation: ListView.Horizontal
        clip: true
        spacing: 10
        model: page.gallery
        Controls.ScrollBar.horizontal: Controls.ScrollBar {}
        delegate: Controls.AbstractButton {
            id: tile
            required property string modelData
            width: 140
            height: 88
            padding: 4
            text: modelData.split("/").pop()
            Accessible.name: text
            checked: page.current === modelData
            onClicked: page.select(modelData, page.modes[page.mode])
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            background: Rectangle {
                color: Theme.surface
                border.color: tile.checked || tile.visualFocus ? Theme.accent : Theme.border
                border.width: 2
                radius: 6
            }
            contentItem: Image {
                source: page.visible ? page.url(tile.modelData) : ""
                sourceSize.width: 280
                asynchronous: true
                fillMode: Image.PreserveAspectCrop
                clip: true
            }
        }
    }

    GridLayout {
        Layout.fillWidth: true
        columns: page.width < 550 ? 1 : 3
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Open image…")
            onClicked: chooser.open()
        }
        ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Refresh")
            onClicked: page.refresh()
        }
        ActionButton {
            Layout.fillWidth: true
            enabled: !!page.assignments[page.output]
            text: I18n.t("Clear assignment")
            onClicked: page.select("", "")
        }
    }
    Hint {
        text: I18n.t("The gallery includes Pictures/Wallpapers. A display assignment overrides the default. Apply updates the running wallpaper immediately.")
    }
    ActionButton {
        Layout.fillWidth: true
        text: I18n.t(generator.active ? "Generating palette…" : "Generate palette")
        enabled: preview.status === Image.Ready && !generator.active
        onClicked: {
            page.generationFailed = false
            generator.active = true
        }
    }
    Hint {
        text: I18n.t(page.generationFailed ? "Could not extract colors. Try another image."
            : "Replace the custom palette in your draft using this image. Review the colors before applying.")
        color: page.generationFailed ? Theme.warning : Theme.muted
    }
}
