// Link a task to a mail, a note, a file, an event…, or to a card of the Kanban. d: {key, kind, title, hint, icon} or {key, card: true}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    readonly property bool cards: !!d.card
    title: cards ? app.words.cardLink : d.title || ""
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function ask() { if (cards) tasks.act("findCards", [d.key, s.text]); else tasks.act("findLinks", [d.key, d.kind, s.text]) }
    onOpened: { ask(); s.field.forceActiveFocus() }
    Connections {
        target: tasks
        function onAnswered(name, a) {
            if (name === "cards" && w.cards && a.q === s.text.trim()) {
                const out = []
                a.groups.forEach(g => { if (g.title) out.push({ head: g.title }); g.rows.forEach(r => out.push(r)) })
                s.say_ = a.say || ""; s.rows = out; wait.visible = false
            } else if (name === "links" && !w.cards && a.kind === w.d.kind && a.q === s.text.trim()) {
                s.say_ = a.say || ""; s.rows = (a.rows || []).map(r => Object.assign({ icon: w.d.icon }, r)); wait.visible = false
            }
        }
    }
    Timer { id: soon; interval: 220; onTriggered: w.ask() }
    SearchList { id: s; Layout.fillWidth: true; hint: w.cards ? app.words.cardFind : w.d.hint || ""; onTyped: soon.restart(); onTaken: x => { w.close(); if (w.cards) tasks.act("takeCard", [w.d.key, x]); else tasks.act("addLink", [w.d.key, x.url, x.title]) } }
    Thinking { id: wait; Layout.fillWidth: true; text: app.words.loading }
    Say { visible: w.cards; Layout.fillWidth: true; text: app.words.cardLead; wrapMode: Text.Wrap; font.pixelSize: 13; color: theme.c.muted }
    footer: w.cards ? [cardBtn, filler] : []
    OButton { id: cardBtn; visible: w.cards; iconName: "kanban"; text: app.words.toKanban; onClicked: { w.close(); tasks.act("toCard", [w.d.key]) } }
    Item { id: filler; Layout.fillWidth: true }
}
