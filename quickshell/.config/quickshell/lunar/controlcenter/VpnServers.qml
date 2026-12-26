pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import QtQuick.Controls.impl as Impl
import "../components"
import "../services"
import "../settings"

ColumnLayout {
    id: list
    required property VpnService backend
    required property var latency
    required property int completed
    required property bool checking
    required property bool interactive
    signal selected(var row)
    property var collapsed: ({})
    property var expanded: ({})
    property alias query: search.text
    property int order: 0
    property bool filtersOpen: false
    property bool favoritesOnly: false
    property bool availableOnly: false
    property string transport: ""
    readonly property bool filtering: favoritesOnly || availableOnly || !!transport
    readonly property var transports: {
        const values = new Set()
        for (const profile of backend.profiles)
            for (const node of profile.nodes) values.add(node.transport)
        return Array.from(values).sort()
    }
    onTransportsChanged: if (!transports.includes(transport)) transport = ""
    readonly property var rows: buildRows()
    onQueryChanged: servers.positionViewAtBeginning()
    onFilteringChanged: servers.positionViewAtBeginning()

    function toggleGroup(key) {
        const offset = servers.contentY - servers.originY
        expanded = Object.assign({}, expanded, {[key]: !expanded[key]})
        servers.forceLayout()
        servers.contentY = servers.originY + Math.max(0, Math.min(offset, servers.contentHeight - servers.height))
    }
    function rowFor(profile, node, nested = false) {
        return {kind: "node", profile, node, nested, name: node.name}
    }
    function result(profile, node) {
        return node && completed ? latency[profile + "\n" + node.id] : null
    }
    function sortRows(rows) {
        if (order === 1) rows.sort((a, b) => a.name.localeCompare(b.name))
        if (order === 2 && !checking) {
            const ms = row => result(row.profile, row.node)?.ms ?? Infinity
            rows.sort((a, b) => ms(a) - ms(b))
        }
    }
    function buildRows() {
        const out = [], pinned = []
        const filter = query.trim().toLowerCase()
        for (const profile of backend.profiles) {
            const groups = new Map()
            const rows = []
            for (const node of profile.nodes) {
                if (favoritesOnly && !node.favorite) continue
                if (availableOnly && result(profile.id, node)?.state !== "ALIVE") continue
                if (transport && node.transport !== transport) continue
                const name = node.name.trim()
                const match = !filter || (profile.name + " " + name).toLowerCase().includes(filter)
                // A transport/address match must select the exact matching endpoint.
                if (!match && !backend.describe(node).toLowerCase().includes(filter)) continue
                if (node.favorite && !favoritesOnly) pinned.push(rowFor(profile.id, node))
                // Filtered endpoints are always individual: never retarget a group click.
                if (match && !filtering && backend.options.groupServers !== false) {
                    if (!groups.has(name)) {
                        const row = rowFor(profile.id, node)
                        groups.set(name, {row, nodes: []})
                        rows.push(row)
                    }
                    groups.get(name).nodes.push(node)
                } else rows.push(rowFor(profile.id, node))
            }
            groups.forEach(({row, nodes}, name) => {
                if (nodes.length > 1) Object.assign(row, {kind: "group", key: profile.id + "\n" + name,
                    name, nodes, count: nodes.length})
            })
            if (!rows.length) continue
            out.push({kind: "header", profile: profile.id, name: profile.name,
                count: profile.nodes.length, error: !!profile.lastError})
            if (collapsed[profile.id] && !filter && !filtering) continue
            sortRows(rows)
            for (const row of rows) {
                out.push(row)
                if (row.kind === "group" && expanded[row.key])
                    for (const node of row.nodes) out.push(rowFor(profile.id, node, true))
            }
        }
        sortRows(pinned)
        return pinned.length ? [{kind: "favorites", name: I18n.t("Favorites"), count: pinned.length},
            ...pinned, ...out] : out
    }
    function groupSummary(row) {
        const total = I18n.t("Servers: %1").arg(row.count)
        if (checking || !completed || !row.nodes.every(n => result(row.profile, n))) return total
        const count = row.nodes.filter(n => result(row.profile, n)?.state === "ALIVE").length
        return total + " · " + I18n.t("Available: %1").arg(count)
    }
    function latencyColor(profile, node) {
        const item = result(profile, node)
        if (!item) return Theme.muted
        if (item.state !== "ALIVE" || item.ms > 250) return Theme.error
        if (item.ms > 150) return Qt.tint(Theme.warning, Qt.alpha(Theme.error, 0.5))
        return item.ms > 80 ? Theme.warning : Theme.success
    }
    function latencyText(profile, node) {
        if (!node) return ""
        const item = result(profile, node)
        if (!item) return checking ? "…" : ""
        return item.state === "ALIVE" ? item.ms + " " + I18n.t("ms") : I18n.t("Failed")
    }
    RowLayout {
        Layout.fillWidth: true
        Field {
            id: search
            clip: true
            Layout.fillWidth: true
            Layout.preferredHeight: 34
            placeholder: I18n.t("Search servers…")
        }
        IconButton {
            visible: !!list.query
            glyph: "close"
            icon.width: 16
            icon.height: 16
            implicitWidth: 30
            text: I18n.t("Clear search")
            onClicked: search.clear()
        }
        Choice {
            Layout.fillWidth: false
            Layout.preferredWidth: list.width < 400 ? 140 : 174
            font.pixelSize: list.width < 400 ? 11 : 13
            Accessible.name: I18n.t("Sort servers")
            model: [I18n.t("Provider order"), I18n.t("Name"), I18n.t("Latency")]
            currentIndex: list.order
            displayText: model[list.order]
            onActivated: index => list.order = index
        }
        ActionButton {
            text: I18n.t("Filters")
            checked: list.filtersOpen || list.filtering
            onClicked: list.filtersOpen = !list.filtersOpen
        }
    }
    RowLayout {
        visible: list.filtersOpen
        Layout.fillWidth: true
        IconButton {
            glyph: "star-filled"
            active: list.favoritesOnly
            text: I18n.t("Favorites only")
            onClicked: list.favoritesOnly = !list.favoritesOnly
        }
        IconButton {
            glyph: "check"
            active: list.availableOnly
            text: I18n.t("Available only")
            onClicked: list.availableOnly = !list.availableOnly
        }
        Choice {
            Accessible.name: I18n.t("Transport")
            model: [I18n.t("All transports")].concat(list.transports.map(t => t.toUpperCase()))
            currentIndex: list.transports.indexOf(list.transport) + 1
            displayText: list.transport.toUpperCase() || I18n.t("All transports")
            onActivated: index => list.transport = list.transports[index - 1] || ""
        }
        IconButton {
            glyph: "close"
            text: I18n.t("Clear filters")
            onClicked: {
                list.availableOnly = list.favoritesOnly = false
                list.transport = ""
                list.filtersOpen = false
            }
        }
    }
    Hint {
        visible: !list.rows.length
        text: list.availableOnly && !list.completed ? I18n.t("Check servers to see availability.") : I18n.t("No matches")
    }
    ListView {
        id: servers
        Layout.fillWidth: true
        Layout.fillHeight: true
        // Reserve room for a group header and two complete server rows.
        Layout.preferredHeight: 30 + 2 * (48 + spacing)
        clip: true
        spacing: 5
        boundsBehavior: Flickable.StopAtBounds
        Controls.ScrollBar.vertical: Controls.ScrollBar {}
        model: list.rows
        delegate: RowLayout {
            id: line
            required property var modelData
            readonly property var row: modelData
            readonly property bool group: row.kind === "group"
            readonly property bool header: !row.node
            readonly property var current: list.backend.selection
            readonly property bool chosen: !header && current?.profile === row.profile
                && (group ? row.nodes.some(n => n.id === current.node) : row.node.id === current.node)
            readonly property string flag: (row.name.match(/[\uD83C][\uDDE6-\uDDFF][\uD83C][\uDDE6-\uDDFF]/) || [""])[0]
            readonly property string title: row.name.replace(flag, "").trim() || row.name
            width: servers.width - 8
            height: header ? 30 : 48
            ActionButton {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                Layout.leftMargin: line.row.nested ? 16 : 0
                horizontalPadding: 12
                checked: line.chosen
                enabled: line.header || list.interactive
                activeFocusOnTab: line.row.kind !== "favorites"
                text: line.row.name
                onClicked: {
                    if (line.row.kind === "header") {
                        const key = line.row.profile
                        list.collapsed = Object.assign({}, list.collapsed, {[key]: !list.collapsed[key]})
                    } else if (!line.header) list.selected(line.row)
                }
                contentItem: RowLayout {
                    spacing: 10
                    Impl.IconImage {
                        visible: line.header
                        sourceSize: Qt.size(16, 16)
                        source: Qt.resolvedUrl("../icons/" + (line.row.kind === "favorites" ? "star-filled"
                             : list.collapsed[line.row.profile] && !list.query.trim() && !list.filtering ? "chevron-right" : "chevron-down") + ".svg")
                        color: Theme.accent
                    }
                    Text {
                        visible: !line.header
                        Layout.preferredWidth: 16
                        horizontalAlignment: Text.AlignHCenter
                        text: line.flag
                        font.family: "Noto Color Emoji"
                        font.pixelSize: 14
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2
                        Hint {
                            Layout.minimumWidth: 0
                            maximumLineCount: 1
                            elide: Text.ElideRight
                            text: line.title + (line.header ? " · " + line.row.count : "")
                                + (line.row.nested ? " · " + line.row.node.id.slice(-6) : "")
                            color: line.row.error ? Theme.warning : line.chosen ? Theme.accent
                                : line.header ? Theme.secondary : Theme.text
                            font.bold: line.chosen || line.header
                        }
                        Hint {
                            Layout.minimumWidth: 0
                            visible: !line.header
                            maximumLineCount: 1
                            elide: Text.ElideRight
                            font.pixelSize: 10
                            text: line.group ? list.groupSummary(line.row)
                                : list.backend.describe(line.row.node)
                        }
                    }
                    Impl.IconImage {
                        visible: line.chosen || !!line.row.error
                        source: Qt.resolvedUrl(line.row.error ? "../icons/alert.svg" : "../icons/check.svg")
                        sourceSize: Qt.size(16, 16)
                        color: line.row.error ? Theme.warning : Theme.accent
                        Accessible.name: I18n.t(line.row.error ? "SUBSCRIPTIONS · using cached list" : "ACTIVE")
                    }
                    Text {
                        visible: !!text
                        text: list.latencyText(line.row.profile, line.row.node)
                        color: list.latencyColor(line.row.profile, line.row.node)
                        font.family: "monospace"
                        font.pixelSize: 11
                    }
                }
            }
            IconButton {
                visible: !line.header
                icon.width: 17
                icon.height: 17
                active: !line.group && !!line.row.node?.favorite
                enabled: line.group || list.interactive
                glyph: line.group ? (list.expanded[line.row.key] ? "chevron-down" : "chevron-right")
                    : active ? "star-filled" : "star"
                text: I18n.t(line.group
                    ? (list.expanded[line.row.key] ? "Collapse server group" : "Expand server group")
                    : active ? "Remove from favorites" : "Add to favorites")
                onClicked: {
                    if (line.group) list.toggleGroup(line.row.key)
                    else list.backend.command(["favorite", line.row.profile, line.row.node.id, active ? "off" : "on"])
                }
            }
        }
    }
}
