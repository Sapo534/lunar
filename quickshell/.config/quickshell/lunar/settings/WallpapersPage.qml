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
}
