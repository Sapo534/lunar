pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Bluetooth
import Quickshell.Networking
import Quickshell.Services.Pipewire
import "../components"
import "../services"

BarPopup {
    id: cc
    preferredWidth: 620

    property bool hasBacklight: false
    property int brightness: 50
    readonly property bool hasBt: !!Bluetooth.defaultAdapter
    readonly property var netDevices: Array.from(Networking.devices.values)
    readonly property bool hasNet: netDevices.some(d => d.type === DeviceType.Wifi
                                                    || d.type === DeviceType.Wired)
    readonly property bool hasAudio: Pipewire.defaultAudioSink !== null
                                     || Pipewire.defaultAudioSource !== null
    property bool hasVpn: false
    property Item selectedPage: null
    readonly property var tabs: [
        { page: audio, title: "Audio", glyph: "speaker", available: hasAudio },
        { page: network, title: "Network", glyph: "network", available: hasNet },
        { page: bluetooth, title: "Bluetooth", glyph: "bluetooth", available: hasBt },
        { page: vpn, title: "VPN", glyph: "vpn", available: hasVpn },
        { page: settings, title: "Settings", glyph: "settings", available: true },
        { page: power, title: "Power", glyph: "power", available: true }
    ].filter(tab => tab.available)
    readonly property var currentTab: tabs.find(tab => tab.page === selectedPage) ?? tabs[0]

    onOpenChanged: if (open) {
        brightnessProc.running = true
        vpnCheck.running = true
    }

    // brightnessctl only exists for backlights (laptops). Hidden when absent.
    // Filter by class: plain `-m` also matches LEDs on desktops.
    Process {
        id: brightnessProc
        command: ["brightnessctl", "-l", "-c", "backlight", "-m"]
        running: true
        stdout: StdioCollector {
            onStreamFinished: {
                const m = text.trim().match(/(\d+)%/)
                if (!m) return
                cc.hasBacklight = true
                if (!brightnessSlider.pressed)
                    cc.brightness = Number(m[1])
            }
        }
        onExited: function(code) {
            if (code !== 0) cc.hasBacklight = false
        }
    }

    // VPN tab makes no sense without the backend CLI.
    Process {
        id: vpnCheck
        command: ["test", "-x", Quickshell.env("HOME") + "/.local/bin/xray-servers"]
        running: true
        onExited: function(code) { cc.hasVpn = code === 0 }
    }

    Timer {
        interval: 120
        repeat: true
        running: brightnessSlider.pressed
        onTriggered: Quickshell.execDetached(["brightnessctl", "set", Math.round(brightnessSlider.value) + "%"])
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 14

        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            spacing: 8

            Repeater {
                model: cc.tabs
                delegate: IconButton {
                    required property var modelData
                    text: I18n.t(modelData.title)
                    glyph: modelData.glyph
                    active: cc.currentTab.page === modelData.page
                    onClicked: cc.selectedPage = modelData.page
                }
            }
        }

        Rectangle { Layout.preferredWidth: 1; Layout.fillHeight: true; color: Theme.border }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            RowLayout {
                Layout.fillWidth: true

                ColumnLayout {
                    spacing: 3
                    Text {
                        text: I18n.t("CONTROL CENTER")
                        color: Theme.text
                        font.family: "monospace"
                        font.bold: true
                        font.letterSpacing: 1.2
                        font.pixelSize: 13
                    }
                    Text {
                        text: "LUNAR STATION / " + I18n.t(cc.currentTab.title).toUpperCase()
                        color: Theme.muted
                        font.family: "monospace"
                        font.pixelSize: 9
                        font.letterSpacing: 0.8
                    }
                }

                Item { Layout.fillWidth: true }
                IconButton {
                    glyph: "close"
                    text: I18n.t("Close")
                    implicitWidth: 28
                    implicitHeight: 28
                    icon.width: 16
                    icon.height: 16
                    onClicked: cc.requestClose()
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: cc.currentTab.page.StackLayout.index

                AudioPage { id: audio }
                NetworkPage { id: network; active: cc.open && StackLayout.isCurrentItem }
                BluetoothPage { id: bluetooth }
                VpnPage {
                    id: vpn
                    active: cc.open && StackLayout.isCurrentItem
                    onOpenSettings: section => {
                        cc.requestClose()
                        Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/lunar-settings", "vpn", section])
                    }
                }
                SettingsPage {
                    id: settings
                    onOpenSettings: {
                        cc.requestClose()
                        Quickshell.execDetached([Quickshell.env("HOME") + "/.local/bin/lunar-settings"])
                    }
                }
                PowerPage { id: power; active: cc.open && StackLayout.isCurrentItem }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border; visible: cc.hasBacklight }

            ColumnLayout {
                Layout.fillWidth: true
                visible: cc.hasBacklight
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: I18n.t("DISPLAY BRIGHTNESS")
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 11
                    }
                    Item { Layout.fillWidth: true }
                    Text {
                        text: Math.round(brightnessSlider.value) + "%"
                        color: Theme.text
                        font.family: "monospace"
                        font.pixelSize: 12
                    }
                }

                Sld {
                    id: brightnessSlider
                    Layout.fillWidth: true
                    from: 1
                    value: cc.brightness
                    onMoved: cc.brightness = Math.round(value)
                    onPressedChanged: if (!pressed)
                        Quickshell.execDetached(["brightnessctl", "set", Math.round(value) + "%"])
                }
            }
        }
    }
}
