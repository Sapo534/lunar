pragma ComponentBehavior: Bound

import QtQuick
import Quickshell.Io

SocketServer {
    id: server
    path: Preferences.previewPath
    active: path !== ""
    property var owner: null

    // Tie the preview to the editor's connection, including abnormal exits.
    handler: Socket {
        id: client
        parser: SplitParser {
            onRead: line => {
                try {
                    const patch = JSON.parse(line)
                    if (patch !== null && (typeof patch !== "object" || Array.isArray(patch))) return
                    server.owner = client
                    Preferences.draft = patch
                } catch (e) {
                    console.warn("Invalid Lunar preview")
                }
            }
        }
        onConnectionStateChanged: {
            if (!connected && server.owner === client) {
                server.owner = null
                Preferences.cancel()
            }
        }
    }
}
