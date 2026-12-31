// A reader invited, or changed: who, what they read and up to where, before when, what they are asked
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: invite
    property var d: ({ what: [], each: {}, end: {} })
    property string due: ""
    property string dueSaid: ""
    property var chapters: []
    property string bad: ""
    property bool busy: false
    title: d.id ? d.name : books.t.rdInvite
    width: Math.min(560, parent ? parent.width - 48 : 560)
    function start(id, draft) {
        const f = books.readers.form(id || 0, draft || "")
        if (f.none) { win.toast.show(f.none); return }
        d = f; bad = ""; busy = false; due = f.due; dueSaid = f.dueSaid || ""
        who.text = f.name; email.text = f.email
        what.currentIndex = Math.max(0, f.what.findIndex(x => x.value === f.chosen))
        each.on = f.each.on; each.text = f.each.text; end.on = f.end.on; end.text = f.end.text; mark.checked = f.mark
        parts(f.upto); open(); Qt.callLater(() => who.forceActiveFocus())
    }
    function parts(was) { chapters = books.readers.upto(d.what[what.currentIndex].value); upto.currentIndex = Math.max(0, chapters.findIndex(x => x.value === was)) }
    function go() {
        if (busy) return
        bad = ""; busy = true
        books.readers.invite({ id: d.id, name: who.text, email: email.text, draft: d.what[what.currentIndex].value, upto: chapters[upto.currentIndex].value, due: due, each: each.on ? each.text : "", end: end.on ? end.text : "", mark: mark.checked })
    }
    Connections { target: books.readers; enabled: invite.visible; function onRefused(why) { invite.busy = false; invite.bad = why; if (!who.text.trim()) who.forceActiveFocus() } function onReady(r) { invite.busy = false; invite.close() } }
    OTextField { id: who; objectName: "readerName"; Layout.fillWidth: true; placeholderText: books.t.rdName; Accessible.name: books.t.rdName; maximumLength: 80; iconName: "user"; onTextChanged: invite.bad = ""; onAccepted: email.forceActiveFocus() }
    OTextField { id: email; Layout.fillWidth: true; placeholderText: books.t.rdEmail; Accessible.name: books.t.rdEmail; maximumLength: 190; iconName: "mail"; inputMethodHints: Qt.ImhEmailCharactersOnly; onAccepted: invite.go() }
    Say { visible: text !== ""; Layout.fillWidth: true; text: invite.bad; color: theme.c.danger; size: 13.5; wrapMode: Text.WordWrap }
    component Line: RowLayout { id: line; property string text; property string sub: ""; default property alias field: slot.data; Layout.fillWidth: true; spacing: 14; Column { Layout.fillWidth: true; Say { width: parent.width; text: line.text; size: 14.5; font.weight: Font.DemiBold; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: line.sub; size: 13; muted: true; wrapMode: Text.WordWrap } } Item { id: slot; implicitWidth: childrenRect.width; implicitHeight: childrenRect.height } }
    Line { text: books.t.rdWhat; sub: invite.d.what.length && what.currentIndex >= 0 && invite.d.what[what.currentIndex] && !invite.d.what[what.currentIndex].value ? books.t.rdToday_s : ""; OComboBox { id: what; width: 230; model: invite.d.what; Accessible.name: books.t.rdWhat; onActivated: invite.parts(0) } }
    Line { text: books.t.rdUpto; OComboBox { id: upto; width: 230; model: invite.chapters; Accessible.name: books.t.rdUpto } }
    Line { text: books.t.rdDue; sub: books.t.rdDue_s; Row { spacing: 4; OButton { id: when; iconName: "calendar"; iconSize: 15; text: invite.dueSaid; tip: text ? "" : books.t.chooseDate; onClicked: book.chooseDate(when, invite.due, iso => { invite.due = iso; invite.dueSaid = books.readers.daySaid(iso) }) } OButton { visible: invite.due !== ""; kind: "quiet"; implicitWidth: 34; iconName: "close"; iconSize: 12; tip: books.t.remove; onClicked: { invite.due = ""; invite.dueSaid = "" } } } }
    component Question: ColumnLayout {
        id: q
        property string label
        property alias on: on_.checked
        property alias text: words.text
        Layout.fillWidth: true; spacing: 6
        Line { text: q.label; OSwitch { id: on_; Accessible.name: q.label } }
        OTextArea { id: words; visible: on_.checked; Layout.fillWidth: true; Layout.preferredHeight: Math.max(44, implicitHeight); padding: 10; font.pixelSize: 14; Accessible.name: q.label }
    }
    Question { id: each; label: books.t.rdEach }
    Question { id: end; label: books.t.rdEnd }
    Line { text: books.t.rdMark; sub: books.t.rdMark_s; OSwitch { id: mark; Accessible.name: books.t.rdMark } }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: invite.close() }, OButton { kind: "primary"; text: invite.busy ? books.t.rdMaking : invite.d.id ? books.t.save : books.t.rdGo; enabled: !invite.busy; onClicked: invite.go() }]
}
