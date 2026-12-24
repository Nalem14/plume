// Small proposals while one writes (aid « check »; js/inbox-hints.js in the browser), one line above « Envoyer », one at a
// time, never in the way: a reply that is not in the language of the message answered, a draft prefilled in a language one
// does not read, a better time to send to somebody one writes to for work. Nothing is asked to Ornis before a click; what
// was refused is remembered on this computer. Rules: gap, foreign, moment (mail-ornis-core.js).
import QtQuick
import QtQuick.Layouts
import "../components"

Item {
    id: hint
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    // the composer's
    property var writer
    property var editor
    property var to: []                  // addresses
    property bool writing                // a message is being written
    property bool busy                   // something else is said there (OrnisProof), or changes to review
    property bool reply                  // it answers a message
    property string theirs               // its words
    property string from                 // who wrote it
    property bool timed                  // a time is already chosen
    onToChanged: look()
    signal sendAt(real at)

    property var now_: null              // {kind: gap | read | time, key, …}: what is shown
    property bool noGap
    property bool noRead
    property bool noTime
    property int request: 0
    property bool reading
    property string read_                // the draft in one's own language
    property var problem: null
    readonly property bool on: OrnisMail.aid("check")
    visible: !!now_ && !busy
    implicitHeight: visible ? card.implicitHeight + 8 : 0

    function reset() { away(); noGap = false; noRead = false; noTime = false }
    function away() { now_ = null; OrnisMail.cancel(request); request = 0; reading = false; read_ = ""; problem = null }
    function first(email) { const p = OrnisMail.person(email); return rules.names(p.label, p.email).name || p.label }
    function list(name) { try { return JSON.parse(mailornis.remembered(name) || "[]") } catch (e) { return [] } }

    // ---- the language written and the one of the message answered, when they differ: {own, theirs} ----
    function gapMark(g) { return rules.mark(from.toLowerCase() + " " + g.theirs) }
    function gap() {
        if (!on || noGap || !reply || !theirs || !from || OrnisMail.mine(from)) return null
        const g = rules.gap(rules.plain(writer.own()), theirs)
        return g && list("nogap").indexOf(gapMark(g)) < 0 ? g : null
    }
    function gapText(g) { return OrnisMail.t("gapText", { a: OrnisMail.langName(g.own), b: OrnisMail.langName(g.theirs), s: first(from) }) }
    function translate(g) { writer.rewrite({ mode: "translate", lang: g.theirs, label: OrnisMail.t("ornisTranslateTo", { l: OrnisMail.langName(g.theirs) }) }) }
    // a draft one cannot read, in one's own language, under the line: to know what will be sent
    function readIt() {
        const text = writer.own()
        OrnisMail.cancel(request)
        reading = true; read_ = ""; problem = null
        request = OrnisMail.ask(rules.rewritePrompt({ mode: "translate", lang: plume.lang, text: text }), 90, answer => {
            const md = rules.marks(rules.tidy(rules.clean(answer)), text)
            if (!md) throw { kind: "unclear" }
            request = 0; reading = false
            read_ = rules.html(md)
        }, e => { request = 0; reading = false; problem = e })
    }

    // ---- the right time ----
    function moment() {
        if (noTime || timed || !to.length || (parseInt(mailornis.remembered("notime")) || 0) >= 3 || rules.plain(writer.own()).trim().length < 10) return null
        const all = to.map(OrnisMail.person), o = { now: new Date(), to: all, cards: OrnisMail.aid("tone") ? OrnisMail.cards(writer.box) : {}, heard: [], live: false }
        if (!rules.moment(o)) return null
        const heard = OrnisMail.plain(mailornis.around.exchanges(all[0].email, 10)).filter(m => !m.sent).map(m => m.at)
        return rules.moment(Object.assign(o, { heard: all.length === 1 ? heard : [], live: heard.some(x => Date.now() / 1000 - x < 7200) }))
    }
    function whenText(at) {
        const loc = Qt.locale(plume.locale), now = new Date(), tm = loc.toString(at, "HH:mm")
        const days = Math.round((new Date(at.getFullYear(), at.getMonth(), at.getDate()) - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000)
        return days <= 0 ? OrnisMail.t("ornisAt", { t: tm }) : days === 1 ? OrnisMail.t("ornisTomorrow", { t: tm }) : days < 7 ? OrnisMail.t("ornisWeekday", { d: loc.toString(at, "dddd"), t: tm })
             : OrnisMail.t("ornisDate", { date: loc.toString(at, plume.lang === "de" ? "dd.MM." : "dd/MM"), t: tm })
    }
    function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1) }

    // ---- the line ----
    function look() { if (on && writing) looking.restart(); else away() }
    Timer { id: looking; interval: 700; onTriggered: hint.draw() }
    Timer { interval: 60000; repeat: true; running: hint.writing && hint.on; onTriggered: hint.look() }       // the evening comes while one writes
    onBusyChanged: look()
    onOnChanged: look()
    onWritingChanged: if (!writing) away()
    function draw() {
        if (!on || !writing || busy) return
        const g = gap(), k = !g && writer.prefilled && !noRead ? rules.foreign(rules.plain(writer.own()), plume.lang, OrnisMail.reads) : "", m = g || k ? null : moment()
        const next = g ? { kind: "gap", key: "gap" + g.own + g.theirs, gap: g, icon: "globe", text: gapText(g), label: OrnisMail.t("gapDo") }
                   : k ? { kind: "read", key: "read" + k, icon: "globe", text: OrnisMail.t("gapRead", { l: OrnisMail.langName(k) }), label: OrnisMail.t("gapReadDo", { l: OrnisMail.langName(plume.lang) }) }
                   : m ? { kind: "time", key: "time" + m.at.getTime() + m.habit + m.why, icon: "clock", at: Math.floor(m.at.getTime() / 1000), label: cap(OrnisMail.t("momSend", { d: whenText(m.at) })),
                           text: (m.why === "night" ? OrnisMail.t("momNight", { t: Qt.locale(plume.locale).toString(new Date(), "HH:mm") }) : OrnisMail.t(m.why === "weekend" ? "momWeekend" : "momHoliday"))
                                 + " " + (m.habit ? OrnisMail.t(m.habit === "morning" ? "momMorning" : "momAfternoon", { s: first(to[0]) }) : OrnisMail.t("momPro")) } : null
        if (next && now_ && next.key === now_.key) return
        away()
        now_ = next
    }
    function act() {
        const x = now_
        if (x.kind === "read") { readIt(); return }
        away()
        if (x.kind === "gap") translate(x.gap)
        else sendAt(x.at)
    }
    function refuse() {
        const x = now_
        if (x.kind === "gap") { noGap = true; mailornis.remember("nogap", JSON.stringify(list("nogap").concat([gapMark(x.gap)]).slice(-200))) }
        else if (x.kind === "read") noRead = true
        else { noTime = true; mailornis.remember("notime", String((parseInt(mailornis.remembered("notime")) || 0) + 1)) }
        away()
        look()
    }

    Rectangle {
        id: card
        objectName: "ornisHint"
        width: parent.width
        implicitHeight: col.implicitHeight + 12
        radius: 8
        color: hint.c.tint
        Accessible.role: Accessible.Grouping
        Accessible.name: said.text
        ColumnLayout {
            id: col
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12; rightMargin: 6 }
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Icon { name: hint.now_ ? hint.now_.icon : "globe"; size: 17; color: hint.c.accent }
                Text { id: said; objectName: "hintText"; textFormat: Text.PlainText; Layout.fillWidth: true; text: hint.now_ ? hint.now_.text : ""; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: hint.c.text }
                OButton { objectName: "hintDo"; visible: !hint.read_ && !hint.reading; height_: 30; text: hint.now_ ? hint.now_.label : ""; onClicked: hint.act() }
                OButton { objectName: "hintClose"; height_: 30; implicitWidth: 30; kind: "quiet"; iconName: "close"; iconSize: 11; tip: OrnisMail.t("close"); onClicked: hint.refuse() }
            }
            OrnisThinking { visible: hint.reading; text: OrnisMail.t("langWait") }
            OrnisProblem { Layout.fillWidth: true; Layout.rightMargin: 6; problem: hint.problem; closable: false; onRetry: hint.readIt() }
            Flickable {
                visible: hint.read_ !== ""
                Layout.fillWidth: true
                Layout.leftMargin: 25; Layout.bottomMargin: 4
                Layout.preferredHeight: Math.min(contentHeight, 150)
                contentHeight: draft.implicitHeight
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                TextEdit {
                    id: draft
                    objectName: "hintRead"
                    width: parent.width - 8
                    readOnly: true; selectByMouse: true
                    textFormat: TextEdit.RichText
                    text: hint.read_
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: hint.c.text; selectionColor: hint.c.accentLine; selectedTextColor: hint.c.text
                }
            }
        }
    }
    Component.onDestruction: OrnisMail.cancel(request)
}
