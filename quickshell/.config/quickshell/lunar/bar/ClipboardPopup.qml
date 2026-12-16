pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import Quickshell.Io
import "../components"
import "../services"

BarPopup {
    id: popup
    preferredWidth: 480
    preferredHeight: 450

    property var entries: []
    property string error: ""

    onOpenChanged: {
        entries = []
        error = ""
        search.clear()
        if (open) {
            history.running = true
            search.focusInput()
        }
    }

    Process {
        id: history
        command: ["cliphist", "list"]
        property var rows: []
        stdout: SplitParser {
            onRead: line => {
                const match = /^(\d+)\t(.*)$/.exec(line)
                if (match) history.rows.push({ id: match[1], preview: match[2] })
            }
        }
        stderr: StdioCollector { id: diagnostics }
        onExited: code => {
            if (popup.open) {
                if (code !== 0 && !diagnostics.text.includes("please store something first"))
                    popup.error = "Could not load clipboard history"
                else
                    popup.entries = rows
            }
            rows = []
        }
    }

    function copyEntry(entry) {
        if (!entry || copyProc.running) return
        error = ""
        // Only pass the numeric ID; keep full text and binary data out of QML.
        copyProc.exec(["bash", "-o", "pipefail", "-c", 'cliphist decode "$1" | wl-copy', "clipboard", entry.id])
    }

    Process {
        id: copyProc
        onExited: code => {
            if (code === 0) popup.requestClose()
            else popup.error = "Could not copy entry"
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 10

        Text {
            text: I18n.t("Clipboard history")
            color: Theme.text
            font.family: "monospace"
            font.bold: true
            font.pixelSize: 13
        }

        Field {
            id: search
            Layout.fillWidth: true
            placeholder: I18n.t("Search history…")
            Keys.onEscapePressed: popup.requestClose()
            Keys.onUpPressed: list.decrementCurrentIndex()
            Keys.onDownPressed: list.incrementCurrentIndex()
            onAccepted: popup.copyEntry(list.model[list.currentIndex])
        }

        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 5
            Controls.ScrollBar.vertical: Controls.ScrollBar {}
            model: {
                const query = search.text.toLowerCase()
                return query ? popup.entries.filter(row => row.preview.toLowerCase().includes(query)) : popup.entries
            }
            onModelChanged: currentIndex = count ? 0 : -1

            delegate: ListRow {
                required property var modelData
                width: list.width - 10
                height: 34
                title: modelData.preview
                highlighted: ListView.isCurrentItem
                onClicked: popup.copyEntry(modelData)
            }

            Text {
                anchors.centerIn: parent
                visible: !list.count && !history.running && !popup.error
                text: I18n.t(popup.entries.length ? "No matches" : "Clipboard history is empty")
                color: Theme.muted
                font.family: "monospace"
                font.pixelSize: 11
            }
        }

        Text {
            visible: popup.error !== ""
            text: I18n.t(popup.error)
            color: Theme.error
            font.family: "monospace"
            font.pixelSize: 11
        }
    }
}
