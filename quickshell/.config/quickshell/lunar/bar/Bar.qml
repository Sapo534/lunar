import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Hyprland
import Quickshell.Services.SystemTray
import Quickshell.Services.Pipewire
import Quickshell.Services.Mpris
import Quickshell.Wayland
import "../clock"
import "../components"
import "../controlcenter"
import "../monitor"
import "../player"
import "../services"

PanelWindow {
    id: bar

    enum Popup { Closed, Center, Volume, Monitor, Player, Clock, Clipboard }

    property int popup: Bar.Closed
    property bool hold: false
    required property var svc
    signal toggleRequested(int which)
    signal closeRequested(int which)

    anchors { top: true; left: true; right: true }

    // Без этого попапы бара не получают клавиатурный фокус и поля ввода молчат
    WlrLayershell.keyboardFocus: popup !== Bar.Closed
        ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    implicitHeight: 44
    color: Theme.background

    readonly property var tl: Hyprland.activeToplevel
    readonly property var sinkAudio: Pipewire.defaultAudioSink?.audio ?? null

    readonly property var players: Mpris.players.values
    readonly property var player: players.find(p => p.isPlaying) ?? players[0] ?? null

    onPlayerChanged: if (!player && popup === Bar.Player) closeRequested(Bar.Player)

    SystemClock { id: clock; precision: SystemClock.Seconds }
    PwObjectTracker {
        objects: [Pipewire.defaultAudioSink, Pipewire.defaultAudioSource].filter(node => !!node)
    }

    readonly property var sites: [
        { re: /youtube|youtu\.be|ytimg/, domain: "youtube.com" },
        { re: /spotify|scdn\.co/,        domain: "spotify.com" },
        { re: /soundcloud|sndcdn/,       domain: "soundcloud.com" }
    ]

    function hostOf(u) {
        const m = /^https?:\/\/([^\/:?#]+)/i.exec(u || "")
        return m ? m[1].replace(/^www\./, "") : ""
    }

    function sourceOf(p) {
        if (!p) return { icon: "", url: "", name: "" }
        let host = hostOf((p.metadata ?? {})["xesam:url"])
        if (!host) {
            const art = (p.trackArtUrl ?? "").toLowerCase()
            const s = sites.find(s => s.re.test(art))
            if (s) host = s.domain
        }
        return {
            icon: p.desktopEntry || (p.identity ?? "").toLowerCase(),
            url: host ? "https://www.google.com/s2/favicons?sz=64&domain=" + host : "",
            name: host || p.identity || ""
        }
    }

    readonly property var source: sourceOf(player)

    ControlCenter {
        id: cc
        barWindow: bar
        open: bar.popup === Bar.Center
        onRequestClose: bar.closeRequested(Bar.Center)
    }

    ClipboardPopup {
        barWindow: bar
        centerX: barRow.x + clipboardButton.x + clipboardButton.width / 2
        open: bar.popup === Bar.Clipboard
        onRequestClose: bar.closeRequested(Bar.Clipboard)
    }

    VolumePopup {
        id: volume
        barWindow: bar
        centerX: barRow.x + volButton.x + volButton.width / 2
        open: bar.popup === Bar.Volume
        onRequestClose: bar.closeRequested(Bar.Volume)
    }

    MonitorPopup {
        id: monitor
        barWindow: bar
        centerX: barRow.x + stats.x + stats.width / 2
        open: bar.popup === Bar.Monitor
        onRequestClose: bar.closeRequested(Bar.Monitor)
    }

    PlayerPopup {
        barWindow: bar
        player: bar.player
        open: bar.popup === Bar.Player && bar.player !== null
        onRequestClose: bar.closeRequested(Bar.Player)
        iconName: bar.source.icon
        iconUrl: bar.source.url
        sourceName: bar.source.name
        hold: bar.hold
    }

    ClockPopup {
        barWindow: bar
        svc: bar.svc
        hold: bar.hold
        open: bar.popup === Bar.Clock
        onRequestClose: bar.closeRequested(Bar.Clock)
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.background
        border.width: 1
        border.color: Theme.border

        RowLayout {
            id: barRow
            anchors.fill: parent
            anchors.leftMargin: 18
            anchors.rightMargin: 18
            spacing: 16

            Rectangle {
                Layout.alignment: Qt.AlignVCenter
                implicitWidth: userText.implicitWidth + 18
                implicitHeight: 26
                radius: 4
                color: cc.open ? Theme.accent : (userMouse.containsMouse ? Theme.hover : Theme.control)

                Text {
                    id: userText
                    anchors.centerIn: parent
                    readonly property string username: Quickshell.env("USER") || Quickshell.env("LOGNAME") || "Lunar"
                    text: Array.from(username.toUpperCase()).join(" ")
                    color: cc.open ? Theme.accentText : Theme.text
                    font.family: "monospace"
                    font.bold: true
                    font.pixelSize: 14
                }

                MouseArea {
                    id: userMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: bar.toggleRequested(Bar.Center)
                }
            }

            // Workspaces: Hyprland keeps this model live, no manual refresh needed
            Row {
                spacing: 5
                Layout.alignment: Qt.AlignVCenter

                Repeater {
                    model: Array.from(Hyprland.workspaces.values).sort((a, b) => {
                        const aS = a.name?.startsWith("special:") ?? false
                        const bS = b.name?.startsWith("special:") ?? false
                        if (aS !== bS)
                            return aS ? 1 : -1
                        return a.id - b.id
                    })

                    delegate: Rectangle {
                        required property var modelData
                        readonly property bool isActive: modelData.id === Hyprland.focusedWorkspace?.id

                        width: 28
                        height: 26
                        radius: 4
                        color: isActive ? Theme.accent : Theme.control

                        Text {
                            anchors.centerIn: parent
                            text: modelData.id > 0 ? modelData.id : "S"
                            color: parent.isActive ? Theme.accentText : Theme.muted
                            font.family: "monospace"
                            font.pixelSize: 12
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: modelData.activate()
                        }
                    }
                }
            }

            Rectangle {
                Layout.preferredWidth: 1
                Layout.preferredHeight: 20
                Layout.alignment: Qt.AlignVCenter
                color: Theme.border
            }

            // Keep the tray in place while the centered player limits the title.
            Item {
                id: windowSlot
                Layout.fillWidth: true
                Layout.fillHeight: true

                RowLayout {
                    anchors.verticalCenter: parent.verticalCenter
                    width: playerButton.visible
                        ? Math.max(0, Math.min(windowSlot.width, playerButton.x - barRow.x - windowSlot.x - barRow.spacing))
                        : windowSlot.width
                    spacing: 8
                    clip: true

                    Text {
                        text: bar.tl?.wayland?.appId || bar.tl?.lastIpcObject?.class || I18n.t("DESKTOP")
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        Layout.maximumWidth: 130
                        Layout.alignment: Qt.AlignVCenter
                    }

                    Text {
                        text: bar.tl?.title || I18n.t("No active window")
                        textFormat: Text.PlainText
                        maximumLineCount: 1
                        color: Theme.muted
                        font.family: "monospace"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                    }
                }
            }

            // Tray
            Row {
                spacing: 10
                Layout.alignment: Qt.AlignVCenter

                Repeater {
                    model: SystemTray.items

                    delegate: Item {
                        id: trayEntry
                        required property var modelData
                        width: 20
                        height: 24

                        Image {
                            anchors.centerIn: parent
                            width: 18
                            height: 18
                            source: trayEntry.modelData.icon
                            sourceSize.width: 36
                            sourceSize.height: 36
                            fillMode: Image.PreserveAspectFit
                            smooth: true
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton

                            function openItemMenu() {
                                const item = trayEntry.modelData
                                if (!item.hasMenu)
                                    return
                                // null = scene coordinates (bar is a window, not an Item)
                                const pos = trayEntry.mapToItem(null, 0, trayEntry.height)
                                item.display(bar, pos.x, pos.y)
                            }

                            onClicked: mouse => {
                                const item = trayEntry.modelData
                                if (mouse.button === Qt.LeftButton) {
                                    if (item.onlyMenu) openItemMenu()
                                    else item.activate()
                                } else if (mouse.button === Qt.MiddleButton) {
                                    item.secondaryActivate()
                                } else {
                                    openItemMenu()
                                }
                            }

                            onWheel: wheel => trayEntry.modelData.scroll(wheel.angleDelta.y, false)
                        }
                    }
                }
            }
            BarStats {
                id: stats
                Layout.alignment: Qt.AlignVCenter
                open: monitor.open
                onClicked: bar.toggleRequested(Bar.Monitor)
            }
            IconButton {
                id: clipboardButton
                Layout.alignment: Qt.AlignVCenter
                implicitWidth: 32
                implicitHeight: 26
                glyph: "clipboard"
                icon.width: 17
                icon.height: 17
                text: I18n.t("Clipboard history") + " (Super+Shift+V)"
                active: bar.popup === Bar.Clipboard
                onClicked: bar.toggleRequested(Bar.Clipboard)
            }
            // Click = mixer, wheel = output volume, middle = mute output.
            Rectangle {
                id: volButton
                Layout.alignment: Qt.AlignVCenter
                implicitWidth: volText.implicitWidth + 18
                implicitHeight: 26
                radius: 4
                color: volume.open ? Theme.accent : (volMouse.containsMouse ? Theme.hover : Theme.control)

                Text {
                    id: volText
                    anchors.centerIn: parent
                    text: !bar.sinkAudio ? I18n.t("VOL") + " —"
                        : bar.sinkAudio.muted ? I18n.t("VOL MUTE")
                        : I18n.t("VOL") + " " + Math.round(bar.sinkAudio.volume * 100) + "%"
                    color: volume.open ? Theme.accentText : Theme.secondary
                    font.family: "monospace"
                    font.pixelSize: 11
                }

                MouseArea {
                    id: volMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton

                    onClicked: mouse => {
                        if (mouse.button === Qt.MiddleButton) {
                            if (bar.sinkAudio) bar.sinkAudio.muted = !bar.sinkAudio.muted
                        } else {
                            bar.toggleRequested(Bar.Volume)
                        }
                    }

                    onWheel: wheel => {
                        if (!bar.sinkAudio) return
                        const v = bar.sinkAudio.volume + (wheel.angleDelta.y > 0 ? 0.03 : -0.03)
                        bar.sinkAudio.volume = Math.max(0, Math.min(1, v))
                    }
                }
            }

            // Дата + время одной кнопкой: клик = меню (календарь / часы)
            ClockButton {
                Layout.alignment: Qt.AlignVCenter
                svc: bar.svc
                now: clock.date
                open: bar.popup === Bar.Clock
                onClicked: {
                    if (bar.svc.ringing) { bar.svc.dismiss(); return }
                    bar.toggleRequested(Bar.Clock)
                }
            }
        }
        PlayerButton {
            id: playerButton
            iconName: bar.source.icon
            iconUrl: bar.source.url
            anchors.centerIn: parent
            player: bar.player
            open: bar.popup === Bar.Player
            onClicked: bar.toggleRequested(Bar.Player)
        }
    }
}
