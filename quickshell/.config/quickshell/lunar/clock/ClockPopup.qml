pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import "../components"
import "../services"

PopupWindow {
    id: cp

    required property var barWindow
    required property real centerX
    required property var svc
    property bool open: false
    property bool hold: false      // true на время скриншота: отпускаем grab, чтобы не закрыться
    property int tab: 0
    onTabChanged: calendar.contentY = 0
    signal requestClose()

    // ── календарь ──
    function fmtDate(d) { return Qt.formatDate(d, "yyyy-MM-dd") }
    function firstOfMonth(d) { return new Date(d.getFullYear(), d.getMonth(), 1) }
    // Keep storage keys ISO, but align the grid to the selected locale.
    readonly property int firstDay: I18n.locale.firstDayOfWeek
    function cellDate(i) {
        const f = viewMonth
        const off = (f.getDay() - firstDay + 7) % 7
        return new Date(f.getFullYear(), f.getMonth(), 1 - off + i)
    }

    property date selection: new Date()
    readonly property date viewMonth: firstOfMonth(selection)
    readonly property string selected: fmtDate(selection)
    readonly property string today: fmtDate(new Date(svc.nowMs))

    function moveMonth(delta: int) {
        const year = selection.getFullYear()
        const month = selection.getMonth() + delta
        const last = new Date(year, month + 1, 0).getDate()
        selection = new Date(year, month, Math.min(selection.getDate(), last), 12)
    }

    onOpenChanged: if (open) {
        selection = new Date()
        calendar.contentY = 0
        clockPage.contentY = 0
    }

    anchor.window: barWindow
    anchor.rect.x: barWindow.popupX(centerX, width)
    anchor.rect.y: barWindow.popupY(height)

    implicitWidth: barWindow.screen ? Math.min(400, barWindow.screen.width - 24) : 400
    implicitHeight: barWindow.screen ? Math.min(580, barWindow.screen.height - barWindow.height - 24) : 580
    visible: open || card.opacity > 0.01
    color: "transparent"

    HyprlandFocusGrab {
        windows: [cp, cp.barWindow]
        active: cp.open && !cp.hold
        onCleared: cp.requestClose()
    }

    Rectangle {
        id: card
        anchors.fill: parent
        anchors.margins: 1
        radius: 11
        color: Theme.background
        border.width: 1
        border.color: Theme.border

        opacity: cp.open ? 1 : 0
        scale: cp.open ? 1 : 0.97
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 17
            spacing: 10

            // ── шапка ──
            RowLayout {
                Layout.fillWidth: true

                ColumnLayout {
                    spacing: 3
                    Text {
                        text: I18n.t("TIME & PLANNER")
                        color: Theme.text
                        font.family: "monospace"
                        font.bold: true
                        font.letterSpacing: 1.2
                        font.pixelSize: 13
                    }
                    Text {
                        text: new Date(cp.svc.nowMs).toLocaleDateString(I18n.locale,
                            I18n.russian ? "dddd, d MMMM yyyy" : "dddd, MMMM d, yyyy").toUpperCase()
                        color: Theme.muted
                        font.family: "monospace"
                        font.pixelSize: 9
                        font.letterSpacing: 0.8
                    }
                }

                Item { Layout.fillWidth: true }
                Btn { label: "×"; implicitWidth: 28; onClicked: cp.requestClose() }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Btn { label: I18n.t("CALENDAR"); active: cp.tab === 0; onClicked: cp.tab = 0 }
                Btn { label: I18n.t("CLOCK"); active: cp.tab === 1; onClicked: cp.tab = 1 }
                Item { Layout.fillWidth: true }
            }

            // Звонит — заглушить (виден на обеих вкладках)
            Btn {
                Layout.fillWidth: true
                visible: cp.svc.ringing
                active: true
                label: "■ " + I18n.t("STOP") + " — " + cp.svc.ringText
                onClicked: cp.svc.dismiss()
            }

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }

            Flickable {
                id: calendar
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: cp.tab === 0 ? Math.max(height, planner.implicitHeight) : height
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar {}

                // ════════ CALENDAR + PLANNER ════════
                ColumnLayout {
                    id: planner
                    visible: cp.tab === 0
                    anchors.fill: parent
                    anchors.rightMargin: calendar.contentHeight > calendar.height ? 10 : 0
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Btn {
                            label: "‹"
                            implicitWidth: 28
                            onClicked: cp.moveMonth(-1)
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: I18n.locale.standaloneMonthName(cp.viewMonth.getMonth()).toUpperCase()
                                + " " + cp.viewMonth.getFullYear()
                            color: Theme.text
                            font.family: "monospace"
                            font.letterSpacing: 1.2
                            font.pixelSize: 12
                        }
                        Item { Layout.fillWidth: true }
                        Btn {
                            label: I18n.t("TODAY")
                            onClicked: cp.selection = new Date()
                        }
                        Btn {
                            label: "›"
                            implicitWidth: 28
                            onClicked: cp.moveMonth(1)
                        }
                    }

                    GridLayout {
                        Layout.fillWidth: true
                        columns: 7
                        columnSpacing: 2
                        rowSpacing: 2

                        Repeater {
                            model: 7
                            delegate: Text {
                                required property int index
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                text: I18n.locale.dayName((cp.firstDay + index) % 7, Locale.ShortFormat).toUpperCase()
                                color: Theme.muted
                                font.family: "monospace"
                                font.pixelSize: 9
                                font.letterSpacing: 1
                            }
                        }

                        Repeater {
                            model: 42
                            delegate: Rectangle {
                                id: cell
                                required property int index
                                readonly property var d: cp.cellDate(index)
                                readonly property string key: cp.fmtDate(d)
                                readonly property bool sel: key === cp.selected
                                readonly property bool inMonth: d.getMonth() === cp.viewMonth.getMonth()

                                Layout.fillWidth: true
                                Layout.preferredHeight: 30
                                radius: 5
                                color: sel ? Theme.accent : (cm.containsMouse ? Theme.hover : "transparent")
                                border.width: (key === cp.today && !sel) ? 1 : 0
                                border.color: Theme.muted

                                Text {
                                    anchors.centerIn: parent
                                    text: cell.d.getDate()
                                    color: cell.sel ? Theme.accentText : (cell.inMonth ? Theme.text : Theme.muted)
                                    font.family: "monospace"
                                    font.pixelSize: 11
                                }

                                // точка: в этот день есть невыполненные дела
                                Rectangle {
                                    visible: cp.svc.hasEvents(cell.key)
                                    width: 4
                                    height: 4
                                    radius: 2
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: 3
                                    color: cell.sel ? Theme.accentText : Theme.accent
                                }

                                MouseArea {
                                    id: cm
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: cp.selection = cell.d
                                }
                            }
                        }
                    }

                    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }

                    Text {
                        text: I18n.t("PLANNER") + " · " + I18n.shortDate(cp.selection)
                        color: Theme.muted
                        font.family: "monospace"
                        font.letterSpacing: 1.4
                        font.pixelSize: 9
                    }

                    Flickable {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredHeight: 64
                        Layout.minimumHeight: 64
                        clip: true
                        contentWidth: width
                        contentHeight: evCol.implicitHeight
                        boundsBehavior: Flickable.StopAtBounds

                        ColumnLayout {
                            id: evCol
                            width: parent.width
                            spacing: 6

                            Repeater {
                                model: cp.svc.eventsOn(cp.selected)

                                delegate: ListRow {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    implicitHeight: 34
                                    title: (modelData.time ? modelData.time + "  " : "") + modelData.text
                                    trailing: modelData.done ? "✓" : ""
                                    opacity: modelData.done ? 0.5 : 1
                                    onClicked: cp.svc.toggleEvent(modelData.id)
                                    onSecondaryClicked: cp.svc.removeEvent(modelData.id)
                                }
                            }

                            Text {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: cp.svc.eventsOn(cp.selected).length === 0
                                    ? I18n.t("No events for this day.")
                                    : I18n.t("Click to mark as done, right-click to delete.")
                                color: Theme.muted
                                font.family: "monospace"
                                font.pixelSize: 9
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Field {
                            id: evTime
                            Layout.preferredWidth: 62
                            placeholder: I18n.t("HH:MM")
                            maxLength: 5
                            onAccepted: evText.focusInput()
                        }
                        Field {
                            id: evText
                            Layout.fillWidth: true
                            placeholder: I18n.t("New task…")
                            onAccepted: addEv.clicked()
                        }
                        Btn {
                            id: addEv
                            label: I18n.t("ADD")
                            onClicked: {
                                // пустое время = дело на весь день; кривое — не добавляем
                                const raw = evTime.text.trim()
                                const t = raw === "" ? "" : cp.svc.normTime(raw)
                                if (raw !== "" && t === "") return
                                if (cp.svc.addEvent(cp.selected, t, evText.text)) {
                                    evText.clear()
                                    evTime.clear()
                                }
                            }
                        }
                    }
                }

                // ════════ CLOCK + TIMER + ALARMS ════════
                Flickable {
                    id: clockPage
                    visible: cp.tab === 1
                    anchors.fill: parent
                    clip: true
                    contentWidth: width
                    contentHeight: clockCol.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    Controls.ScrollBar.vertical: Controls.ScrollBar {}

                    ColumnLayout {
                        id: clockCol
                        width: clockPage.width
                        spacing: 8

                        Text {
                            Layout.alignment: Qt.AlignHCenter
                            text: Qt.formatTime(new Date(cp.svc.nowMs), "HH:mm:ss")
                            color: Theme.text
                            font.family: "monospace"
                            font.pixelSize: 38
                            font.bold: true
                        }

                        Rectangle { Layout.fillWidth: true; Layout.topMargin: 4; implicitHeight: 1; color: Theme.border }

                        // ── таймер ──
                        Text {
                            text: I18n.t("TIMER")
                            color: Theme.muted
                            font.family: "monospace"
                            font.letterSpacing: 1.4
                            font.pixelSize: 9
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: cp.svc.timerActive
                            spacing: 8

                            Text {
                                text: cp.svc.dur(cp.svc.timerLeft)
                                color: Theme.text
                                opacity: cp.svc.timerRunning ? 1 : 0.5
                                font.family: "monospace"
                                font.pixelSize: 24
                            }

                            Item { Layout.fillWidth: true }

                            Btn {
                                label: I18n.t(cp.svc.timerRunning ? "PAUSE" : "RESUME")
                                onClicked: cp.svc.timerRunning ? cp.svc.pauseTimer() : cp.svc.resumeTimer()
                            }
                            Btn { label: I18n.t("RESET"); onClicked: cp.svc.resetTimer() }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            visible: cp.svc.timerActive
                            implicitHeight: 4
                            radius: 2
                            color: Theme.track

                            Rectangle {
                                height: parent.height
                                radius: 2
                                color: Theme.accent
                                width: cp.svc.timerTotal > 0
                                    ? Math.min(1, cp.svc.timerLeft / cp.svc.timerTotal) * parent.width : 0
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Repeater {
                                model: [1, 5, 10, 25]
                                delegate: Btn {
                                    required property int modelData
                                    label: modelData + " " + I18n.t("MIN")
                                    onClicked: cp.svc.startTimer(modelData * 60)
                                }
                            }

                            Item { Layout.fillWidth: true }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Field {
                                id: tmMin
                                Layout.preferredWidth: 90
                                placeholder: I18n.t("minutes")
                                maxLength: 5
                                onAccepted: tmGo.clicked()
                            }
                            Btn {
                                id: tmGo
                                label: I18n.t("START")
                                onClicked: {
                                    const m = parseFloat(tmMin.text.replace(",", "."))
                                    if (m > 0) {
                                        cp.svc.startTimer(m * 60)
                                        tmMin.clear()
                                    }
                                }
                            }
                            Item { Layout.fillWidth: true }
                        }

                        Rectangle { Layout.fillWidth: true; Layout.topMargin: 4; implicitHeight: 1; color: Theme.border }

                        // ── будильники ──
                        Text {
                            text: I18n.t("ALARMS")
                            color: Theme.muted
                            font.family: "monospace"
                            font.letterSpacing: 1.4
                            font.pixelSize: 9
                        }

                        Repeater {
                            model: cp.svc.alarms

                            delegate: ListRow {
                                required property var modelData
                                Layout.fillWidth: true
                                title: modelData.time
                                subtitle: I18n.t(modelData.daily ? "Every day" : "Once")
                                trailing: I18n.t(modelData.enabled ? "ON" : "OFF")
                                highlighted: modelData.enabled
                                onClicked: cp.svc.toggleAlarm(modelData.id)
                                onSecondaryClicked: cp.svc.removeAlarm(modelData.id)
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: cp.svc.alarms.length === 0
                                ? I18n.t("No alarms.")
                                : I18n.t("Click to toggle, right-click to delete.")
                            color: Theme.muted
                            font.family: "monospace"
                            font.pixelSize: 9
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6

                            Field {
                                id: alTime
                                Layout.preferredWidth: 70
                                placeholder: I18n.t("HH:MM")
                                maxLength: 5
                                onAccepted: alGo.clicked()
                            }
                            Btn {
                                id: alDaily
                                property bool daily: true
                                label: I18n.t(daily ? "DAILY" : "ONCE")
                                active: daily
                                onClicked: daily = !daily
                            }
                            Btn {
                                id: alGo
                                label: I18n.t("ADD")
                                onClicked: {
                                    if (cp.svc.addAlarm(cp.svc.normTime(alTime.text), alDaily.daily))
                                        alTime.clear()
                                }
                            }
                            Item { Layout.fillWidth: true }
                        }
                    }
                }
            }
        }
    }
}
