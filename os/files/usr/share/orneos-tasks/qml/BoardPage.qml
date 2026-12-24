// A list as columns: its sections, or what is to do, under way, done. The cards are dragged from one to another.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ScrollPage {
    id: page
    PageHead { width: page.width; side: page.side }
    Flickable {
        id: wide
        x: page.side; width: page.width - 2 * page.side
        height: columns.height + 14
        contentWidth: columns.width; contentHeight: height
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.horizontal: ScrollBar { policy: wide.contentWidth > wide.width + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Row {
            id: columns
            readonly property var cols: page.p.columns || []
            readonly property int count: cols.length + (page.p.write && !page.p.board ? 1 : 0)
            readonly property real each: Math.max(230, (wide.width - 12 * (count - 1)) / Math.max(1, count))
            spacing: 12
            Repeater {
                model: columns.cols
                Rectangle {
                    id: col
                    required property var modelData
                    required property int index
                    objectName: "col:" + index
                    width: columns.each; height: Math.max(180, inner.height + 20)
                    radius: 10; color: theme.dark ? "#16253F" : theme.c.chrome
                    border.width: colDrop.lit ? 2 : 0; border.color: theme.c.action
                    DropSpot { id: colDrop; anchors.fill: parent; target: page.p.write || page.p.board ? col.modelData.drop : "" }
                    Column {
                        id: inner
                        x: 9; y: 10; width: parent.width - 18
                        spacing: 8
                        RowLayout {
                            width: parent.width; height: 26
                            spacing: 8
                            Say { Layout.leftMargin: 4; Layout.maximumWidth: inner.width - 70; text: col.modelData.name; font.weight: Font.DemiBold }
                            Say { text: col.modelData.n; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                            Item { Layout.fillWidth: true }
                            IconBtn { id: colMenu; visible: !!col.modelData.menu; size: 26; iconSize: 16; iconName: "more"; tip: app.words.sectionOptions; onClicked: win.menu("section", [page.p.href, col.modelData.sec], colMenu) }
                        }
                        CardStack { width: parent.width; list: col.modelData.tasks; target: col.modelData.drop; ordered: !!page.p.manual }
                        OButton { visible: col.modelData.more > 0; kind: "quiet"; height_: 30; text: app.say("showMore", { n: col.modelData.more }); onClicked: tasks.act("more", ["c" + col.modelData.key]) }
                        OButton { visible: !!col.modelData.add; kind: "quiet"; height_: 30; iconName: "plus"; iconSize: 16; text: app.words.add; onClicked: tasks.act("addIn", [col.modelData.sec, col.modelData.drop.startsWith("state:") ? col.modelData.drop.slice(6) : ""]) }
                    }
                }
            }
            AbstractButton {
                id: fresh
                visible: !!page.p.write && !page.p.board
                width: columns.each; height: 90
                hoverEnabled: true
                focusPolicy: Qt.TabFocus
                Accessible.name: app.words.newSection
                onClicked: tasks.act("newSection", [page.p.href])
                background: Rectangle { radius: 10; color: fresh.hovered ? theme.c.tint : "transparent"; border.width: fresh.visualFocus ? 2 : 1; border.color: fresh.visualFocus ? theme.c.saffron : fresh.hovered ? theme.c.action : theme.c.line }
                contentItem: Item {
                    Row {
                        anchors.centerIn: parent; spacing: 8
                        Icon { name: "plus"; size: 18; color: fresh.hovered ? theme.c.action : theme.c.muted }
                        Say { text: app.words.newSection; font.weight: Font.DemiBold; color: fresh.hovered ? theme.c.action : theme.c.muted }
                    }
                }
            }
        }
    }
}
