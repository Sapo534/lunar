.pragma library

function day(time) {
    if (!time) return ""
    const date = new Date(time)
    return date.getFullYear() + "-" + String(date.getMonth() + 1).padStart(2, "0")
        + "-" + String(date.getDate()).padStart(2, "0")
}

function dates(entries) {
    const days = new Map()
    for (const entry of entries) days.set(day(entry.at), entry.at)
    return Array.from(days.values()).sort((a, b) => b - a)
}

// Keep the navigation order independent of the number of columns.
function layout(entries, width, today, query, type, date, sensitivity, oldest) {
    const columns = Math.max(1, Math.min(3, Math.floor((width + 10) / 210)))
    const tileWidth = Math.floor((width + 10) / columns) - 10
    const bottoms = Array(columns).fill(0)
    const cells = [], tiles = []
    let group = null
    const rows = entries.map((row, position) => ({ row, position })).filter(({ row }) =>
        (!type || (type === 2) === row.image)
        && (date === null || date === day(row.at))
        && (!sensitivity || (sensitivity === 2) === row.sensitive)
        && (!query || (!row.masked && row.preview.toLowerCase().includes(query))))
    // Qt's JS sort can reorder ties. Preserve cliphist order for undated
    // entries and captures in the same millisecond.
    rows.sort((a, b) => {
        const dated = Number(!a.row.at) - Number(!b.row.at)
        const order = b.row.at - a.row.at || a.position - b.position
        return dated || (oldest ? -order : order)
    })
    for (const { row } of rows) {
        const key = day(row.at)
        const hour = key === today ? new Date(row.at).getHours() : -1
        const section = key + ":" + hour
        if (group !== section) {
            group = section
            const y = Math.max(...bottoms)
            cells.push({ x: 0, y, width, height: 32, at: row.at, hour })
            bottoms.fill(y + 34)
        }
        const y = Math.min(...bottoms)
        const column = bottoms.indexOf(y)
        const lines = Math.ceil(row.preview.length / Math.max(1, Math.floor((tileWidth - 24) / 7.3)))
        const height = row.masked ? 132 : row.image
            ? Math.round(Math.max(100, Math.min(310, (tileWidth - 16) / row.ratio + 38)))
            : 48 + Math.min(8, Math.max(2, lines)) * 17
        const cell = { x: column * (tileWidth + 10), y, width: tileWidth, height, row, index: tiles.length }
        cells.push(cell)
        tiles.push(cell)
        bottoms[column] += height + 10
    }
    return { cells, tiles, height: Math.max(...bottoms) }
}

// Cell tops are monotonic, even across sections. Only instantiate a viewport
// and a small buffer. A tile is at most 310px tall.
function first(cells, offset) {
    let low = 0, high = cells.length
    while (low < high) {
        const mid = Math.floor((low + high) / 2)
        if (cells[mid].y < offset) low = mid + 1
        else high = mid
    }
    return low
}
