// What was deleted, as the cloud keeps it: put back, or gone for good.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ScrollPage {
    id: page
    readonly property var bin: tasks.bin
    top_: 920
    RowLayout {
        x: page.side; width: page.width - 2 * page.side; height: 96
        spacing: 10
        Burger {}
        Column {
            Layout.fillWidth: true
            Say { width: parent.width; text: app.words.trash; font.pixelSize: 28; font.weight: Font.DemiBold; font.letterSpacing: -0.8 }
            Say { width: parent.width; text: page.bin.lead; color: theme.c.muted }
        }
        OButton { visible: page.bin.items.length > 0; danger: true; iconName: "trash"; text: app.words.emptyBin; onClicked: tasks.act("askEmptyBin", []) }
    }
    Skeleton { visible: !page.bin.read && page.bin.items.length === 0; x: page.side; width: page.width - 2 * page.side; height: 260; tone: theme.c.line; rows: 5 }
    Blank { visible: page.bin.read && page.bin.items.length === 0; x: page.side; width: page.width - 2 * page.side; e: ({ icon: page.bin.error ? "warning" : "trash", title: page.bin.error ? page.bin.error : app.words.binEmpty }) }
    Rectangle {
        visible: page.bin.items.length > 0
        x: page.side; width: page.width - 2 * page.side; height: rows.height + 2
        radius: 10; color: theme.c.card; border.width: 1; border.color: theme.c.line
        Column {
            id: rows
            x: 1; y: 1; width: parent.width - 2
            Repeater {
                model: page.bin.items
                Item {
                    id: line
                    required property var modelData
                    required property int index
                    width: rows.width; height: 58
                    Rectangle { visible: line.index > 0; width: parent.width; height: 1; color: theme.c.line }
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 8
                        spacing: 8
                        Column {
                            Layout.fillWidth: true
                            Say { width: parent.width; text: line.modelData.name; font.weight: Font.Medium; font.pixelSize: 15 }
                            Say { width: parent.width; text: line.modelData.sub; font.pixelSize: 13; color: theme.c.muted }
                        }
                        OButton { height_: 30; iconName: "restore"; iconSize: 16; text: app.words.restore; onClicked: tasks.act("restore", [line.modelData.href]) }
                        IconBtn { iconName: "close"; tip: app.words.delForever; onClicked: tasks.act("askPurge", [line.modelData.href]) }
                    }
                }
            }
        }
    }
}
