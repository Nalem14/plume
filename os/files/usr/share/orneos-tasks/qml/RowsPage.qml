// The tasks as lines: a day under its Klein head, a list by sections, all of them by list, a tag, what is done by day. Only the
// lines on screen exist; a task ticked slides away, the others close the gap.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

ListView {
    id: view
    readonly property var p: tasks.page
    readonly property bool day: p.kind === "day"
    readonly property real side: Math.max(width < 780 ? 20 : day ? 36 : 32, (width - 1120) / 2)
    function focusLine() { if (headerItem && headerItem.item && headerItem.item.line && headerItem.item.line.visible) { positionViewAtBeginning(); headerItem.item.line.focusLine(); return true } return false }
    function typeLine(words) { if (focusLine()) headerItem.item.line.type(words) }
    function see(key) { const i = tasks.rows.indexOf(key); if (i >= 0) positionViewAtIndex(i, ListView.Contain) }
    model: tasks.rows
    boundsBehavior: Flickable.StopAtBounds
    cacheBuffer: 600
    reuseItems: false
    // the head grows (the plan of Ornis, a filter): what was at the top stays at the top
    property bool atTop: true
    onContentYChanged: if (moving || flicking) atTop = contentY <= originY + 2
    onMovementEnded: atTop = contentY <= originY + 2
    onOriginYChanged: if (atTop && !moving) positionViewAtBeginning()
    Connections { target: tasks; function onMoved() { view.atTop = true; view.positionViewAtBeginning() } }
    ListScrollBar { list: view }

    header: Column {
        width: view.width
        property alias item: headLoader.item
        Loader { id: headLoader; width: parent.width; sourceComponent: view.day ? dayHead : listHead }
        Item { visible: view.day; width: 1; height: 14 }
        Skeleton { visible: view.p.ready === false; x: view.side; width: view.width - 2 * view.side; height: 320; tone: theme.c.line; rows: 6 }
        Blank {
            visible: !!view.p.empty && view.p.ready !== false
            x: view.side; width: view.width - 2 * view.side
            e: view.p.empty || ({})
        }
    }
    Component { id: dayHead; DayHead {} }
    Component { id: listHead; PageHead { side: view.side } }
    footer: Item { width: 1; height: 90 }

    add: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 180 } }
    remove: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 120 } }
    displaced: Transition { NumberAnimation { property: "y"; duration: 200; easing.type: Easing.OutCubic } NumberAnimation { property: "opacity"; to: 1; duration: 80 } }
    move: Transition { NumberAnimation { property: "y"; duration: 200; easing.type: Easing.OutCubic } }

    delegate: Item {
        id: cell
        required property var row
        required property string kind
        required property string rowKey
        required property int index
        readonly property var r: row || ({})
        readonly property bool boxed: kind === "task" || kind === "sub" || kind === "add" || kind === "none" || kind === "more"
        width: view.width
        height: part.item ? part.item.implicitHeight : 58

        // the card of a group, drawn line by line
        Rectangle {
            visible: cell.boxed
            x: view.side; width: parent.width - 2 * view.side
            y: 0; height: parent.height
            color: theme.c.line
            topLeftRadius: cell.r.first ? 10 : 0; topRightRadius: topLeftRadius
            bottomLeftRadius: cell.r.last ? 10 : 0; bottomRightRadius: bottomLeftRadius
        }
        Loader {
            id: part
            x: view.side + (cell.boxed ? 1 : 0)
            width: parent.width - 2 * x
            y: 0
            sourceComponent: cell.kind === "task" || cell.kind === "sub" ? taskC : cell.kind === "head" ? headC : cell.kind === "done" ? doneC : cell.kind === "gap" ? gapC : cell.kind === "none" ? noneC : addC
        }
        Component {
            id: taskC
            Item {
                implicitHeight: line.implicitHeight + (cell.r.first ? 1 : 0) + 1
                TaskRow {
                    id: line
                    y: cell.r.first ? 1 : 0; width: parent.width; height: implicitHeight
                    row: cell.r; first: !!cell.r.first; last: !!cell.r.last
                    over: rowDrop.zone === "into"
                }
                Rectangle { visible: rowDrop.zone === "before" || rowDrop.zone === "after"; x: 8; width: parent.width - 16; height: 3; radius: 2; y: rowDrop.zone === "before" ? -1 : parent.height - 2; color: theme.c.action; z: 5 }
                DropArea {
                    id: rowDrop
                    anchors.fill: parent
                    property string zone
                    function zoneAt(d) {
                        if (win.dragged.indexOf(cell.r.key) >= 0) return ""
                        const y = d.y / height, own = d.formats.indexOf("orneos/tasks") >= 0
                        const into = cell.r.edit && (!own || win.draggedList === cell.r.list), sorted = own && (view.p.manual || (view.p.sections || []).length > 0)
                        return sorted && (y < 0.3 || !into && y < 0.5) ? "before" : sorted && (y > 0.7 || !into) ? "after" : into ? "into" : ""
                    }
                    onEntered: drag => { drag.accepted = win.takes(drag); zone = drag.accepted ? zoneAt(drag) : "" }
                    onPositionChanged: drag => zone = zoneAt(drag)
                    onExited: zone = ""
                    onDropped: drop => {
                        const z = zoneAt(drop); zone = ""
                        if (z === "") return
                        if (z === "into") win.dropped(drop, "into:" + cell.r.key, null)
                        else win.dropped(drop, (view.p.sections || []).length ? "sec:" + tasks.rows.secOf(cell.r.key) : "order", view.p.manual ? { key: cell.r.key, after: z === "after" } : null)
                    }
                }
            }
        }
        Component {
            id: headC
            Item {
                id: head
                implicitHeight: cell.index === 0 ? 42 : 60
                HoverHandler { id: headHover }
                Rectangle { anchors.fill: headRow; anchors.margins: -2; radius: 8; visible: headDrop.lit; color: theme.c.tint; border.width: 2; border.color: theme.c.action }
                RowLayout {
                    id: headRow
                    x: 2; anchors.bottom: parent.bottom; anchors.bottomMargin: 6
                    width: parent.width - 4; height: 30
                    spacing: 9
                    Say { text: cell.r.title || ""; font.pixelSize: 15; font.weight: Font.DemiBold; color: cell.r.late ? theme.c.danger : theme.c.text; Layout.maximumWidth: parent.width - 120 }
                    Say { text: cell.r.n; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                    Item { Layout.fillWidth: true }
                    OButton { visible: cell.r.act === "lateToday"; height_: 30; text: app.words.allToToday; onClicked: tasks.act("lateToday", []) }
                    IconBtn { id: secBtn; visible: cell.r.act === "section"; opacity: headHover.hovered || visualFocus ? 1 : 0; size: 28; iconName: "more"; tip: app.words.sectionOptions; onClicked: win.menu("section", [view.p.href, cell.r.sec], secBtn) }
                }
                DropSpot { id: headDrop; anchors.fill: parent; target: cell.r.act === "section" ? "sec:" + cell.r.sec : "" }
            }
        }
        Component {
            id: doneC
            Item {
                implicitHeight: 54
                Row {
                    y: 14; spacing: 8
                    OButton { kind: "quiet"; iconName: cell.r.open ? "chevronUp" : "chevronDown"; text: cell.r.title || ""; onClicked: tasks.act("showDone", [cell.r.g]) }
                    OButton { visible: !!cell.r.clear; kind: "quiet"; danger: true; iconName: "trash"; text: app.words.clearDone; onClicked: tasks.act("clearDone", [view.p.href || ""]) }
                }
            }
        }
        Component { id: gapC; Item { implicitHeight: cell.index === 0 ? 2 : 14 } }
        Component {
            id: noneC
            Rectangle {
                implicitHeight: 58
                color: theme.c.card; radius: 9; y: 1
                Say { x: 16; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 32; text: cell.r.title || ""; color: theme.c.muted }
                DropSpot { anchors.fill: parent; target: view.p.write ? "sec:" + tasks.rows.secOf(cell.r.key) : "" }
            }
        }
        Component {
            id: addC
            Item {
                implicitHeight: 46 + (cell.r.first ? 2 : 1)
                AbstractButton {
                    id: addBtn
                    y: cell.r.first ? 1 : 0; width: parent.width; height: 46
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    Accessible.name: cell.r.title || ""
                    onClicked: cell.kind === "more" ? tasks.act("more", [cell.r.group]) : tasks.act("addIn", [cell.r.sec || ""])
                    background: Rectangle {
                        color: addBtn.hovered || addDrop.lit ? theme.c.tint : theme.c.card
                        topLeftRadius: cell.r.first ? 9 : 0; topRightRadius: topLeftRadius; bottomLeftRadius: cell.r.last ? 9 : 0; bottomRightRadius: bottomLeftRadius
                        border.width: addBtn.visualFocus ? 2 : 0; border.color: theme.c.saffron
                    }
                    contentItem: Row {
                        spacing: 12; leftPadding: 16; topPadding: 13
                        Icon { name: cell.kind === "more" ? "chevronDown" : "plus"; size: 20; color: addBtn.hovered ? theme.c.action : theme.c.muted }
                        Say { text: cell.r.title || ""; font.weight: Font.Medium; color: addBtn.hovered ? theme.c.action : theme.c.muted }
                    }
                }
                DropSpot { id: addDrop; anchors.fill: parent; target: cell.kind === "add" ? "sec:" + (cell.r.sec || "") : "" }
            }
        }
    }
}
