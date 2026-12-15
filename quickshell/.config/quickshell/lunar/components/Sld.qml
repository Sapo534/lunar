import QtQuick
import QtQuick.Controls
import "../services"

Slider {
    id: s
    from: 0
    to: 100
    implicitHeight: 24

    background: Rectangle {
        x: s.leftPadding
        y: s.topPadding + s.availableHeight / 2 - height / 2
        width: s.availableWidth
        height: 4
        radius: 2
        color: Theme.track

        Rectangle {
            width: s.visualPosition * parent.width
            height: parent.height
            radius: 2
            color: Theme.accent
        }
    }

    handle: Rectangle {
        x: s.leftPadding + s.visualPosition * (s.availableWidth - width)
        y: s.topPadding + s.availableHeight / 2 - height / 2
        width: 12
        height: 12
        radius: 6
        color: s.pressed ? Theme.text : Theme.secondary
        border.width: 2
        border.color: Theme.background
    }
}
