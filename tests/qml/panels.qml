import QtQuick
import Quickshell
import "bar"
import "services"

ShellRoot {
    PreviewServer {}
    Probe { panels: [wide, small] }

    component Sample: PanelRow {
        height: 44
        widgets: {
            const result = {}
            for (const key of Preferences.widgets)
                result[key] = { visible: key !== "player" || width > 800, implicitWidth: 40 }
            return result
        }
    }

    Sample { id: wide; width: 1200 }
    Sample { id: small; width: 600 }
}
