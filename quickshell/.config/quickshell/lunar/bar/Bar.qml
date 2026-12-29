import QtQuick
import QtQuick.Controls.Basic as Controls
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
    property bool blockPopups: false
    required property var svc
    signal toggleRequested(int which)
    signal closeRequested(int which)

    anchors { top: !barRow.atBottom; bottom: barRow.atBottom; left: true; right: true }

    function popupX(center: real, popupWidth: real): int {
        return Math.round(Math.max(12, Math.min(center - popupWidth / 2, width - popupWidth - 12)))
    }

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

    // Keep the protected layers menu-sized. Only the area outside the
    // current menu needs to catch presses when there is no keyboard grab.
    PanelWindow {
        id: outside
        readonly property list<BarPopup> menus: [cc, clipboard, volume, monitor, playerMenu, clockMenu]
        readonly property BarPopup current: menus.find(menu => menu.open) ?? null
        screen: bar.screen
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        margins.top: bar.anchors.top ? bar.height : 0
        margins.bottom: bar.anchors.bottom ? bar.height : 0
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        color: "transparent"
        visible: current !== null && !current.keyboardActive && !bar.hold && !bar.blockPopups
        mask: Region {
            width: outside.width
            height: outside.height
            Region {
                intersection: Intersection.Subtract
                x: outside.current?.margins.left ?? 0
                y: bar.anchors.top ? 8 : outside.height - height - 8
                width: outside.current?.implicitWidth ?? 0
                height: outside.current?.implicitHeight ?? 0
            }
        }
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onPressed: outside.current?.requestClose()
        }
    }

    ControlCenter {
        id: cc
        barWindow: bar
        centerX: barRow.centerOf(centerButton)
        open: bar.popup === Bar.Center
        onRequestClose: bar.closeRequested(Bar.Center)
    }

    ClipboardPopup {
        id: clipboard
        barWindow: bar
        centerX: barRow.centerOf(clipboardButton)
        open: bar.popup === Bar.Clipboard
        onRequestClose: bar.closeRequested(Bar.Clipboard)
    }

    VolumePopup {
        id: volume
        barWindow: bar
        centerX: barRow.centerOf(volButton)
        open: bar.popup === Bar.Volume
        onRequestClose: bar.closeRequested(Bar.Volume)
    }

    MonitorPopup {
        id: monitor
        barWindow: bar
        centerX: barRow.centerOf(stats)
        open: bar.popup === Bar.Monitor
        onRequestClose: bar.closeRequested(Bar.Monitor)
    }

    PlayerPopup {
        id: playerMenu
        barWindow: bar
        centerX: barRow.centerOf(playerButton)
        player: bar.player
        open: bar.popup === Bar.Player && bar.player !== null
        onRequestClose: bar.closeRequested(Bar.Player)
        iconName: bar.source.icon
        iconUrl: bar.source.url
        sourceName: bar.source.name
    }

    ClockPopup {
        id: clockMenu
        barWindow: bar
        centerX: barRow.centerOf(clockButton)
        svc: bar.svc
        open: bar.popup === Bar.Clock
        onRequestClose: bar.closeRequested(Bar.Clock)
    }

    // Native tray menus inherit capture policy from their parent layer.
    PanelWindow {
        id: trayHost
        screen: bar.screen
        WlrLayershell.namespace: "lunar-popup"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand
        exclusionMode: ExclusionMode.Ignore
        color: "transparent"
        visible: !!trayMenu.menu
        implicitWidth: 1
        implicitHeight: 1
        anchors { left: true; top: !barRow.atBottom; bottom: barRow.atBottom }
        margins.top: bar.height
        margins.bottom: bar.height

        QsMenuAnchor {
            id: trayMenu
            anchor.window: trayHost
            onClosed: menu = null
        }

        function present(item, x) {
            margins.left = Math.round(x)
            trayMenu.menu = item.menu
            trayMenu.open()
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.background
        border.width: 1
        border.color: Theme.border

        PanelRow {
            id: barRow
            anchors.fill: parent
            anchors.leftMargin: 18
            anchors.rightMargin: 18
            widgets: ({
                center: centerButton, workspaces: workspaceRow, window: windowSlot,
                player: playerButton, tray: tray, stats: stats, clipboard: clipboardButton,
                volume: volButton, clock: clockButton
            })

            Rectangle {
                id: centerButton
                x: barRow.positions.center ?? 0
                anchors.verticalCenter: parent.verticalCenter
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
                id: workspaceRow
                x: barRow.positions.workspaces ?? 0
                spacing: 5
                anchors.verticalCenter: parent.verticalCenter

                Repeater {
                    model: Array.from(Hyprland.workspaces.values).sort((a, b) => {
                        const aS = a.name?.startsWith("special:") ?? false
                        const bS = b.name?.startsWith("special:") ?? false
                        if (aS !== bS)
                            return aS ? 1 : -1
                        return a.id - b.id
                    })

                    delegate: Rectangle {
                        id: workspace
                        required property var modelData
                        readonly property bool isActive: modelData.id === Hyprland.focusedWorkspace?.id
                        readonly property bool dots: Preferences.panel.indicator === "dots"

                        width: dots ? 20 : Math.max(28, Math.min(112, label.implicitWidth + 12))
                        height: 26
                        radius: dots ? 10 : 4
                        color: isActive ? Theme.accent : Theme.control

                        Text {
                            id: label
                            anchors.centerIn: parent
                            width: parent.width - 8
                            horizontalAlignment: Text.AlignHCenter
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            text: workspace.dots ? "●" : Preferences.panel.indicator === "names"
                                ? workspace.modelData.name : workspace.modelData.id > 0 ? workspace.modelData.id : "S"
                            color: parent.isActive ? Theme.accentText : Theme.muted
                            font.family: "monospace"
                            font.pixelSize: 12
                        }

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: workspace.modelData.activate()
                        }
                    }
                }
            }

            Item {
                id: windowSlot
                x: barRow.positions.window ?? 0
                width: barRow.positions.titleWidth
                height: parent.height
                clip: true

                RowLayout {
                    id: caption
                    anchors.fill: parent
                    spacing: 8
                    readonly property real available: Math.max(0, width - spacing - 1)
                    visible: available >= 16

                    Rectangle {
                        implicitWidth: 1
                        implicitHeight: 20
                        color: Theme.border
                    }

                    Text {
                        id: application
                        visible: Preferences.panel.title !== "title"
                        text: bar.tl?.wayland?.appId || bar.tl?.lastIpcObject?.class || I18n.t("DESKTOP")
                        textFormat: Text.PlainText
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        Layout.minimumWidth: 0
                        Layout.maximumWidth: Preferences.panel.title === "app"
                            ? caption.available : Math.min(caption.available, 130)
                        Layout.alignment: Qt.AlignVCenter
                    }

                    Text {
                        visible: Preferences.panel.title === "title" || (Preferences.panel.title !== "app"
                            && caption.available >= Math.min(application.implicitWidth, 130) + caption.spacing + 24)
                        text: bar.tl?.title || I18n.t("No active window")
                        textFormat: Text.PlainText
                        maximumLineCount: 1
                        color: Theme.muted
                        font.family: "monospace"
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        Layout.minimumWidth: 0
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                    }
                }
            }

            // Tray
            Row {
                id: tray
                x: barRow.positions.tray ?? 0
                spacing: 10
                anchors.verticalCenter: parent.verticalCenter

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
                                trayHost.present(item, trayEntry.mapToItem(null, 0, 0).x)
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
                x: barRow.positions.stats ?? 0
                anchors.verticalCenter: parent.verticalCenter
                open: monitor.open
                onClicked: bar.toggleRequested(Bar.Monitor)
            }
            IconButton {
                id: clipboardButton
                x: barRow.positions.clipboard ?? 0
                anchors.verticalCenter: parent.verticalCenter
                implicitWidth: 32
                implicitHeight: 26
                glyph: "clipboard"
                icon.width: 17
                icon.height: 17
                text: I18n.t("Clipboard history") + " (Super+Shift+V)"
                Controls.ToolTip.visible: false
                active: bar.popup === Bar.Clipboard
                onClicked: bar.toggleRequested(Bar.Clipboard)
            }
            // Click = mixer, wheel = output volume, middle = mute output.
            Rectangle {
                id: volButton
                x: barRow.positions.volume ?? 0
                anchors.verticalCenter: parent.verticalCenter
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
                id: clockButton
                x: barRow.positions.clock ?? 0
                anchors.verticalCenter: parent.verticalCenter
                svc: bar.svc
                now: clock.date
                open: bar.popup === Bar.Clock
                onClicked: {
                    if (bar.svc.ringing) { bar.svc.dismiss(); return }
                    bar.toggleRequested(Bar.Clock)
                }
            }
            PlayerButton {
                id: playerButton
                x: barRow.positions.player ?? 0
                anchors.verticalCenter: parent.verticalCenter
                iconName: bar.source.icon
                iconUrl: bar.source.url
                player: bar.player
                open: bar.popup === Bar.Player
                onClicked: bar.toggleRequested(Bar.Player)
            }
        }
    }
}
