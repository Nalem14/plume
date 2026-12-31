// Where the book was sent: a card for each publisher, kept as a plain table in a note of the book
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Flickable {
    id: sent
    property var rows: []
    readonly property bool ro: !!books.head.readonly
    readonly property var states: books.press.sentStates()
    contentHeight: body.height + 80; clip: true; boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
    function read() { if (later.running) return; const l = books.press.sendings(); if (JSON.stringify(l) !== JSON.stringify(rows)) rows = l }
    function put(now) { if (now) { later.stop(); books.press.setSendings(rows); read() } else later.restart() }
    function change(i, f, v, now) { rows[i][f] = v; put(now) }
    Timer { id: later; interval: 800; onTriggered: books.press.setSendings(sent.rows) }
    Component.onCompleted: read()
    Component.onDestruction: if (later.running) books.press.setSendings(rows)
    Connections { target: books; function onChanged() { if (!sent.activeFocus && !typing()) sent.read() } function onFlush() { if (later.running) { later.stop(); books.press.setSendings(sent.rows) } } function typing() { const f = sent.Window.activeFocusItem; return !!f && f.cursorPosition !== undefined } }
    function away(i) { const was = rows, who = rows[i].who; rows = was.filter((_, n) => n !== i); put(true); win.toast.show(books.say("sdGone", { n: who }), books.t.undo, () => { sent.rows = was; sent.put(true) }) }
    function add() { book.ask(books.t.sdAdd, "", books.t.sdWho, v => { rows = [{ who: v, when: "", state: "todo", mail: "", back: "", note: "" }].concat(rows); put(true) }) }
    function date(i, f, item) { book.chooseDate(item, rows[i][f] || (f === "back" ? books.press.inTwoMonths() : ""), iso => { if (f === "back") books.press.remind(rows[i].who, iso); change(i, f, iso, true) }) }
    Column {
        id: body
        x: Math.max(18, (sent.width - 760) / 2); y: 26; width: Math.min(760, sent.width - 36); spacing: 14
        RowLayout { width: parent.width; Say { Layout.fillWidth: true; text: books.t.pg_sending; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6 } OButton { visible: !sent.ro && sent.rows.length > 0; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.sdAdd; onClicked: sent.add() } }
        Panel { visible: !sent.rows.length; width: parent.width; title: books.t.sdEmpty; Say { width: parent.width; text: books.t.sdEmpty_s; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.2 } OButton { visible: !sent.ro; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.sdAdd; onClicked: sent.add() } }
        Repeater {
            model: sent.rows
            Panel {
                id: one
                required property var modelData
                required property int index
                width: body.width; gap: 10
                Rectangle { parent: one; x: 0; y: 14; width: 4; height: one.height - 28; radius: 2; color: Ink.ink(theme, ({ todo: "", sent: "klein", again: "safran", no: "prune", yes: "vdg" })[one.modelData.state] || "") }
                RowLayout {
                    width: parent.width; spacing: 10
                    Field { Layout.fillWidth: true; label: books.t.sdWho; compact: true; line: true; size: 17; weight: Font.Bold; value: one.modelData.who; readOnly: sent.ro; onChanged: v => sent.change(one.index, "who", v, false) }
                    OComboBox { Layout.preferredWidth: 150; enabled: !sent.ro; model: sent.states; currentIndex: sent.states.findIndex(s => s.value === one.modelData.state); Accessible.name: books.t.sdState; onActivated: i => { const v = sent.states[i].value; if (v === "sent" && !one.modelData.when) sent.rows[one.index].when = new Date().toISOString().slice(0, 10); sent.change(one.index, "state", v, true) } }
                    OButton { visible: !sent.ro; kind: "quiet"; implicitWidth: 34; height_: 34; iconName: "trash"; iconSize: 15; tip: books.t["delete"]; onClicked: sent.away(one.index) }
                }
                GridLayout {
                    width: parent.width; columns: width > 480 ? 2 : 1; columnSpacing: 22; rowSpacing: 8
                    Column { Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 3; Say { text: books.t.sdWhen; size: 13; font.weight: Font.DemiBold; muted: true } OButton { id: when; enabled: !sent.ro; height_: 32; font.pixelSize: 13; iconName: "calendar"; iconSize: 14; text: one.modelData.whenSaid || books.t.chooseDate; onClicked: sent.date(one.index, "when", when) } }
                    Field { Layout.fillWidth: true; Layout.preferredWidth: 10; label: books.t.sdMail; hint: "manuscrits@…"; line: true; value: one.modelData.mail; readOnly: sent.ro; onChanged: v => sent.change(one.index, "mail", v, false) }
                }
                Field { width: parent.width; label: books.t.sdNote; hint: books.t.sdNotePh; value: one.modelData.note; readOnly: sent.ro; onChanged: v => sent.change(one.index, "note", v, false) }
                Flow { visible: !sent.ro; width: parent.width; spacing: 6; OButton { height_: 32; font.pixelSize: 13; iconName: "mail"; iconSize: 14; text: books.t.sdWrite; onClicked: book.mail(books.press.letterTo(one.modelData.mail)) } OButton { id: back; height_: 32; font.pixelSize: 13; iconName: "bell"; iconSize: 14; text: one.modelData.backSaid || books.t.sdRemind; tip: one.modelData.backSaid ? books.t.sdRemind : ""; onClicked: sent.date(one.index, "back", back) } }
            }
        }
    }
}
