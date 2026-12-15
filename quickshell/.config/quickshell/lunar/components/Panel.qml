import QtQuick
import QtQuick.Layouts
import "../services"

// Карточка-секция: дети попадают во внутренний ColumnLayout
Rectangle {
    id: p

    default property alias content: inner.data
    property int pad: 12

    implicitHeight: inner.implicitHeight + pad * 2
    radius: 6
    color: Theme.surface
    border.width: 1
    border.color: Theme.border

    ColumnLayout {
        id: inner
        anchors.fill: parent
        anchors.margins: p.pad
        spacing: 8
    }
}
