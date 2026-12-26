pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root

    readonly property var light: ({
        background: "#f5f5f7", surface: "#ffffff", control: "#e7e7eb", border: "#ceced5",
        text: "#19191e", muted: "#5e5e69", accent: "#25252b",
        success: "#217143", warning: "#915008", error: "#b52b3c"
    })
    readonly property var dark: ({
        background: "#101010", surface: "#171717", control: "#202020", border: "#303030",
        text: "#eeeeee", muted: "#929292", accent: "#e8e8e8",
        success: "#8fbf8f", warning: "#c9a86a", error: "#ff7a7a"
    })
    readonly property var userDefaults: ({
        background: "#151522", surface: "#1d1d30", control: "#292940", border: "#41415e",
        text: "#f0efff", muted: "#abaac9", accent: "#b6a2ff",
        success: "#81d8bb", warning: "#edc183", error: "#ff899c"
    })
    property var legacy: userDefaults
    readonly property var user: Preferences.palette ? normalize(Preferences.palette) : legacy
    readonly property string mode: ["light", "user"].includes(Preferences.theme) ? Preferences.theme : "dark"
    readonly property var colors: mode === "user" ? user : mode === "light" ? light : dark

    readonly property color background: colors.background
    readonly property color surface: colors.surface
    readonly property color control: colors.control
    readonly property color border: colors.border
    readonly property color text: colors.text
    readonly property color muted: colors.muted
    readonly property color accent: colors.accent
    readonly property color success: colors.success
    readonly property color warning: colors.warning
    readonly property color error: colors.error

    readonly property color secondary: Qt.tint(text, Qt.alpha(background, 0.15))
    readonly property color hover: Qt.tint(control, Qt.alpha(text, 0.07))
    readonly property color track: Qt.tint(border, Qt.alpha(background, 0.22))
    readonly property color accentText: contrastText(accent)
    readonly property color accentMuted: Qt.tint(accentText, Qt.alpha(accent, 0.28))
    readonly property color accentError: Qt.tint(accentText, Qt.alpha(error, 0.55))

    function luminance(c) {
        function linear(v) {
            return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
        }
        return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b)
    }

    function contrastText(c) {
        return luminance(c) > 0.179 ? "#101010" : "#ffffff"
    }

    function readable(foreground: color, backgroundColor: color, minimum: real): color {
        const a = luminance(foreground) + 0.05
        const b = luminance(backgroundColor) + 0.05
        if (Math.max(a, b) / Math.min(a, b) >= minimum) return foreground
        return b > 0.229 ? "#000000" : "#ffffff"
    }

    function valid(value) {
        return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value)
    }

    function normalize(data) {
        const next = Object.assign({}, userDefaults)
        for (const role of Object.keys(next))
            if (valid(data?.[role])) next[role] = data[role].toLowerCase()
        return next
    }

    function setColor(role, hex) {
        if (!Object.keys(userDefaults).includes(role) || !valid(hex)) return
        const next = Object.assign({}, user)
        next[role] = hex.toLowerCase()
        Preferences.change({ theme: "user", palette: next })
    }

    function reset() {
        Preferences.change({ theme: "user", palette: userDefaults })
    }

    FileView {
        // Read pre-Settings palettes without rewriting or deleting the original.
        path: Preferences.directoryReady ? Preferences.dir + "/theme.json" : ""
        printErrors: false
        watchChanges: true
        onFileChanged: reload()
        onLoadFailed: root.legacy = root.userDefaults
        onLoaded: {
            try {
                root.legacy = root.normalize(JSON.parse(text()))
            } catch (error) {
                console.warn("theme.json:", error)
            }
        }
    }
}
