// Any scene, any card, any word of the book
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: finder
    width: Math.min(560, parent ? parent.width - 48 : 560)
    property var list: []
    function start() { books.flush(); q.text = ""; list = books.find(""); open(); Qt.callLater(() => q.forceActiveFocus()) }
    function go(r) { close(); if (r.kind === "scene") book.go("write", r.key, r.find ? { find: r.find } : { at: "start" }); else if (r.kind === "cut") book.cuts(); else if (r.kind === "draft" || r.kind === "review") book.noteRequested(r.note); else book.fiche(r.key) }
    OTextField { id: q; objectName: "finderField"; Layout.fillWidth: true; iconName: "search"; placeholderText: books.t.findIn; Accessible.name: books.t.findIn; onTextChanged: { finder.list = books.find(text); rows.currentIndex = 0 } Keys.onDownPressed: rows.incrementCurrentIndex(); Keys.onUpPressed: rows.decrementCurrentIndex(); onAccepted: if (finder.list[rows.currentIndex]) finder.go(finder.list[rows.currentIndex]) }
    ListView {
        id: rows
        objectName: "finderRows"
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(400, Math.max(60, contentHeight))
        clip: true; boundsBehavior: Flickable.StopAtBounds
        model: finder.list
        currentIndex: 0
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        delegate: AbstractButton {
            id: one
            required property var modelData
            required property int index
            width: ListView.view.width; height: modelData.sub ? 52 : 38
            hoverEnabled: true; Accessible.name: modelData.title
            onClicked: finder.go(modelData)
            background: Rectangle { radius: 7; color: one.hovered || rows.currentIndex === one.index ? theme.c.hover : "transparent" }
            contentItem: Item { Icon { x: 10; y: 10; name: ({ scene: "note", person: "people", place: "location", cut: "cut", research: "folder", thread: "link", secret: "lock" })[one.modelData.kind] || "book"; size: 17; color: theme.c.muted } Column { x: 38; y: 7; width: parent.width - 46; Say { width: parent.width; text: one.modelData.title; size: 14; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: one.modelData.sub; size: 12.5; muted: true; elide: Text.ElideRight } } }
        }
        Say { visible: !finder.list.length; anchors.centerIn: parent; text: app.t.ask_nothing; muted: true }
    }
}
