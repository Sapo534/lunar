pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.impl as Impl
import Quickshell.Io
import "../components"
import "../services"
import "../settings"

ColumnLayout {
    id: traffic
    property bool active: false
    property bool detailed: false
    property string download: ""
    property string upload: ""
    property var sample: null
    readonly property bool live: active && !!sample
    readonly property var history: sample?.down ?? []
    readonly property var uploads: sample?.up ?? []
    readonly property string liveDownload: history.length > 1 ? formatRate(history[history.length - 1]) : ""
    readonly property string liveUpload: uploads.length > 1 ? formatRate(uploads[uploads.length - 1]) : ""
    readonly property real downTotal: sample?.rx ?? 0
    readonly property real upTotal: sample?.tx ?? 0
    readonly property string durationText: formatDuration(sample?.ms ?? 0)
    readonly property string downTotalText: formatBytes(downTotal)
    readonly property string upTotalText: formatBytes(upTotal)
    visible: live || (!!download && !!upload)
    Layout.fillWidth: live
    spacing: 5

    FileView {
        id: snapshot
        path: traffic.active && Preferences.runtime ? Preferences.runtime + "/lunar-vpn-traffic.json" : ""
        printErrors: false
        watchChanges: true
        onFileChanged: reload()
        onLoadFailed: traffic.sample = null
        onLoaded: {
            try {
                const data = JSON.parse(text())
                if (data.time === traffic.sample?.time) return
                traffic.sample = Math.abs(Date.now() - data.time) < 4000 && Array.isArray(data.down)
                    && Array.isArray(data.up) ? data : null
            } catch (error) {
                traffic.sample = null
            }
        }
    }
    Timer {
        running: traffic.active
        interval: 2000
        repeat: true
        onTriggered: {
            if (traffic.sample && Math.abs(Date.now() - traffic.sample.time) >= 4000) traffic.sample = null
            if (!traffic.sample) snapshot.reload()
        }
    }
    onActiveChanged: if (!active) sample = null

    function formatRate(bytes) {
        if (!Number.isFinite(bytes)) return "—"
        const mib = bytes >= 1048576
        return I18n.decimal(bytes / (mib ? 1048576 : 1024)) + " " + I18n.t(mib ? "MiB/s" : "KiB/s")
    }
    function formatBytes(bytes) {
        if (!Number.isFinite(bytes) || bytes <= 0) return "0 " + I18n.t("B")
        if (bytes >= 1073741824) return I18n.decimal(bytes / 1073741824) + " " + I18n.t("GiB")
        if (bytes >= 1048576) return I18n.decimal(bytes / 1048576) + " " + I18n.t("MiB")
        if (bytes >= 1024) return I18n.decimal(bytes / 1024) + " " + I18n.t("KiB")
        return Math.round(bytes) + " " + I18n.t("B")
    }
    function formatDuration(ms) {
        const total = Math.max(0, Math.floor(ms / 1000))
        const pad = value => value < 10 ? "0" + value : "" + value
        return pad(Math.floor(total / 3600)) + ":" + pad(Math.floor((total % 3600) / 60))
            + ":" + pad(total % 60)
    }

    ColumnLayout {
        visible: traffic.live
        Layout.fillWidth: true
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            Hint {
                Layout.fillWidth: true
                text: I18n.t(traffic.detailed ? "Last 60 seconds" : "Traffic")
                color: Theme.muted
                font.pixelSize: 9
                font.letterSpacing: 1.1
            }
            Hint {
                Layout.fillWidth: false
                text: traffic.durationText
                color: Theme.muted
                font.pixelSize: 10
            }
        }
        Spark {
            Layout.fillWidth: true
            Layout.preferredHeight: traffic.detailed ? 100 : 44
            live: traffic.live
            values: traffic.history
            values2: traffic.uploads
            maxValue: 1.08 * Math.max(1, ...values, ...values2)
            dashed: false
            line2Color: Theme.success
            Accessible.name: I18n.t("Traffic over the last 60 seconds")
        }
        RowLayout {
            visible: !traffic.detailed
            Layout.fillWidth: true
            spacing: 12
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                RowLayout {
                    spacing: 4
                    Impl.IconImage {
                        source: Qt.resolvedUrl("../icons/arrow-down.svg")
                        sourceSize: Qt.size(14, 14)
                        color: Theme.accent
                    }
                    Hint {
                        Layout.fillWidth: false
                        text: traffic.liveDownload || "—"
                        color: Theme.accent
                        font.pixelSize: 11
                    }
                }
                Hint {
                    Layout.fillWidth: false
                    text: traffic.downTotalText
                    color: Theme.muted
                    font.pixelSize: 10
                    Accessible.name: I18n.t("Session download") + " " + text
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                RowLayout {
                    spacing: 4
                    Impl.IconImage {
                        source: Qt.resolvedUrl("../icons/arrow-down.svg")
                        sourceSize: Qt.size(14, 14)
                        rotation: 180
                        color: Theme.success
                    }
                    Hint {
                        Layout.fillWidth: false
                        text: traffic.liveUpload || "—"
                        color: Theme.success
                        font.pixelSize: 11
                    }
                }
                Hint {
                    Layout.fillWidth: false
                    text: traffic.upTotalText
                    color: Theme.muted
                    font.pixelSize: 10
                    Accessible.name: I18n.t("Session upload") + " " + text
                }
            }
        }
    }

    RowLayout {
        visible: !traffic.live
        Layout.fillWidth: false
        spacing: 16
        Repeater {
            model: 2
            delegate: RowLayout {
                id: direction
                required property int index
                spacing: 4
                Impl.IconImage {
                    source: Qt.resolvedUrl("../icons/arrow-down.svg")
                    sourceSize: Qt.size(14, 14)
                    rotation: direction.index === 0 ? 0 : 180
                    color: Theme.accent
                }
                Hint {
                    Layout.fillWidth: false
                    text: direction.index === 0 ? traffic.download : traffic.upload
                    color: Theme.accent
                    font.pixelSize: 11
                    Accessible.name: I18n.t(direction.index === 0 ? "download" : "upload") + " " + text
                }
            }
        }
    }
}
