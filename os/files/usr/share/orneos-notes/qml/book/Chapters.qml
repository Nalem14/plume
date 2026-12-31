// The parts, the chapters and the scenes of the one shown; carried from place to place with the pointer, moved by their menu too.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: col
    property var write
    readonly property bool ro: !!books.head.readonly
    readonly property var c: theme.c

    Moves { id: moves; chooser: chooser; readOnly: col.ro; go: (key, o) => col.write.show(key, o); onCardAsked: key => { col.write.show(key, { focus: false }); col.write.showMargin(true, "scene") } }
    Choose { id: chooser }

    // ---- carried
    property var held: null                           // the row carried
    property int over: -1
    property string side: ""                          // before | after | into
    property point at
    function carry(row, item, p) {
        const q = item.mapToItem(list, p.x, p.y)
        held = row; at = q
        const y = q.y + list.contentY, i = list.indexAt(20, Math.max(list.originY, Math.min(y, list.originY + list.contentHeight - 1))), to = i >= 0 ? books.column.at(i) : null, it = i >= 0 ? list.itemAtIndex(i) : null
        over = -1; side = ""
        if (!to || !it || to.key === row.key) return
        const low = y > it.y + it.height / 2
        if (row.kind === "scene" && to.kind === "scene") { over = i; side = low ? "after" : "before" }
        else if (row.kind === "scene" && to.kind === "chapter") { over = i; side = "into" }
        else if (row.kind === "chapter" && to.kind === "chapter") { over = i; side = low ? "after" : "before" }
        else if (row.kind === "chapter" && to.kind === "scene") { for (let k = i; k >= 0; k--) if (books.column.at(k).kind === "chapter") { over = k; side = "after"; break } if (over >= 0 && books.column.at(over).key === row.key) { over = -1; side = "" } }
        // near an edge, the column goes on
        const lo = list.originY - list.topMargin, hi = Math.max(lo, list.originY + list.contentHeight + list.bottomMargin - list.height)
        if (q.y < 30 && list.contentY > lo) list.contentY = Math.max(lo, list.contentY - 14); else if (q.y > list.height - 30 && list.contentY < hi) list.contentY = Math.min(hi, list.contentY + 14)
    }
    function drop() {
        const a = held, to = over >= 0 ? books.column.at(over) : null, how = side
        held = null; over = -1; side = ""
        if (!a || !to) return
        Qt.callLater(() => {
            if (a.kind === "scene") books.moveScene(a.key, to.chapter, to.kind === "scene" ? to.at + (how === "after" ? 1 : 0) : -1)
            else books.moveChapter(a.chapter, to.chapter, how === "after")
        })
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        ListView {
            id: list
            Layout.fillWidth: true; Layout.fillHeight: true
            topMargin: 6; bottomMargin: 20
            clip: true
            model: books.column
            boundsBehavior: Flickable.StopAtBounds
            reuseItems: false
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            // the scene one is in stays in sight
            function reveal() { const i = books.column.find(col.write.cur); if (i < 0 || height < 60) return; for (let k = i; k >= 0; k--) if (books.column.at(k).kind === "chapter") { positionViewAtIndex(k < 2 ? 0 : k, k < 2 ? ListView.Beginning : ListView.Contain); break } positionViewAtIndex(i, ListView.Contain) }
            onHeightChanged: Qt.callLater(reveal)
            Connections { target: col.write; function onCurChanged() { Qt.callLater(list.reveal) } }
            Component.onCompleted: Qt.callLater(reveal)
            delegate: Item {
                id: slot
                required property var row
                required property int index
                width: list.width
                height: row.kind === "part" || row.kind === "loose" ? 38 : 32
                opacity: col.held && col.held.key === row.key ? 0.4 : 1
                Rectangle { visible: col.over === slot.index && col.side !== "into"; x: 8; width: parent.width - 16; height: 2; radius: 1; y: col.side === "after" ? parent.height - 1 : -1; color: col.c.action; z: 3 }
                Say { visible: slot.row.kind === "part" || slot.row.kind === "loose"; x: 18; y: 16; width: parent.width - 90; text: visible ? slot.row.title : ""; size: 13; font.weight: Font.Bold; muted: true; elide: Text.ElideRight }
                Say { visible: slot.row.kind === "part" && !(partHover.hovered || partMore.visualFocus); anchors.right: parent.right; anchors.rightMargin: 18; y: 17; text: slot.row.words || ""; mono: true; size: 11.5; muted: true }
                HoverHandler { id: partHover; enabled: slot.row.kind === "part" }
                OButton { id: partMore; visible: slot.row.kind === "part" && !col.ro; opacity: partHover.hovered || visualFocus ? 1 : 0; anchors.right: parent.right; anchors.rightMargin: 10; y: 12; kind: "quiet"; height_: 24; implicitWidth: 28; iconName: "more"; iconSize: 15; tip: books.t.more; onClicked: moves.part(partMore, slot.row) }
                TapHandler { enabled: slot.row.kind === "part" && !col.ro; acceptedButtons: Qt.RightButton; onTapped: p => moves.part(slot, slot.row, p.position) }
                AbstractButton {
                    id: one
                    visible: slot.row.kind === "chapter" || slot.row.kind === "scene" || slot.row.kind === "adopt"
                    readonly property bool scene: slot.row.kind !== "chapter"
                    readonly property bool on: !!slot.row.on
                    x: 8; width: parent.width - 16; height: 32
                    hoverEnabled: true
                    Accessible.name: (slot.row.n ? slot.row.n + ". " : "") + slot.row.title
                    onClicked: {
                        if (slot.row.kind === "adopt") { col.write.show(slot.row.scene, {}); return }
                        if (scene) { col.write.show(slot.row.key, { at: "start" }); return }
                        if (!slot.row.scenes) { if (!col.ro) col.write.addScene(slot.row.chapter, "") }
                        else if (slot.row.here) books.fold(slot.row.chapter)
                        else col.write.show(slot.row.first, { top: true, at: "start" })
                    }
                    background: Item {
                        Surface { anchors.fill: parent; visible: one.on; radius: 6 }
                        Rectangle { anchors.fill: parent; radius: 6; visible: !one.on; color: one.hovered ? Qt.alpha(col.c.text, 0.05) : "transparent" }
                        Rectangle { anchors.fill: parent; radius: 6; visible: one.visualFocus || col.over === slot.index && col.side === "into"; color: col.side === "into" && col.over === slot.index ? col.c.tint : "transparent"; border.width: 2; border.color: one.visualFocus ? col.c.saffron : col.c.action }
                    }
                    contentItem: Item {
                        Say { visible: !one.scene; width: 20; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight; text: slot.row.n || ""; mono: true; size: 12; muted: true }
                        Dot { visible: one.scene; x: 11; anchors.verticalCenter: parent.verticalCenter; status: slot.row.status === undefined ? 1 : slot.row.status; color_: slot.row.color || "" }
                        Say { x: 28; width: parent.width - x - 8 - (count.visible ? count.implicitWidth + 6 : 26); anchors.verticalCenter: parent.verticalCenter; text: slot.row.title || ""; elide: Text.ElideRight; size: one.scene ? 14 : 14.5; font.weight: one.on || !one.scene ? Font.DemiBold : Font.Normal }
                        Say { id: count; visible: !(one.hovered || more.visualFocus) || col.ro; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter; text: slot.row.kind === "adopt" ? books.t.putBack : slot.row.words || ""; mono: slot.row.kind !== "adopt"; size: 11.5; muted: true }
                    }
                    TapHandler { enabled: !col.ro && slot.row.kind !== "adopt"; acceptedButtons: Qt.RightButton; onTapped: p => one.menu(p.position) }
                    function menu(p) { if (scene) moves.scene(one, slot.row, p); else moves.chapter(one, slot.row, p) }
                    DragHandler {
                        id: drag
                        target: null
                        enabled: !col.ro && slot.row.kind !== "adopt"
                        dragThreshold: 6
                        onActiveChanged: if (!active) col.drop()
                        onCentroidChanged: if (active) col.carry(slot.row, one, centroid.position)
                    }
                    OButton { id: more; visible: !col.ro && slot.row.kind !== "adopt"; opacity: one.hovered || visualFocus ? 1 : 0; anchors.right: parent.right; anchors.rightMargin: 3; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; height_: 26; implicitWidth: 28; iconName: "more"; iconSize: 15; tip: books.t.more; onClicked: { if (one.scene) moves.scene(more, slot.row); else moves.chapter(more, slot.row) } }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: col.c.line }
        ColumnLayout {
            Layout.margins: 8; Layout.topMargin: 6; Layout.bottomMargin: 6
            spacing: 0
            OButton { visible: !col.ro; Layout.fillWidth: true; kind: "quiet"; leading: true; iconName: "plus"; iconSize: 16; text: books.t.newScene; onClicked: col.write.addScene(-1, "") }
            OButton { Layout.fillWidth: true; kind: "quiet"; leading: true; iconName: "cut"; iconSize: 16; text: books.t.bookCuts; onClicked: book.cuts(); Say { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: books.head.cuts || ""; mono: true; size: 12; muted: true } }
        }
    }
    // what is carried, under the pointer
    Rectangle {
        visible: col.held !== null
        x: Math.min(col.width - width - 6, col.at.x + 12); y: col.at.y + 4; z: 10
        width: Math.min(220, carried.implicitWidth + 24); height: 30; radius: 6; color: col.c.overlay; border.width: 1; border.color: col.c.overlayLine
        Say { id: carried; anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 24; elide: Text.ElideRight; text: col.held ? col.held.title : ""; size: 13; font.weight: Font.DemiBold }
    }
}
