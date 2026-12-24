// The head of a list, of all the tasks, of a tag…: its ring, its name, who shares it, how it is shown, its menu; then the line
// to add a task and the filters.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

Item {
    id: head
    readonly property var p: tasks.page
    readonly property bool list: p.kind === "list"
    property real side: Math.max(width < 780 ? 20 : 32, (width - 1120) / 2)
    property alias line: cap
    property bool capture: !!p.capture
    readonly property var filter: p.filter || ({ tags: [], mine: false })
    implicitHeight: col.height + 22

    Column {
        id: col
        x: head.side; y: 22; width: head.width - 2 * head.side
        spacing: 0
        RowLayout {
            width: parent.width
            spacing: 12
            Burger { Layout.rightMargin: -4 }
            DayRing { visible: head.list && !!head.p.ring; implicitWidth: 46; implicitHeight: 46; lineWidth: 5; n: head.p.ring ? head.p.ring.n : 0; k: head.p.ring ? head.p.ring.k : 0; on: Look.ink(head.p.color, theme.c) }
            Column {
                Layout.fillWidth: true; Layout.minimumWidth: 80
                Say { width: parent.width; text: head.p.title || ""; font.pixelSize: 28; font.weight: Font.DemiBold; font.letterSpacing: -0.8 }
                Say { width: parent.width; visible: text !== ""; text: head.p.sub || ""; color: theme.c.muted }
            }
            AbstractButton {
                visible: head.list && (head.p.faces || []).length > 0
                implicitHeight: 34; implicitWidth: facesRow.implicitWidth + 8
                hoverEnabled: true; focusPolicy: Qt.TabFocus
                Accessible.name: app.words.sharing
                onClicked: tasks.act("share", [head.p.href])
                background: Rectangle { radius: 6; color: parent.hovered ? theme.c.hover : "transparent"; border.width: parent.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                contentItem: Item { Row { id: facesRow; anchors.centerIn: parent; spacing: -5; Repeater { model: (head.p.faces || []).slice(0, 5); Avatar { required property var modelData; who: modelData } } } }
                ToolTip.text: app.words.sharing; ToolTip.visible: hovered; ToolTip.delay: 450
            }
            IconBtn { visible: head.list && !head.p.board && (head.p.faces || []).length === 0; iconName: "people"; tip: app.words.share; onClicked: tasks.act("share", [head.p.href]) }
            OButton { visible: head.list && !!head.p.board; iconName: "kanban"; text: head.width > 760 ? app.words.openBoard : ""; tip: head.width > 760 ? "" : app.words.openBoard; onClicked: tasks.act("openBoard", [head.p.href]) }
            OButton { visible: !!head.p.tidy && ornis.usable; iconName: "ornis"; text: app.words.tidy; onClicked: tasks.act("tidy", []) }
            Seg {
                visible: head.list
                small: head.width < 800
                options: [{ v: "list", icon: "listBullet", t: app.words.asList }, { v: "board", icon: "kanban", t: app.words.asBoard }, { v: "timeline", icon: "table", t: app.words.asTimeline }]
                value: head.p.mode || "list"
                onPicked: v => tasks.act("mode", [v])
            }
            Row {
                IconBtn { id: sortBtn; visible: head.list || head.p.kind === "flat"; iconName: "sort"; tip: app.words.sortFilter; onClicked: win.menu("sort", [], sortBtn) }
                IconBtn { id: smartBtn; visible: !!head.p.smart; iconName: "edit"; tip: app.words.editSmart; onClicked: tasks.act("editSmart", [head.p.smart]) }
                IconBtn { id: listBtn; visible: head.list; iconName: "more"; tip: app.words.listOptions; onClicked: win.menu("list", [head.p.href], listBtn) }
            }
        }
        Item { width: 1; height: 16 }
        Notice {
            visible: head.list && !!head.p.readonly
            width: parent.width
            icon: "lock"; text: head.p.readonly || ""; button: head.p.owner ? app.words.askAccess : ""
            onPressed: tasks.act("askAccess", [])
        }
        Item { visible: head.list && !!head.p.readonly; width: 1; height: 12 }
        CaptureLine { id: cap; visible: head.capture; width: parent.width; onGaveUp: win.takeFocus() }
        Item { visible: head.capture; width: 1; height: 14 }
        Flow {
            visible: head.filter.tags.length > 0 || !!head.filter.mine
            width: parent.width; spacing: 6; bottomPadding: 10
            Item { width: 20; height: 28; Icon { anchors.centerIn: parent; name: "sort"; size: 17; color: theme.c.muted } }
            Repeater {
                model: head.filter.tags
                Chip { required property string modelData; text: "#" + modelData; trail: "close"; tint: theme.c.famOrganize; tip: app.words.noFilter; onClicked: tasks.act("filterTag", [modelData]) }
            }
            Chip { visible: !!head.filter.mine; text: app.words.givenToMe; trail: "close"; tint: theme.c.famSpace; tip: app.words.noFilter; onClicked: tasks.act("filterMine", []) }
        }
    }
}
