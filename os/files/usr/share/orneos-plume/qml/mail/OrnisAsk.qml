// A question to one's own messages (« Combien coûtait le premier devis de l'Atelier Lys ? »; js/inbox-ask.js in the
// browser): from the stars beside the search, or by typing the question there. Ornis says what to look for, the messages
// are found on this computer and by the server of every mailbox (never the junk, the bin, the drafts), Ornis answers from
// the likeliest ones, always with those it rests on; without one it says so. On demand only: no aid to turn on. Left out:
// the encrypted ones, and those of someone excluded. Nothing is kept of the question nor of the answer.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../contacts"

ODialog {
    id: ask
    objectName: "ornisAsk"
    readonly property var rules: OrnisMail.rules
    property int turn: 0                 // what comes back for an older question is dropped
    property int request: 0
    property string step                 // "", wait, answer, none
    property string waiting
    property string answer
    property var sources: []             // {m, quote}
    property var problem: null
    signal openRequested(var message, string quote)
    title: OrnisMail.t("askTitle")
    tint: theme.c.famCommunicate
    width: Math.min(640, parent ? parent.width - 32 : 640)

    function show(typed) {
        halt()
        step = ""; field.text = typed || ""
        open()
        field.forceActiveFocus()
        if (typed && rules.isQuestion(typed)) go()
    }
    function halt() { ++turn; OrnisMail.cancel(request); request = 0; voice.stop(); problem = null; answer = ""; sources = [] }
    onClosed: { halt(); step = "" }
    function wait(text) { waiting = text; step = "wait" }
    function go() {
        const q = field.text.trim()
        if (q.length < 3) { field.forceActiveFocus(); return }
        halt()
        const mine = turn, now = new Date()
        const lost = e => { if (mine !== turn) return; request = 0; step = ""; problem = e }
        const alive = run => value => { if (mine === turn) run(value) }
        const nothing = near => { sources = near.slice(0, 3).map(m => ({ m: m, quote: "" })); step = "none" }
        const read = (hits, plan) => {
            if (!hits.length) { nothing([]); return }
            wait(OrnisMail.n("askReading", hits.length))
            request = OrnisMail.wait(OrnisWaiting.kept.readTexts(hits.map(x => x.id)), alive(texts => {
                const messages = hits.filter(x => !(texts[String(x.id)] || {}).sealed).map(x => Object.assign({}, x, { text: ((texts[String(x.id)] || {}).text || x.preview),
                                             date: Qt.locale(plume.locale).toString(new Date(x.at * 1000), Locale.LongFormat) })).filter(x => x.text || x.subject)
                if (!messages.length) { nothing([]); return }
                const d = { uiLang: plume.lang, now: now, question: q, words: plan.words.concat(plan.who || []), messages: messages }
                request = OrnisMail.ask(rules.answerPrompt(d), 90, alive(raw => {
                    const a = rules.parseAnswer(rules.clean(raw), d)
                    if (!a) throw { kind: "unclear" }
                    request = 0
                    if (!a.text) { nothing(messages); return }
                    answer = a.text
                    sources = a.sources.map(x => ({ m: messages[x.at], quote: x.quote }))
                    step = "answer"
                }), lost)
            }), lost)
        }
        const find = (plan, done) => { request = OrnisMail.wait(mailornis.watch.find(plan), alive(found => done(rules.rank(found.filter(x => !OrnisMail.neverRead(x.emails)), plan, q))), lost) }
        wait(OrnisMail.t("askLooking"))
        request = OrnisMail.ask(rules.searchPrompt({ now: now, question: q }), 60, alive(raw => {
            const plan = rules.parseSearch(rules.clean(raw), q)
            find(plan, hits => {
                // nothing with what Ornis chose: the words of the question themselves
                const own = rules.parseSearch("", q)
                if (hits.length || JSON.stringify(own.words) === JSON.stringify(plan.words)) read(hits, plan)
                else find(own, more => read(more, own))
            })
        }), lost)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        OTextField {
            id: field
            objectName: "askField"
            Layout.fillWidth: true
            maximumLength: 400
            placeholderText: OrnisMail.t("askPh")
            Accessible.name: OrnisMail.t("askTitle")
            onAccepted: ask.go()
        }
        OButton {
            objectName: "askVoice"
            visible: mailornis.voice.available
            height_: 38; implicitWidth: 38; iconName: "mic"; tip: OrnisMail.t("dictate")
            onClicked: { ask.halt(); ask.step = ""; voice.listen(OrnisMail.t("askVoice"), said => { field.text = said; ask.go() }, () => field.forceActiveFocus()) }
        }
        OButton { objectName: "askGo"; kind: "primary"; height_: 38; iconName: "ornis"; text: OrnisMail.t("ornisAskGo"); onClicked: ask.go() }
    }
    OrnisVoice { id: voice; Layout.fillWidth: true }
    Text {
        visible: ask.step === "" && !ask.problem && !voice.visible
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: OrnisMail.t("askHello")
        wrapMode: Text.Wrap
        lineHeight: 1.2
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    RowLayout {
        visible: ask.step === "wait"
        Layout.fillWidth: true
        spacing: 8
        OrnisThinking { Layout.fillWidth: true; text: ask.waiting }
        OButton { objectName: "askStop"; height_: 30; kind: "quiet"; text: OrnisMail.t("stop"); onClicked: { ask.halt(); ask.step = ""; field.forceActiveFocus() } }
    }
    OrnisProblem { Layout.fillWidth: true; problem: ask.problem; closable: false; onRetry: ask.go() }
    Rectangle {
        visible: ask.step === "answer"
        Layout.fillWidth: true
        implicitHeight: said.implicitHeight + 28
        radius: 12
        color: theme.c.tint
        Icon { x: 14; y: 15; name: "ornis"; size: 18; color: theme.c.accent }
        TextEdit {
            id: said
            objectName: "askAnswer"
            x: 42; y: 14; width: parent.width - 56
            readOnly: true; selectByMouse: true
            textFormat: TextEdit.RichText
            text: OrnisMail.richBold(ask.answer)
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 16
            color: theme.c.text; selectionColor: theme.c.accentLine; selectedTextColor: theme.c.text
            Accessible.role: Accessible.StaticText
            Accessible.name: ask.rules.plain(ask.answer)
        }
    }
    RowLayout {
        visible: ask.step === "none"
        Layout.fillWidth: true
        spacing: 10
        Icon { name: "search"; size: 18; color: theme.c.muted; Layout.alignment: Qt.AlignTop }
        Text { objectName: "askNone"; textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t(ask.sources.length ? "askUnknown" : "askNothing"); wrapMode: Text.Wrap; lineHeight: 1.2; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text }
    }
    Text {
        visible: ask.sources.length > 0 && ask.step !== "wait"
        textFormat: Text.PlainText
        text: ask.step === "none" ? OrnisMail.t("askNear") : OrnisMail.n("askFrom", ask.sources.length)
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
        color: theme.c.muted
        Accessible.role: Accessible.Heading
    }
    Repeater {
        model: ask.step === "wait" ? [] : ask.sources
        Rectangle {
            id: source
            required property var modelData
            readonly property var m: modelData.m
            readonly property var face: mailornis.around.face(m.label, m.email)
            objectName: "askSource"
            Layout.fillWidth: true
            implicitHeight: row.implicitHeight + 24
            radius: 12
            color: theme.c.bg
            border.width: 1; border.color: theme.c.hairline
            RowLayout {
                id: row
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 11
                Avatar { Layout.alignment: Qt.AlignTop; size: 34; initials: source.face.initials; tint: source.face.tint }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: source.m.subject || OrnisMail.t("noSubject"); elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: theme.c.text }
                        Text { textFormat: Text.PlainText; text: OrnisMail.shortDate(source.m.at); font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                    }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: source.m.sent ? OrnisMail.t("askTo", { s: source.m.label }) : source.m.label; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
                    Text { visible: source.modelData.quote !== ""; textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.quoted(source.modelData.quote); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text }
                    OButton { objectName: "askOpen"; Layout.topMargin: 5; height_: 30; iconName: "mail"; iconSize: 15; text: OrnisMail.t("askOpen"); onClicked: { const x = source.modelData; ask.close(); ask.openRequested(x.m, x.quote) } }
                }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: OrnisMail.t("close"); onClicked: ask.close() }
    ]
}
