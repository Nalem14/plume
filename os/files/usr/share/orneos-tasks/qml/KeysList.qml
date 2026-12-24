// The keys of Tâches, in a card, on one or two columns.
import QtQuick
import "components/keys.js" as KeyNames

Rectangle {
    id: keys
    readonly property var rows: tasks.read("keys", [])
    readonly property int cols: width > 640 ? 2 : 1
    implicitHeight: grid.height + 20; height: implicitHeight
    radius: 10; color: theme.c.card; border.width: 1; border.color: theme.c.line
    Grid {
        id: grid
        x: 16; y: 10; width: parent.width - 32
        columns: keys.cols; columnSpacing: 32
        Repeater {
            model: keys.rows
            Item {
                id: line
                required property var modelData
                width: (grid.width - 32 * (keys.cols - 1)) / keys.cols; height: 36
                Say { anchors.verticalCenter: parent.verticalCenter; width: parent.width - cap.width - 12; text: line.modelData.text }
                Rectangle {
                    id: cap
                    anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                    width: capText.implicitWidth + 14; height: 24; radius: 4; color: theme.c.bg; border.width: 1; border.color: theme.c.line
                    Say { id: capText; anchors.centerIn: parent; text: KeyNames.keys(line.modelData.key === "Ctrl+K" && !win.viewKeys ? "Ctrl+F" : line.modelData.key); font.family: "JetBrains Mono"; font.pixelSize: 11; color: theme.c.muted }
                }
            }
        }
    }
}
