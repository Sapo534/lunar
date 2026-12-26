pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic as Controls
import QtQuick.Controls.impl as Impl
import "../services"

Controls.ComboBox {
    id: control
    property string suffix: ""
    readonly property int windowWidth: Window.width
    readonly property int windowHeight: Window.height
    readonly property bool expanded: popup.visible
    readonly property bool emphasized: expanded || visualFocus || pressed
    hoverEnabled: true
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    Layout.preferredWidth: 180
    implicitHeight: 36
    font.family: "monospace"
    font.pixelSize: 13
    padding: 10
    spacing: 6
    Keys.onShortcutOverride: event => {
        if (expanded && event.key === Qt.Key_Escape) event.accepted = true
    }

    background: Rectangle {
        id: field
        radius: 7
        color: !control.enabled ? Theme.background : control.pressed ? Theme.border
             : control.hovered || control.expanded ? Theme.hover : Theme.control
        border.color: control.emphasized ? Theme.readable(Theme.accent, color, 3) : Theme.border
        border.width: control.visualFocus ? 2 : 1
    }
    indicator: Impl.IconImage {
        x: control.mirrored ? control.padding : control.width - width - control.padding
        y: (control.height - height) / 2
        source: Qt.resolvedUrl("../icons/chevron-down.svg")
        sourceSize: Qt.size(18, 18)
        color: Theme.readable(!control.enabled ? Theme.muted
            : control.emphasized || control.hovered ? Theme.accent : Theme.secondary, field.color, 3)
        rotation: control.expanded ? 180 : 0
        Behavior on rotation { NumberAnimation { duration: 100 } }
    }
    contentItem: Text {
        id: value
        rightPadding: status.width
        text: control.suffix ? control.displayText.slice(0, -control.suffix.length) : control.displayText
        textFormat: Text.PlainText
        font: control.font
        color: Theme.readable(control.enabled ? Theme.text : Theme.muted, field.color, 4.5)
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        Text {
            id: status
            x: Math.min(value.contentWidth, value.width - width)
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, value.width / 2)
            text: control.suffix
            font: control.font
            color: value.color
            elide: Text.ElideRight
        }
    }
    component ValueTip: Controls.ToolTip {
        id: parentTip
        delay: 450
        padding: 8
        width: Math.min(implicitWidth, Math.max(0, control.windowWidth - 16))
        contentItem: Text {
            text: parentTip.text
            textFormat: Text.PlainText
            font: control.font
            wrapMode: Text.Wrap
            color: Theme.readable(Theme.text, Theme.surface, 4.5)
        }
        background: Rectangle { radius: 7; color: Theme.surface; border.color: Theme.border }
    }
    ValueTip {
        text: control.displayText
        visible: (value.truncated || status.truncated) && control.hovered && !control.down
    }

    delegate: Controls.ItemDelegate {
        id: option
        required property int index
        required property var model
        readonly property bool selected: control.currentIndex === index
        width: list.width - (list.contentHeight > list.height ? 6 : 0)
        height: menu.rowHeight
        hoverEnabled: !menu.keyboard
        highlighted: control.highlightedIndex === index
        Accessible.selected: selected
        text: model[control.textRole]
        leftPadding: 8
        rightPadding: 32
        background: Rectangle {
            id: row
            radius: 5
            color: option.highlighted ? Theme.accent : option.selected ? Theme.control : Theme.surface
            border.width: option.highlighted ? 1 : 0
            border.color: Theme.readable(Theme.accent, Theme.surface, 3)
        }
        contentItem: Text {
            id: label
            text: option.text
            textFormat: Text.PlainText
            font: control.font
            color: Theme.readable(option.highlighted ? Theme.accentText : Theme.text, row.color, 4.5)
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        Impl.IconImage {
            visible: option.selected
            source: Qt.resolvedUrl("../icons/check.svg")
            sourceSize: Qt.size(16, 16)
            color: label.color
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
        }
        ValueTip {
            text: option.text
            visible: menu.visible && option.hovered && label.truncated
        }
    }

    // Keep a stationary pointer from changing the highlight during key scrolling.
    Keys.onPressed: event => {
        menu.keyboard = true
        event.accepted = false
    }
    popup: Controls.Popup {
        id: menu
        property bool keyboard: false
        readonly property int rowHeight: 34
        readonly property real above: visible ? control.mapToItem(null, 0, 0).y - margins - 4 : 0
        readonly property real below: control.windowHeight - above - control.height - 2 * (margins + 4)
        readonly property int rows: Math.min(control.count, 8,
            Math.max(1, Math.floor((Math.max(above, below) - 2 * padding) / rowHeight)))
        y: below >= height || below >= above ? control.height + 4 : -height - 4
        width: Math.min(control.width, Math.max(0, control.windowWidth - 2 * margins))
        height: rows * rowHeight + 2 * padding
        margins: 6
        padding: 5
        modal: true
        dim: false
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        onOpened: list.positionViewAtIndex(control.currentIndex, ListView.Contain)
        onClosed: keyboard = false
        background: Rectangle { color: Theme.surface; radius: 9; border.color: Theme.border }
        contentItem: ListView {
            id: list
            clip: true
            model: menu.visible ? control.delegateModel : null
            currentIndex: control.highlightedIndex
            highlightMoveDuration: 0
            boundsBehavior: Flickable.StopAtBounds
            HoverHandler {
                property point lastPosition
                onPointChanged: {
                    if (point.scenePosition !== lastPosition) menu.keyboard = false
                    lastPosition = point.scenePosition
                }
            }
            Controls.ScrollIndicator.vertical: Controls.ScrollIndicator {
                padding: 0
                visible: size < 1
                minimumSize: 0.06
                contentItem: Rectangle { implicitWidth: 3; color: Theme.muted; radius: 2 }
            }
        }
    }
}
