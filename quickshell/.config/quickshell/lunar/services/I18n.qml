pragma Singleton

import QtQuick
import Quickshell
import "../i18n/ru.js" as Ru

Singleton {
    id: root

    readonly property var languages: [
        { code: "en_US", name: "English (US)" },
        { code: "ru_RU", name: "Русский" }
    ]
    readonly property string systemLanguage: Qt.locale().name.startsWith("ru") ? "ru_RU" : "en_US"
    readonly property string language: supported(Preferences.language) ? Preferences.language : systemLanguage
    readonly property bool russian: language === "ru_RU"
    readonly property var locale: Qt.locale(language)

    function supported(code) {
        return languages.some(item => item.code === code)
    }

    function select(code) {
        if (supported(code) || code === "") Preferences.change({ language: code })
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
}
