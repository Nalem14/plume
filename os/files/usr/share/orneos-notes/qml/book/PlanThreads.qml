// What crosses the chapters: the threads, or the characters. A dot per chapter where it is, hollow when it is still to be written.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Flickable {
    id: threads
    readonly property string kind: books.view.planRows || "thread"
    property var d: ({ chapters: [], rows: [], said: "" })
    function read() { if (books.key) d = books.threads(kind) }
    onKindChanged: read()
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { threads.read() } }
    contentHeight: all.height + 60
    clip: true; boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
    Column {
        id: all
        x: plan.narrow ? 14 : 28; width: threads.width - 2 * x
        spacing: 14
        RowLayout {
            width: parent.width
            Segments { value: threads.kind; model: [{ value: "thread", text: books.t.planThreads }, { value: "person", text: books.t.people }]; onPicked: v => books.setView("planRows", v === "thread" ? null : v) }
            Item { Layout.fillWidth: true }
            OButton { visible: !plan.ro; iconName: "plus"; iconSize: 15; text: threads.kind === "thread" ? books.t.newThread : books.t.newPerson; onClicked: book.ask(text, "", threads.kind === "thread" ? books.t.threadPh : books.t.name, v => books.newCard(threads.kind, v)) }
        }
        Panel { visible: !threads.d.rows.length; width: parent.width; title: threads.kind === "thread" ? books.t.threadsNone : books.t.peopleNone; Say { width: parent.width; text: threads.kind === "thread" ? books.t.threadsNone_s : books.t.peopleNone_s; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
        Surface {
            visible: threads.d.rows.length > 0
            width: parent.width; height: 56 + threads.d.rows.length * 54
            Flickable {
                id: wide
                anchors.fill: parent; anchors.leftMargin: names.width
                readonly property real cell: Math.max(34, width / Math.max(1, threads.d.chapters.length))
                contentWidth: cell * threads.d.chapters.length; contentHeight: height
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                Repeater { model: threads.d.chapters; Say { id: n; required property string modelData; required property int index; x: index * wide.cell; y: 16; width: wide.cell; horizontalAlignment: Text.AlignHCenter; text: index + 1; mono: true; size: 11.5; muted: true; HoverHandler { id: o } ToolTip.text: modelData; ToolTip.visible: o.hovered; ToolTip.delay: 300 } }
                Repeater {
                    model: threads.d.rows
                    Item {
                        id: line
                        required property var modelData
                        required property int index
                        y: 44 + index * 54; width: wide.contentWidth; height: 54
                        Rectangle { visible: line.modelData.to > line.modelData.from; x: (line.modelData.from + 0.5) * wide.cell; width: (line.modelData.to - line.modelData.from) * wide.cell; height: 2.5; anchors.verticalCenter: parent.verticalCenter; color: Ink.ink(theme, line.modelData.color) }
                        Repeater {
                            model: line.modelData.cells
                            AbstractButton {
                                id: cell
                                required property var modelData
                                required property int index
                                x: index * wide.cell; width: wide.cell; height: 54
                                hoverEnabled: true
                                Accessible.name: line.modelData.name + ", " + books.say("chapterN", { n: index + 1 }) + (modelData.n ? ", " + books.count("scenesN", modelData.n) : "")
                                onClicked: threads.at(cell, line.modelData, index)
                                background: Item { Rectangle { visible: cell.visualFocus; anchors.centerIn: parent; width: 32; height: 32; radius: 16; color: "transparent"; border.width: 2; border.color: theme.c.saffron } }
                                contentItem: Item {
                                    Rectangle {
                                        anchors.centerIn: parent
                                        readonly property bool on: cell.modelData.n > 0
                                        width: on ? cell.modelData.n > 1 ? 24 : 17 : 13; height: on ? 17 : 13; radius: height / 2
                                        color: on ? cell.modelData.wrote ? Ink.ink(theme, line.modelData.color) : theme.c.card : cell.hovered && !plan.ro ? theme.c.hover : theme.c.card
                                        visible: on || cell.hovered || cell.visualFocus
                                        border.width: 2; border.color: on ? Ink.ink(theme, line.modelData.color) : theme.c.line
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Item {
                id: names
                width: Math.min(220, Math.max(110, parent.width * 0.24)); height: parent.height
                Repeater { model: threads.d.rows; AbstractButton { id: who; required property var modelData; required property int index; x: 12; y: 44 + index * 54; width: names.width - 18; height: 54; hoverEnabled: true; Accessible.name: modelData.name; onClicked: book.fiche(modelData.key); contentItem: Say { leftPadding: 8; text: who.modelData.name; size: 14.5; font.weight: Font.Bold; font.underline: who.hovered; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter } background: Rectangle { visible: who.visualFocus; radius: 6; color: "transparent"; border.width: 2; border.color: theme.c.saffron } } }
            }
        }
        Say { visible: threads.d.rows.length > 0; width: Math.min(680, parent.width); text: threads.d.said; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.25 }
    }
    // the scenes of this chapter where it moves on
    function at(item, row, chapter) {
        const list = books.crossing(chapter, row.key)
        if (plan.ro) { if (list.length) plan.pick(list[0].key); return }
        if (!list.length) { win.toast.show(books.t.chapterEmpty); return }
        chooser.show(item, [{ head: d.chapters[chapter] }].concat(list.map(s => ({ text: s.title, checked: s.on, run: () => books.flip(s.key, row.key) })), [{ line: true }, { icon: "edit", text: books.t.openText, run: () => book.go("write", (list.find(s => s.on) || list[0]).key, { at: "start" }) }]))
    }
}
