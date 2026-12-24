// A list on its weeks: a bar per dated task. A bar is moved to change its dates, its edges to change one of them.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

ScrollPage {
    id: page
    readonly property int first: width < 800 ? 150 : 230          // the names
    readonly property int count: (p.days || []).length || 1
    readonly property real cell: Math.max(38, (width - 2 * side - 2 - first) / count)
    PageHead { width: page.width; side: page.side }
    RowLayout {
        x: page.side; width: page.width - 2 * page.side; height: 44
        spacing: 4
        IconBtn { iconName: "chevronLeft"; tip: app.words.earlier; onClicked: tasks.act("timeline", [-14]) }
        OButton { height_: 30; text: app.words.today; onClicked: tasks.act("timeline", [0]) }
        IconBtn { iconName: "chevronRight"; tip: app.words.later; onClicked: tasks.act("timeline", [14]) }
        Say { Layout.fillWidth: true; Layout.leftMargin: 8; text: page.p.month || ""; font.pixelSize: 15; font.weight: Font.DemiBold }
    }
    Rectangle {
        x: page.side; width: page.width - 2 * page.side
        height: grid.height + 2
        radius: 10; color: theme.c.card; border.width: 1; border.color: theme.c.line
        Item {
            id: names
            x: 1; y: 1; width: page.first; height: grid.height; z: 2
            Repeater {
                model: page.p.bars || []
                Rectangle {
                    id: name
                    required property var modelData
                    required property int index
                    y: 46 + index * 44; width: page.first; height: 44
                    color: tasks.sel === modelData.key ? theme.c.tint : nameHover.hovered ? Look.mix(theme.c.text, theme.c.card, 0.03) : theme.c.card
                    Rectangle { width: parent.width; height: 1; color: theme.c.line }
                    HoverHandler { id: nameHover }
                    MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; onClicked: mouse => mouse.button === Qt.RightButton ? win.taskMenu(name.modelData.key, name, mouse.x, mouse.y) : win.clicked(name.modelData.key, false) }
                    Tick { id: nameTick; x: 12; anchors.verticalCenter: parent.verticalCenter; size: 19; row: name.modelData }
                    Say { anchors.left: nameTick.right; anchors.leftMargin: 9; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; text: name.modelData.title; font.weight: Font.Medium; font.strikeout: !!name.modelData.done; color: name.modelData.done ? theme.c.muted : theme.c.text }
                    Rectangle { visible: win.cur === name.modelData.key && win.byKeys; anchors.fill: parent; anchors.margins: 2; radius: 6; color: "transparent"; border.width: 2; border.color: theme.c.saffron }
                }
            }
            Rectangle { x: page.first - 1; width: 1; height: parent.height; color: theme.c.line }
        }
        Flickable {
            id: wide
            x: page.first + 1; y: 1; width: parent.width - page.first - 2; height: grid.height
            contentWidth: grid.width; contentHeight: height
            clip: true; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.HorizontalFlick
            ScrollBar.horizontal: ScrollBar { policy: wide.contentWidth > wide.width + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
            Item {
                id: grid
                width: page.cell * page.count
                height: 46 + Math.max(1, (page.p.bars || []).length) * 44 + (wide.contentWidth > wide.width + 1 ? 12 : 0)
                Repeater {
                    model: page.p.days || []
                    Item {
                        id: dayCell
                        required property var modelData
                        required property int index
                        x: index * page.cell; width: page.cell; height: grid.height
                        Rectangle { anchors.fill: parent; color: dayCell.modelData.today ? theme.c.saffronTint : dayCell.modelData.off ? Qt.alpha(theme.c.text, 0.025) : "transparent"; opacity: dayCell.modelData.today ? 0.6 : 1 }
                        Column {
                            y: 7; width: parent.width
                            opacity: dayCell.modelData.off ? 0.6 : 1
                            Repeater {
                                model: [dayCell.modelData.l, dayCell.modelData.n]
                                Say { required property var modelData; width: dayCell.width; height: 16; horizontalAlignment: Text.AlignHCenter; text: modelData; font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: dayCell.modelData.today ? Font.DemiBold : Font.Medium; color: dayCell.modelData.today ? theme.c.famOrganize : theme.c.muted }
                            }
                        }
                    }
                }
                Repeater {
                    model: page.p.bars || []
                    Item {
                        id: bar
                        required property var modelData
                        required property int index
                        readonly property color tone: Look.ink(modelData.color, theme.c)
                        property real move: 0                                 // while it is dragged
                        property string side_
                        y: 46 + index * 44; width: grid.width; height: 44
                        Rectangle { width: parent.width; height: 1; color: theme.c.line }
                        Rectangle {
                            id: face
                            readonly property int gapL: bar.modelData.cutL ? 0 : 3
                            readonly property int gapR: bar.modelData.cutR ? 0 : 3
                            x: bar.modelData.a * page.cell + gapL + (bar.side_ !== "r" ? bar.move : 0)
                            width: Math.max(14, (bar.modelData.z - bar.modelData.a + 1) * page.cell - gapL - gapR + (bar.side_ === "l" ? -bar.move : bar.side_ === "r" ? bar.move : 0))
                            anchors.verticalCenter: parent.verticalCenter; height: 26
                            topLeftRadius: bar.modelData.cutL ? 0 : 5; bottomLeftRadius: topLeftRadius; topRightRadius: bar.modelData.cutR ? 0 : 5; bottomRightRadius: topRightRadius
                            color: Look.mix(bar.modelData.color, theme.c.card, bar.modelData.done ? 0.2 : 0.34)
                            opacity: bar.modelData.done ? 0.6 : 1
                            clip: true
                            border.width: tasks.sel === bar.modelData.key ? 2 : 0; border.color: theme.c.action
                            Rectangle { width: parent.width * (bar.modelData.pct || 0) / 100; height: parent.height; radius: 5; color: bar.tone }
                            Avatar { visible: !!bar.modelData.who; x: 5; anchors.verticalCenter: parent.verticalCenter; who: bar.modelData.who || ({}); size: 19 }
                            HoverHandler { id: barHover }
                            ToolTip.text: bar.modelData.tip; ToolTip.visible: barHover.hovered && bar.move === 0; ToolTip.delay: 450
                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                preventStealing: true
                                cursorShape: !bar.modelData.edit ? Qt.ArrowCursor : bar.side_ === "l" || bar.side_ === "r" || atEdge ? Qt.SizeHorCursor : Qt.OpenHandCursor
                                hoverEnabled: true
                                property bool atEdge: containsMouse && (mouseX < 9 && !bar.modelData.cutL || mouseX > width - 9 && !bar.modelData.cutR)
                                property real from
                                onPressed: mouse => { from = mapToItem(grid, mouse.x, 0).x; bar.side_ = mouse.x < 9 && !bar.modelData.cutL ? "l" : mouse.x > width - 9 && !bar.modelData.cutR ? "r" : "m" }
                                onPositionChanged: mouse => { if (pressed && bar.modelData.edit && mouse.buttons & Qt.LeftButton) bar.move = mapToItem(grid, mouse.x, 0).x - from }
                                onReleased: mouse => {
                                    const days = Math.round(bar.move / page.cell), moved = Math.abs(bar.move) > 5, how = bar.side_
                                    bar.move = 0; bar.side_ = ""
                                    if (moved) { if (days) tasks.act("bar", [bar.modelData.key, how, days]) }
                                    else if (mouse.button === Qt.RightButton) win.taskMenu(bar.modelData.key, face, mouse.x, mouse.y)
                                    else win.clicked(bar.modelData.key, false)
                                }
                                onCanceled: { bar.move = 0; bar.side_ = "" }
                            }
                        }
                    }
                }
            }
        }
        Say { visible: (page.p.bars || []).length === 0; x: 16; y: 46; height: 44; verticalAlignment: Text.AlignVCenter; width: parent.width - 32; text: app.words.timelineEmpty; color: theme.c.muted; z: 3 }
    }
    Say { x: page.side; topPadding: 8; width: page.width - 2 * page.side; text: app.words.timelineTip; font.pixelSize: 13; color: theme.c.muted }
    Tray { x: page.side; width: page.width - 2 * page.side; visible: (page.p.undated || []).length > 0; list: page.p.undated || []; n: list.length }
}
