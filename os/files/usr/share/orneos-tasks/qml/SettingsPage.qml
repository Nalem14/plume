// The settings of Tâches: the account's own (the same on the web and here), and what belongs to this computer.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ScrollPage {
    id: page
    top_: 980
    readonly property var groups: { tasks.account; tasks.page; app.prefs; return tasks.read("settings", []) }
    readonly property bool two: width - 2 * side > 760
    Row {
        x: page.side; topPadding: 26; bottomPadding: 18; spacing: 10
        Burger {}
        Say { width: page.width - 2 * page.side - 50; text: app.words.settings; font.pixelSize: 28; font.weight: Font.DemiBold; font.letterSpacing: -0.8 }
    }
    Row {
        x: page.side; spacing: 20
        Repeater {
            model: page.two ? 2 : 1
            Column {
                id: half
                required property int index
                width: page.two ? (page.width - 2 * page.side - 20) / 2 : page.width - 2 * page.side
                spacing: 22
                Repeater {
                    // the first, the fourth and the fifth at the left, the others at the right: about the same height
                    model: page.groups.filter((g, i) => !page.two || (half.index === 0) === (i === 0 || i >= 3))
                    Column {
                        id: group
                        required property var modelData
                        width: half.width; spacing: 8
                        Say { text: group.modelData.title; font.pixelSize: 15; font.weight: Font.DemiBold }
                        Rectangle {
                            width: parent.width; height: lines.height + 2
                            radius: 10; color: theme.c.card; border.width: 1; border.color: theme.c.line
                            Column {
                                id: lines
                                x: 1; y: 1; width: parent.width - 2
                                Repeater {
                                    model: group.modelData.rows
                                    Item {
                                        id: line
                                        required property var modelData
                                        required property int index
                                        readonly property var r: modelData
                                        width: lines.width; height: Math.max(52, words.height + 20)
                                        Rectangle { visible: line.index > 0; width: parent.width; height: 1; color: theme.c.line }
                                        RowLayout {
                                            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12
                                            spacing: 8
                                            Column {
                                                id: words
                                                Layout.fillWidth: true
                                                Say { width: parent.width; text: line.r.label; wrapMode: Text.Wrap }
                                                Say { width: parent.width; visible: text !== ""; text: line.r.sub || ""; wrapMode: Text.Wrap; font.pixelSize: 13; color: theme.c.muted }
                                            }
                                            Drop { id: v1; visible: !!line.r.value && !!line.r.menu; most: 210; text: line.r.value || ""; onClicked: win.menu(line.r.menu[0], line.r.menu[1], v1) }
                                            Say { visible: !!line.r.value2; text: "–"; color: theme.c.muted }
                                            Drop { id: v2; visible: !!line.r.value2; text: line.r.value2 || ""; onClicked: win.menu(line.r.menu2[0], line.r.menu2[1], v2) }
                                            OSwitch { visible: line.r.switch === true; checked: !!line.r.on; onToggled: tasks.act(line.r.do[0], line.r.do[1]); Accessible.name: line.r.label }
                                            OButton { id: b1; visible: !!line.r.button; iconName: line.r.icon || ""; iconSize: 16; text: line.r.button || ""; onClicked: line.r.menu ? win.menu(line.r.menu[0], line.r.menu[1], b1) : tasks.act(line.r.do[0], line.r.do[1]) }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    Say { x: page.side; topPadding: 24; bottomPadding: 8; text: app.words.shortcuts; font.pixelSize: 15; font.weight: Font.DemiBold }
    KeysList { x: page.side; width: page.width - 2 * page.side }
}
