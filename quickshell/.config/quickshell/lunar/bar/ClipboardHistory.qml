pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell
import Quickshell.Io
import "../components"
import "../services"
import "../settings" as Settings
import "HistoryLayout.js" as History

ColumnLayout {
    id: view
    property alias searchField: search
    signal closeRequested()
    spacing: 10
    Keys.onEscapePressed: closeRequested()
    readonly property string helper: Quickshell.env("HOME") + "/.local/bin/lunar-clipboard"
    property var snapshot: null
    property string error: ""
    property string today: History.day(Date.now())
    property int current: 0
    property int generation: 0
    property var revealed: null
    property var thumbnails: ({})
    property bool images: false
    readonly property var entries: snapshot?.entries ?? []
    readonly property var dates: History.dates(entries)
    readonly property var grid: History.layout(entries, Math.max(1, viewport.width - 10), today,
        search.text.trim().toLowerCase(), snapshot?.separateImages ? (images ? 2 : 1) : type.currentIndex,
        date.currentIndex > 0 ? History.day(dates[date.currentIndex - 1]) : null,
        sensitivity.currentIndex, sort.currentIndex === 1)

    function dateLabel(at) {
        if (!at) return I18n.t("Unknown date")
        if (History.day(at) === today) return I18n.t("Today")
        return new Date(at).toLocaleDateString(I18n.locale, "d MMM yyyy")
    }

    function visibleCell(cell) {
        return cell && cell.y < viewport.contentY + viewport.height
            && cell.y + cell.height > viewport.contentY
    }

    function select(index) {
        const cell = grid.tiles[index]
        if (!cell) return
        current = index
        if (cell.y < viewport.contentY) viewport.contentY = cell.y
        else if (cell.y + cell.height > viewport.contentY + viewport.height)
            viewport.contentY = Math.max(cell.y, cell.y + cell.height - viewport.height)
    }

    function activate(index) {
        const cell = grid.tiles[index]
        if (!cell || action.running || loading.running) return
        if (!visibleCell(cell)) {
            select(index)
            return
        }
        current = index
        const row = cell.row
        error = ""
        action.request = { id: row.id, index, generation,
            operation: row.masked && revealed?.id !== row.id ? "reveal" : "copy" }
        action.exec([helper, action.request.operation, row.id, snapshot.token])
    }

    function navigate(event, index) {
        if (event.key === Qt.Key_Up || event.key === Qt.Key_Down)
            select(index + (event.key === Qt.Key_Up ? -1 : 1))
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (!event.isAutoRepeat) activate(index)
        } else if (event.key === Qt.Key_Escape) closeRequested()
        else return
        event.accepted = true
        search.forceActiveFocus()
    }

    function refresh() {
        if (loading.running || action.running) return
        snapshot = null
        error = ""
        images = false
        date.currentIndex = 0
        today = History.day(Date.now())
        loading.running = true
        search.forceActiveFocus()
    }
    Component.onCompleted: refresh()
    onGridChanged: {
        generation++
        current = 0
        revealed = null
        thumbnails = {}
        viewport.contentY = 0
        fetchImages.restart()
    }
    onCurrentChanged: revealed = null
    Timer {
        interval: 1000
        repeat: true
        running: view.visible
        onTriggered: view.today = History.day(Date.now())
    }
    Process {
        id: loading
        command: [view.helper, "list"]
        stdout: StdioCollector { id: listResult }
        onExited: (code, status) => {
            if (!code && !status) {
                try {
                    view.snapshot = JSON.parse(listResult.text)
                    return
                } catch (error) {}
            }
            view.error = "Could not load clipboard history"
        }
    }
    Process {
        id: action
        property var request
        stdout: StdioCollector { id: result }
        onExited: (code, status) => {
            const r = request
            if (r.generation !== view.generation || view.grid.tiles[r.index]?.row.id !== r.id) return
            if (!code && !status) {
                if (r.operation === "copy") return view.closeRequested()
                if (r.index !== view.current || !view.visibleCell(view.grid.tiles[r.index])) return
                try {
                    view.revealed = { id: r.id, text: JSON.parse(result.text).preview }
                    return
                } catch (error) {}
            }
            view.revealed = null
            view.error = code === 3 ? "History changed. Refresh to continue." : "Could not copy entry"
        }
    }

    // One decoder at a time. Discard results from a previous view or a tile
    // that scrolled away; never associate image data with a delegate index.
    Timer {
        id: fetchImages
        interval: 40
        onTriggered: {
            const keep = {}
            let next = ""
            for (let i = viewport.first; i < viewport.last; ++i) {
                const cell = view.grid.cells[i]
                if (!cell?.row?.image || cell.row.masked || !view.visibleCell(cell)) continue
                const key = cell.row.id
                if (key in view.thumbnails) keep[key] = view.thumbnails[key]
                else if (!next) next = key
            }
            view.thumbnails = keep
            if (next && !decoder.running) {
                decoder.key = next
                decoder.generation = view.generation
                decoder.exec([view.helper, "thumbnail", next, view.snapshot.token])
            }
        }
    }
    Process {
        id: decoder
        property string key
        property int generation
        stdout: StdioCollector { id: decoded }
        onExited: (code, status) => {
            if (generation === view.generation) {
                let source = ""
                if (!code && !status) {
                    try { source = JSON.parse(decoded.text).source } catch (error) {}
                }
                view.thumbnails = Object.assign({}, view.thumbnails, { [key]: source })
                if (code === 3) view.error = "History changed. Refresh to continue."
            }
            fetchImages.restart()
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Text {
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: I18n.t("Clipboard history")
            color: Theme.text
            font.family: "monospace"
            font.pixelSize: 15
            font.bold: true
        }
        Text {
            text: view.grid.tiles.length
            color: Theme.muted
            font.family: "monospace"
        }
        IconButton { glyph: "refresh"; text: I18n.t("Refresh"); onClicked: view.refresh() }
        IconButton { glyph: "close"; text: I18n.t("Close"); onClicked: view.closeRequested() }
    }
    Controls.TextField {
        id: search
        Layout.fillWidth: true
        implicitHeight: 36
        leftPadding: 12
        color: Theme.text
        placeholderTextColor: Theme.muted
        selectionColor: Theme.accent
        selectedTextColor: Theme.accentText
        placeholderText: I18n.t("Search history…")
        Accessible.name: placeholderText
        font.family: "monospace"
        font.pixelSize: 13
        Keys.priority: Keys.BeforeItem
        Keys.onPressed: event => view.navigate(event, view.current)
        background: Rectangle {
            radius: 7
            color: Theme.control
            border.color: search.activeFocus ? Theme.accent : Theme.border
        }
    }
    RowLayout {
        visible: view.snapshot?.separateImages ?? false
        Layout.fillWidth: true
        Settings.ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Text")
            checked: !view.images
            onClicked: { view.images = false; search.forceActiveFocus() }
        }
        Settings.ActionButton {
            Layout.fillWidth: true
            text: I18n.t("Images")
            checked: view.images
            onClicked: { view.images = true; search.forceActiveFocus() }
        }
    }
    FontMetrics { id: filterFont; font: sort.font }
    component Filter: Settings.Choice {
        readonly property int naturalWidth: leftPadding + rightPadding
            + Math.ceil(Math.max(...model.map(label => filterFont.advanceWidth(label))))
        Layout.preferredWidth: naturalWidth
    }
    GridLayout {
        Layout.fillWidth: true
        readonly property int fullWidth: sort.naturalWidth + date.naturalWidth + sensitivity.naturalWidth
            + 2 * columnSpacing + (type.visible ? type.naturalWidth + columnSpacing : 0)
        columns: view.width < fullWidth ? 2 : type.visible ? 4 : 3
        Filter {
            id: sort
            Accessible.name: I18n.t("Sort history")
            model: [I18n.t("Newest first"), I18n.t("Oldest first")]
        }
        Filter {
            id: type
            visible: !view.snapshot?.separateImages
            Accessible.name: I18n.t("Content type")
            model: [I18n.t("All types"), I18n.t("Text"), I18n.t("Images")]
        }
        Filter {
            id: date
            Accessible.name: I18n.t("Capture date")
            model: [I18n.t("All dates")].concat(view.dates.map(at => view.dateLabel(at)))
        }
        Filter {
            id: sensitivity
            Accessible.name: I18n.t("Sensitivity")
            model: [I18n.t("Any sensitivity"), I18n.t("Ordinary"), I18n.t("Sensitive")]
        }
    }
    Text {
        visible: !!view.error
        Layout.fillWidth: true
        text: I18n.t(view.error)
        wrapMode: Text.Wrap
        color: Theme.error
        font.family: "monospace"
        font.pixelSize: 12
    }
    Flickable {
        id: viewport
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, view.grid.height)
        boundsBehavior: Flickable.StopAtBounds
        Controls.ScrollBar.vertical: Controls.ScrollBar {}
        readonly property int first: History.first(view.grid.cells, Math.floor(contentY / 200) * 200 - 310)
        readonly property int last: History.first(view.grid.cells, Math.ceil((contentY + height) / 200) * 200)
        onContentYChanged: {
            if (view.revealed && !view.visibleCell(view.grid.tiles[view.current])) view.revealed = null
            fetchImages.restart()
        }
        onHeightChanged: {
            if (view.revealed && !view.visibleCell(view.grid.tiles[view.current])) view.revealed = null
            fetchImages.restart()
        }
        Repeater {
            model: Math.max(0, viewport.last - viewport.first)
            delegate: Item {
                id: slot
                required property int index
                readonly property var cell: view.grid.cells[viewport.first + index]
                x: cell?.x ?? 0
                y: cell?.y ?? 0
                width: cell?.width ?? 0
                height: cell?.height ?? 0
                Text {
                    visible: slot.cell && !slot.cell.row
                    anchors.verticalCenter: parent.verticalCenter
                    text: visible ? view.dateLabel(slot.cell.at)
                        + (slot.cell.hour < 0 ? "" : "  ·  " + String(slot.cell.hour).padStart(2, "0") + ":00") : ""
                    color: Theme.secondary
                    font.family: "monospace"
                    font.pixelSize: 12
                    font.bold: true
                }
                Loader {
                    anchors.fill: parent
                    active: !!slot.cell?.row
                    sourceComponent: Tile { cell: slot.cell }
                }
            }
        }
        Text {
            anchors.centerIn: parent
            visible: !view.entries.length || !view.grid.tiles.length
            text: view.error ? "" : loading.running ? I18n.t("Working…")
                : I18n.t(view.entries.length ? "No matches" : "Clipboard history is empty")
            color: Theme.muted
            font.family: "monospace"
            font.pixelSize: 12
        }
    }

    component Tile: Controls.AbstractButton {
        id: tile
        required property var cell
        readonly property var entry: cell?.row
        readonly property bool inView: !!entry && view.visibleCell(cell)
        readonly property bool masked: !!entry?.masked && view.revealed?.id !== entry.id
        readonly property string preview: masked ? "" : entry?.masked ? view.revealed?.text ?? "" : entry?.preview ?? ""
        property string pressedId
        property int pressedGeneration
        hoverEnabled: true
        Accessible.name: masked ? I18n.t("Reveal sensitive entry") : entry?.image ? I18n.t("Images") : preview
        Accessible.ignored: !inView
        Accessible.selected: view.current === cell?.index
        Accessible.onPressAction: if (inView) view.activate(cell.index)
        focusPolicy: Qt.NoFocus
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onPressed: { pressedId = entry.id; pressedGeneration = view.generation }
        onClicked: {
            if (inView && pressedId === entry.id && pressedGeneration === view.generation) {
                view.activate(cell.index)
                search.forceActiveFocus()
            }
        }
        background: Rectangle {
            radius: 9
            color: tile.hovered ? Theme.hover : Theme.surface
            border.color: view.current === tile.cell?.index ? Theme.accent : Theme.border
            border.width: view.current === tile.cell?.index ? 2 : 1
        }
        contentItem: Item {
            Image {
                anchors.fill: parent
                anchors.margins: 8
                anchors.bottomMargin: 30
                fillMode: Image.PreserveAspectFit
                cache: false
                asynchronous: true
                source: tile.entry?.image && !tile.masked ? view.thumbnails[tile.entry.id] ?? "" : ""
            }
            Text {
                anchors.fill: parent
                anchors.margins: 12
                anchors.bottomMargin: 29
                textFormat: Text.PlainText
                text: tile.entry?.image && view.thumbnails[tile.entry.id] === ""
                    ? I18n.t("Preview unavailable") : tile.preview
                color: Theme.text
                wrapMode: Text.Wrap
                elide: Text.ElideRight
                font.family: "monospace"
                font.pixelSize: 12
                clip: true
            }
            Text {
                anchors.left: parent.left
                anchors.leftMargin: 12
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 9
                color: tile.entry?.sensitive ? Theme.warning : Theme.muted
                font.family: "monospace"
                font.pixelSize: 10
                text: (tile.entry?.at ? Qt.formatTime(new Date(tile.entry.at), "hh:mm") + "  ·  " : "")
                    + (tile.masked ? I18n.t("Reveal sensitive entry") : tile.entry?.sensitive
                        ? I18n.t("Sensitive") : I18n.t(tile.entry?.image ? "Images" : "Text"))
            }
            Loader {
                anchors.fill: parent
                anchors.margins: 6
                anchors.bottomMargin: 28
                active: tile.masked && tile.inView && view.visible
                sourceComponent: Spoiler {}
            }
        }
    }

    component Spoiler: Canvas {
        id: dots
        readonly property var colors: [Theme.accent, Theme.text, Theme.warning, Theme.success, Theme.muted]
        property var particles: []
        onColorsChanged: requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            ctx.fillStyle = Theme.surface
            ctx.fillRect(0, 0, width, height)
            const t = view.snapshot?.reducedMotion ? 0 : Date.now() / 1000
            const count = Math.floor(width * height / 145)
            while (particles.length < count) {
                particles.push({ x: Math.random(), y: Math.random(), speed: 0.3 + Math.random(),
                    phase: Math.random() * 6.28, radius: 1 + Math.random() * 1.7 })
            }
            for (let i = 0; i < count; ++i) {
                const p = particles[i]
                const a = t * p.speed + p.phase
                ctx.globalAlpha = 0.55 + 0.37 * Math.sin(a * 2.8 + Math.cos(a * 1.3))
                ctx.fillStyle = colors[i % colors.length]
                ctx.beginPath()
                ctx.arc(p.x * width + 6 * Math.sin(a), p.y * height + 7 * Math.cos(a * 0.8), p.radius, 0, 6.284)
                ctx.fill()
            }
            ctx.globalAlpha = 1
        }
        Timer {
            interval: 66
            repeat: true
            running: !view.snapshot?.reducedMotion
            onTriggered: dots.requestPaint()
        }
    }
}
