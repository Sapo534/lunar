pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.impl as Impl
import QtQuick.Layouts
import "../components"
import "../services"

Item {
    id: list
    required property var order
    readonly property var labels: ({
        center: "Control Center", workspaces: "Workspaces", window: "Active window",
        player: "Media player", tray: "System tray", stats: "System monitor",
        clipboard: "Clipboard history", volume: "Volume", clock: "Clock"
    })
    readonly property int step: 42
    property int sourceIndex: -1
    property int destination: -1
    signal reordered(var next)
    implicitHeight: step * order.length

    function move(from: int, to: int) {
        if (from === to || to < 0 || to >= order.length) return
        const next = order.slice()
        next.splice(to, 0, next.splice(from, 1)[0])
        reordered(next)
    }

    Repeater {
        model: list.order.length
        delegate: Rectangle {
            id: row
            required property int index
            readonly property string label: I18n.t(list.labels[list.order[index]])
            readonly property bool moving: list.sourceIndex === index
            readonly property int slotIndex: {
                if (list.sourceIndex < 0) return index
                if (index > list.sourceIndex && index <= list.destination) return index - 1
                if (index < list.sourceIndex && index >= list.destination) return index + 1
                return index
            }
            y: moving ? Math.max(0, Math.min(list.height - list.step,
                index * list.step + drag.persistentTranslation.y)) : slotIndex * list.step
            z: moving ? 1 : 0
            width: list.width
            height: list.step - 4
            radius: 6
            color: moving ? Theme.hover : Theme.control
            border.color: moving ? Theme.accent : "transparent"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10
                spacing: 4
                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Impl.IconImage {
                        id: grip
                        anchors.verticalCenter: parent.verticalCenter
                        source: Qt.resolvedUrl("../icons/grip.svg")
                        sourceSize: Qt.size(18, 18)
                        color: row.moving ? Theme.accent : Theme.muted
                    }
                    Text {
                        anchors.fill: parent
                        leftPadding: grip.width + 10
                        verticalAlignment: Text.AlignVCenter
                        text: row.label
                        elide: Text.ElideRight
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 13
                    }
                    HoverHandler { cursorShape: Qt.OpenHandCursor }
                    DragHandler {
                        id: drag
                        target: null
                        xAxis.enabled: false
                        cursorShape: Qt.ClosedHandCursor
                        onActiveChanged: {
                            if (active) {
                                list.destination = row.index
                                list.sourceIndex = row.index
                            } else if (row.moving) {
                                list.sourceIndex = -1
                                persistentTranslation = Qt.vector2d(0, 0)
                                list.move(row.index, list.destination)
                            }
                        }
                        onPersistentTranslationChanged: if (active) {
                            list.destination = Math.max(0, Math.min(list.order.length - 1,
                                row.index + Math.round(persistentTranslation.y / list.step)))
                        }
                    }
                }
                IconButton {
                    Layout.preferredWidth: 38
                    glyph: "chevron-up"
                    icon.width: 18
                    icon.height: 18
                    text: I18n.t("Move %1 up").arg(row.label)
                    enabled: row.index > 0
                    onClicked: list.move(row.index, row.index - 1)
                }
                IconButton {
                    Layout.preferredWidth: 38
                    glyph: "chevron-down"
                    icon.width: 18
                    icon.height: 18
                    text: I18n.t("Move %1 down").arg(row.label)
                    enabled: row.index < list.order.length - 1
                    onClicked: list.move(row.index, row.index + 1)
                }
            }
        }
    }
}
