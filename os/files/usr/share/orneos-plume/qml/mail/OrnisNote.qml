// A passage of the message and what can be done with it: a date to the agenda (am I free then?), something to do, an
// amount to pay, a document asked for (found in the Drive). Beside the message, tied to its margin, or a card under it.
import QtQuick
import QtQuick.Layouts
import "../components"

FocusScope {
    id: note
    readonly property var c: theme.c
    property var fact: ({})              // {type, title, quote, start, end, place, amount, query}
    property bool card                   // under the message: a card of its own
    property bool lit                    // the mouse is on its passage
    property var files: null             // of the Drive; null: not looked for yet, or no answer
    readonly property bool hovered: hover.hovered
    readonly property string type: fact.type || ""
    readonly property string free: { agenda.revision; return type === "event" && (fact.start || "").length > 10 ? mailornis.moment(fact.start, fact.end || "") : "" }
    signal plan()
    signal task()
    signal attach(var files)             // [] : to look for in the Drive

    implicitHeight: box.implicitHeight + (card ? 24 : 0)
    Accessible.role: Accessible.Grouping
    Accessible.name: fact.title || ""

    Component.onCompleted: if (type === "file") OrnisMail.wait(mailornis.findFiles(String(fact.query).split(/\s+/)), found => { if (note) note.files = found }, () => {})

    Rectangle {
        anchors.fill: parent
        visible: note.card
        radius: 10
        color: note.lit || hover.hovered ? Qt.tint(note.c.card, Qt.alpha(note.c.saffron, 0.07)) : note.c.card
        border.width: 1; border.color: note.lit || hover.hovered ? note.c.saffron : note.c.line
        Behavior on border.color { ColorAnimation { duration: 140 } }
    }
    // the stroke that ties it to the margin
    Rectangle { visible: !note.card; x: -18; y: 9; width: 14; height: 2; color: note.c.saffron }
    HoverHandler { id: hover }

    ColumnLayout {
        id: box
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: note.card ? parent.bottom : undefined; margins: note.card ? 12 : 0 }
        spacing: 3
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: note.fact.title || ""
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
            color: note.lit ? note.c.accent : note.c.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: note.type === "event" ? OrnisMail.dateText(note.fact.start) + (note.fact.place ? " · " + note.fact.place : "")
                : note.type === "task" ? (note.fact.start ? OrnisMail.t("noteDue", { d: OrnisMail.dateText(note.fact.start) }) : OrnisMail.t("noteTask"))
                : note.type === "payment" ? [OrnisMail.whole(note.fact.amount), note.fact.start ? OrnisMail.t("noteDue", { d: OrnisMail.dateText(note.fact.start) }) : ""].filter(x => x).join(" · ")
                : !note.files ? OrnisMail.t("noteFile") : note.files.length ? OrnisMail.t("noteFileFound", { f: note.files[0].name }) : OrnisMail.t("noteFileNone")
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 13
            color: note.c.muted
        }
        RowLayout {
            visible: note.free !== ""
            Layout.fillWidth: true
            spacing: 5
            Icon { name: note.free === "busy" ? "warning" : "check"; size: 14; color: note.free === "busy" ? note.c.saffronInk : note.c.okInk }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: OrnisMail.t(note.free === "busy" ? "noteBusy" : "noteFree")
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                color: note.free === "busy" ? note.c.saffronInk : note.c.okInk
            }
        }
        Item { Layout.fillHeight: true }
        OButton {
            Layout.topMargin: 5
            Layout.maximumWidth: box.width
            focus: true
            height_: 30; iconSize: 15
            iconName: note.type === "event" ? "calendar" : note.type === "file" ? "clip" : "checklist"
            text: OrnisMail.t(note.type === "event" ? "noteEvent" : note.type === "task" ? "createTask" : note.type === "payment" ? "notePay" : "noteAttach")
            onClicked: note.type === "event" ? note.plan() : note.type === "file" ? note.attach(note.files || []) : note.task()
        }
    }
}
