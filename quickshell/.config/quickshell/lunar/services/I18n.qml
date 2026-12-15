pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io
import "../i18n/ru.js" as Ru

Singleton {
    id: root

    readonly property string dir: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/lunar"
    readonly property var languages: [
        { code: "en_US", name: "English (US)" },
        { code: "ru_RU", name: "Русский" }
    ]
    readonly property string systemLanguage: Qt.locale().name.startsWith("ru") ? "ru_RU" : "en_US"
    readonly property string language: supported(config.language) ? config.language : systemLanguage
    readonly property bool russian: language === "ru_RU"
    readonly property var locale: Qt.locale(language)
    property bool ready: false

    function supported(code) {
        return languages.some(item => item.code === code)
    }

    function select(code) {
        if (supported(code)) config.language = code
    }

    // English source strings double as the fallback for untranslated messages.
    function t(source) {
        return russian ? (Ru.strings[source] ?? source) : source
    }

    function shortDate(date) {
        return date.toLocaleDateString(locale, russian ? "d MMM" : "MMM d").toUpperCase()
    }

    function decimal(value) {
        return Number(value).toLocaleString(locale, "f", 1)
    }

    Process {
        running: true
        command: ["mkdir", "-p", root.dir]
        onExited: root.ready = true
    }

    JsonAdapter {
        id: config
        property string language: ""
    }

    FileView {
        path: root.ready ? root.dir + "/settings.json" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onAdapterUpdated: writeAdapter()
        adapter: config
    }
}
