// Writing with Ornis, above the text of the composer (as nextcloud/apps/inbox/js/inbox-write.js). The person always sends;
// Ornis only prepares:
// - a reply prefilled from what it read, its points changed one by one, in paragraphs or as a list;
// - three ways to speak: « Dire à Ornis » (an idea, Ornis writes), « Dicter » (one's own words, in the text), « Modifier à
//   la voix » (what to change in the selection); each can become the other afterwards;
// - every rewriting of what is written is reviewed (OrnisReview); the message cannot leave meanwhile;
// - the tone, chosen by who reads, adapted on demand only.
// When Ornis does not answer: why, « Réessayer », the offers at the limit; what was said or typed stays there.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: writer
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    // the composer's
    property var editor                  // RichEditor
    property var review                  // OrnisReview, over the editor
    property string context              // the message answered, if any
    property var from: ({})              // its identity {name, email, box}
    property var to: []                  // addresses
    property var cc: []
    property string mailSubject
    property bool signed                 // a signature follows the text: the draft ends on the closing line
    property string toneChoice: "auto"

    readonly property string box: from.box || "orneos"
    readonly property var toPeople: { mail.current; return to.map(OrnisMail.person) }
    readonly property var ccPeople: { mail.current; return cc.map(OrnisMail.person) }
    readonly property var tone: { OrnisMail.aids; return OrnisMail.pick(box, toPeople, ccPeople, toneChoice) }
    readonly property string toneNow: OrnisMail.toneMark(tone)
    property string toneUsed             // "" : nothing written by Ornis yet
    readonly property bool toneMoved: toneUsed !== "" && toneUsed !== toneNow && !reviewing && OrnisMail.aid("tone")

    property bool prefilled              // « Brouillon prérempli, pas encore envoyé »
    property var reading: null           // the reading answered: its points can be changed
    property var picks: []
    property var asRead: null            // that reading as it came: its first and last lines follow the tone
    property string laid                 // the text as it was last put here: the same still, nobody has touched it
    property bool listed               // in a list, else in paragraphs
    property string mode                 // one thing at a time: "", tell, voice, wait, fail
    property int request: 0
    property int job: 0                  // what comes back for an older one is dropped
    property string waitText
    property var problem: null
    property var again: null
    property var said: null              // {text, how: "words" | "ornis"}: each can become the other
    property string note                 // something small, said for a moment
    property bool undoable               // the note offers « Annuler »
    readonly property bool reviewing: !!review && review.open

    signal wrote(int start, int end)     // new text there (shown for a moment)

    implicitHeight: visible ? band.implicitHeight + 16 : 0
    visible: prefilled || !!reading || mode !== "" || note !== ""

    // ---- the text ----
    function doc() { return editor.area.textDocument }
    function own() { return rich.markdown(doc()) }
    property bool caretOwn: false        // the person put the caret there: dictation goes to it
    property bool placing                // the caret moves by itself
    function put(md) {
        placing = true
        const at = Array.from(rich.writeMarkdown(doc(), md))
        caretOwn = false
        editor.area.cursorPosition = rich.spot(doc())
        placing = false
        laid = own()
        if (at.length) wrote(at[0], at[1])
    }
    // the card was learnt, or corrected, the signature taken off or another sender chosen, once the draft was there: how it begins, ends and is signed follows, as long as
    // nobody has written in it (after that, « Adapter le ton »)
    function redress() {
        if (!asRead || !reading || reviewing || mode === "wait" || own() !== laid) return
        const next = rules.dressReading(asRead, tone, me())
        if (next.greeting === reading.greeting && next.closing === reading.closing && signLaid === under) return
        reading = next; signLaid = under
        put(whole())
    }
    property string signLaid
    readonly property string under: [signed, sign, firstName()].join("|")        // under the closing: their name, the signature of the sender chosen
    onToneNowChanged: Qt.callLater(redress)
    onUnderChanged: Qt.callLater(redress)
    function meName() { return from.name || "" }
    function firstName() { return rules.names(meName(), from.email).name || meName() }
    function me() { return { label: meName(), email: from.email } }
    readonly property string sign: OrnisMail.aid("tone") ? tone.sign : ""      // the name put above the signature, when the person does so
    function dressed(md) { return rules.dressed(md, tone, me()) }
    function tones() { return OrnisMail.toneLines(tone) }

    // ---- a new message in the composer ----
    function close() {
        stop()
        prefilled = false; reading = null; asRead = null; laid = ""; picks = []; listed = false; said = null; toneUsed = ""; toneChoice = "auto"; caretOwn = false
        hush()
        if (review) review.drop()
    }
    // prepared: {ornis: {reading, picks, tone}, tell: {voice}} (Reader.answer)
    function prepare(prepared) {
        const o = prepared.ornis
        if (o) {
            prefilled = true
            asRead = o.reading; signLaid = under
            reading = rules.dressReading(o.reading, tone, me()); picks = Array.from(o.picks); listed = false
            toneUsed = o.tone || ""
            put(whole())
        }
        if (prepared.tell) tell({ voice: prepared.tell.voice })
    }
    function learn() { OrnisMail.prepare(box, toPeople, ccPeople, null) }
    Timer { id: settle; interval: 1500; onTriggered: if (writer.to.length) writer.learn() }
    onToChanged: settle.restart()        // addresses are being typed: learnt once they are settled
    onCcChanged: settle.restart()
    onBoxChanged: settle.restart()

    // ---- one thing at a time ----
    function stop() {
        ++job
        OrnisMail.cancel(request); request = 0
        voice.stop()
        mode = ""; problem = null; again = null; stopKeeps = ""
    }
    // Échap: what is open here closes; → false when nothing was
    function leave() {
        if (voice.mine) voice.giveUp()
        else if (mode === "wait") halt()
        else if (mode !== "") { stop(); editor.area.forceActiveFocus() }
        else if (reviewing) review.insist()
        else return false
        return true
    }
    readonly property bool typing: idea.activeFocus
    function compose_() { compose(idea.text) }
    function hush() { note = ""; undoable = false; noteTimer.stop() }
    function tellSmall(text, undo) { note = text; undoable = !!undo; noteTimer.interval = undo ? 7000 : 3000; noteTimer.restart() }
    Timer { id: noteTimer; onTriggered: writer.hush() }
    function busyReview() { if (reviewing) { tellSmall(OrnisMail.t("reviewFirst")); review.insist() } return reviewing }
    function wait_(text) { stop(); hush(); waitText = text || OrnisMail.t("ornisWriting"); mode = "wait"; return job }
    function fail(e, retry) { request = 0; problem = e; again = retry; mode = "fail" }
    // a rewriting is reviewed; in an empty message, it is the text itself
    function giveOut(md, label) {
        toneUsed = toneNow
        if (!own()) { prefilled = true; put(md) } else propose(md, label)
    }
    function propose(md, label, nothing) {
        if (!review.propose(own(), md, label)) tellSmall(OrnisMail.t(nothing || "reviewNothing"))
    }
    Connections {
        target: writer.review
        function onSettled(md) {
            if (md !== null) { writer.put(md); writer.tellSmall(OrnisMail.t("reviewDone"), true) }
            writer.editor.area.forceActiveFocus()
        }
    }

    // ---- the points of the message answered ----
    function piece(i, k, asList) { return rules.canon(rules.piece(reading, i, k, { layout: asList ? "list" : "text", lang: plume.lang })) }
    function whole() { return rules.compose(reading, picks, { layout: listed ? "list" : "text", lang: plume.lang, name: firstName(), signed: signed, sign: sign }) }
    // the sentence of a point is replaced where it is; corrected by hand since, the change is reviewed instead
    function swap(md, before, after) {
        const i = before ? md.indexOf(before) : -1
        return i < 0 ? null : rules.canon(md.slice(0, i) + after + md.slice(i + before.length))
    }
    function change(i, k) {
        const was = piece(i, picks[i], listed), next = piece(i, k, listed), md = own(), gap = listed ? "\n" : "\n\n"
        let out = null
        if (was && next) out = swap(md, was, next)
        else if (was) out = swap(md, was, "")
        else if (next) {
            // back in the message: after the point before it, else before the first one after it, else before the closing
            for (let a = i - 1; a >= 0 && out === null; --a) { const p = piece(a, picks[a], listed); if (p) out = swap(md, p, p + gap + next) }
            for (let b = i + 1; b < picks.length && out === null; ++b) { const p = piece(b, picks[b], listed); if (p) out = swap(md, p, next + gap + p) }
            const end = reading.closing ? md.lastIndexOf(reading.closing) : -1
            if (out === null && end > 0) out = rules.canon(md.slice(0, end) + next + "\n\n" + md.slice(end))
            if (out === null) out = rules.canon(md + "\n\n" + next)
        }
        const now = picks.slice()
        now[i] = k
        picks = now
        if (out !== null) put(out)
        else if (was || next) propose(whole())
    }
    function layOut(asList) {
        if (listed === asList) return
        let md = own(), lost = false
        picks.forEach((k, i) => {
            const was = piece(i, k, listed)
            if (!was) return
            const x = swap(md, was, "\n\n" + piece(i, k, asList) + "\n\n")
            if (x === null) lost = true
            else md = x
        })
        listed = asList
        if (lost) propose(whole())
        else put(md)
    }

    // ---- « Dire à Ornis »: the idea, typed or spoken → the message ----
    function tell(o) {
        if (busyReview()) return
        stop(); hush()
        mode = "tell"
        idea.text = o && o.text || ""
        problem = o && o.problem || null
        if (o && o.voice) speakIdea()
        else idea.textArea.forceActiveFocus()
    }
    function speakIdea() {
        voice.listen(OrnisMail.t("tellVoice"), text => { idea.text = (idea.text.trim() + " " + text).trim(); compose(idea.text) },
                     () => idea.textArea.forceActiveFocus())
    }
    // the answer to a mail written from what was said; what cannot be written stays there to say again
    function compose(text) {
        text = String(text).trim()
        if (!text) { idea.textArea.forceActiveFocus(); return }
        const now = own(), mine = wait_()
        request = OrnisMail.ask(rules.draftPrompt({
            said: text, context: context, current: now, tone: tones(), from: meName() || from.email, to: toPeople.map(OrnisMail.who).join(", "),
            subject: mailSubject, signed: signed, name: firstName(), sign: sign }), 90, answer => {
            if (mine !== job) return
            const out = dressed(rules.unsigned(rules.clean(answer)))
            if (!out) throw { kind: "unclear" }
            stop()
            said = now ? null : { text: text, how: "ornis" }
            giveOut(out)
        }, e => { if (mine === job) tell({ text: text, problem: e }) })      // what was said stays there
    }
    // « Relancer »: a message nobody answered, asked again in the tone used with them; `text`: what was sent
    function follow(text) {
        if (busyReview()) return
        const mine = wait_()
        request = OrnisMail.ask(rules.followPrompt({ tone: tones(), from: meName() || from.email, to: toPeople.map(OrnisMail.who).join(", "),
                                                     subject: mailSubject, text: text, signed: signed, name: firstName(), sign: sign }), 90, answer => {
            if (mine !== job) return
            const out = dressed(rules.unsigned(rules.clean(answer)))
            if (!out) throw { kind: "unclear" }
            stop()
            giveOut(out)
        }, e => { if (mine === job) fail(e, () => follow(text)) })
    }

    // ---- « Dicter »: one's own words, where the caret is ----
    function dictate() {
        if (busyReview()) return
        const at = caretOwn ? editor.area.cursorPosition : -1
        stop(); hush()
        mode = "voice"
        voice.listen(OrnisMail.t("dictateVoice"), text => {
            const end = words => {
                stop()
                const put = rich.say(doc(), at >= 0 ? Math.min(at, editor.area.length) : rich.spot(doc()), rules.plain(words))
                editor.area.forceActiveFocus()
                editor.area.cursorPosition = put.at
                caretOwn = true
                said = { text: put.words, how: "words" }
            }
            // the hesitations go; any doubt, any failure: the words exactly as heard
            if (text.split(/\s+/).length < 6) { end(text); return }
            const mine = wait_(OrnisMail.t("voiceClean"))
            stopKeeps = text
            request = OrnisMail.ask(rules.rewritePrompt({ mode: "clean", text: text }), 15, answer => {
                if (mine !== job) return
                stopKeeps = ""
                const clean = rules.tidy(rules.clean(answer))
                end(clean && rules.sameWords(text, clean) ? clean : text)
            }, () => { if (mine === job) { stopKeeps = ""; end(text) } })
            keepWords = end
        }, () => { stop(); editor.area.forceActiveFocus() })
    }
    property string stopKeeps            // « Arrêter » while the punctuation is put: the words as heard stay
    property var keepWords: null
    function halt() {
        const words = stopKeeps
        stopKeeps = ""
        if (words && keepWords) keepWords(words)
        else stop()
    }

    // ---- a rewriting: of the selection, or of the whole message ----
    // the selection asked about, kept through a menu, a dialog or the voice: {start, end} or null
    function selection() {
        const a = editor.area
        return a.selectionEnd > a.selectionStart ? { start: a.selectionStart, end: a.selectionEnd } : null
    }
    // o: {mode, lang, instruction, label, sel}
    function rewrite(o) {
        if (busyReview()) return
        const base = o.sel ? rich.selected(doc(), o.sel.start, o.sel.end) : { md: own() }
        const passage = o.sel ? base.passage : base.md
        if (o.sel && !passage) { tellSmall(OrnisMail.t("selectOwn")); return }
        if (!passage) { tellSmall(OrnisMail.t("ornisNothingToRewrite")); return }
        const mine = wait_(o.mode === "proofread" ? OrnisMail.t("ornisProofreading") : "")
        request = OrnisMail.ask(rules.rewritePrompt({
            mode: o.mode, instruction: o.instruction, lang: o.lang, text: passage, whole: o.sel ? base.md : "", tone: tones(),
            to: o.mode === "tone" ? toPeople.map(a => a.label).join(", ") : "" }), 90, answer => {
            if (mine !== job) return
            const out = rules.marks(rules.tidy(rules.unsigned(rules.clean(answer))), passage)
            if (!out) throw { kind: "unclear" }
            let next = o.mode === "tone" && !o.sel ? dressed(out) : out
            if (o.sel) {
                // written on meanwhile: the passage where it is now
                next = own() === base.md ? base.before + out + base.after : swap(own(), rules.canon(passage), out)
                if (next === null) throw { kind: "unclear" }
            }
            stop()
            toneUsed = toneNow
            propose(next, o.label, o.mode === "proofread" ? "proofreadNothing" : "")
        }, e => { if (mine === job) fail(e, () => rewrite(Object.assign({}, o, { sel: o.sel && own() === base.md ? o.sel : null }))) })
    }
    function byVoice(sel) {
        if (busyReview()) return
        stop(); hush()
        mode = "voice"
        voice.listen(OrnisMail.t("changeVoice"), text => rewrite({ mode: "custom", instruction: text, sel: sel, label: OrnisMail.quoted(text.slice(0, 60)) }),
                     () => { stop(); editor.area.forceActiveFocus() })
    }
    // « Garder mes mots » / « Laisser Ornis rédiger »
    function turnSaid() {
        const was = said
        said = null
        if (!was || busyReview()) return
        if (was.how === "ornis") { propose(was.text, OrnisMail.t("saidKeep")); return }
        const passage = rules.canon(was.text), now = own(), label = OrnisMail.t("saidWrite")
        if (now.indexOf(passage) < 0) { rewrite({ mode: "custom", instruction: "Write the dictated parts properly, as this person would in an email.", label: label }); return }
        const mine = wait_()
        const go = () => {
            request = OrnisMail.ask(rules.rewritePrompt({ mode: "custom", instruction: "This passage was dictated. Write it properly, as this person would in an email.",
                                                          text: passage, whole: now, tone: tones() }), 90, answer => {
                if (mine !== job) return
                const out = rules.marks(rules.tidy(rules.unsigned(rules.clean(answer))), passage), next = out ? swap(own(), passage, out) : null
                if (next === null) throw { kind: "unclear" }
                stop()
                propose(next, label)
            }, e => { if (mine === job) fail(e, () => { said = was; turnSaid() }) })
        }
        go()
    }
    Component.onDestruction: stop()

    ColumnLayout {
        id: band
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: 8 }
        spacing: 10

        RowLayout {
            visible: writer.prefilled
            Layout.fillWidth: true
            spacing: 8
            Icon { name: "edit"; size: 16; color: writer.c.accent; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2 }
            Text {
                objectName: "prefilledNote"
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: OrnisMail.t("prefilled")
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                color: writer.c.accent
            }
        }
        Flow {
            id: points
            objectName: "ornisPoints"
            visible: !!writer.reading && writer.reading.points.length > 0 && !writer.reviewing
            Layout.fillWidth: true
            spacing: 14
            Repeater {
                model: points.visible ? writer.reading.points : []
                Row {
                    id: point
                    required property var modelData
                    required property int index
                    spacing: 8
                    Text { id: name; textFormat: Text.PlainText; height: 32; verticalAlignment: Text.AlignVCenter; text: point.modelData.label; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: writer.c.muted }
                    Segments {
                        label: point.modelData.label
                        maximum: points.width - name.width - 8
                        choices: point.modelData.options.map(o => ({ text: o.label, tip: writer.rules.plain(o.text) }))
                        current: writer.picks[point.index] === undefined || writer.picks[point.index] === null ? -1 : writer.picks[point.index]
                        onChosen: k => writer.change(point.index, k === current ? null : k)
                    }
                }
            }
            Segments {
                visible: !!writer.reading && writer.reading.points.length > 1
                label: OrnisMail.t("layout")
                choices: [{ icon: "note", tip: OrnisMail.t("layoutText") }, { icon: "listBullet", tip: OrnisMail.t("layoutList") }]
                current: writer.listed ? 1 : 0
                onChosen: i => writer.layOut(i === 1)
            }
        }

        // « Dire à Ornis »
        RowLayout {
            visible: writer.mode === "tell" && !voice.mine
            Layout.fillWidth: true
            spacing: 8
            Icon { name: "ornis"; size: 20; color: writer.c.accent; Layout.alignment: Qt.AlignTop; Layout.topMargin: 10 }
            OTextArea {
                id: idea
                objectName: "ornisIdea"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(44, Math.min(120, textArea.implicitHeight))
                padding: 10
                placeholderText: OrnisMail.t("tellPh")
                // Maj+Entrée: a new line; Échap: Composer
                Keys.onPressed: event => {
                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { event.accepted = true; writer.compose(idea.text) }
                }
            }
            OButton { visible: mailornis.voice.available; Layout.alignment: Qt.AlignTop; Layout.topMargin: 5; kind: "quiet"; implicitWidth: 34; iconName: "mic"; tip: OrnisMail.t("dictate"); onClicked: writer.speakIdea() }
            OButton { Layout.alignment: Qt.AlignTop; Layout.topMargin: 5; kind: "primary"; text: OrnisMail.t("ornisGo"); enabled: idea.text.trim() !== ""; onClicked: writer.compose(idea.text) }
            OButton { Layout.alignment: Qt.AlignTop; Layout.topMargin: 5; kind: "quiet"; implicitWidth: 34; iconName: "close"; iconSize: 12; tip: OrnisMail.t("close"); onClicked: writer.stop() }
        }
        OrnisVoice { id: voice; objectName: "ornisVoice"; names: writer.toPeople.concat(writer.ccPeople).map(p => writer.rules.labelOf(p.label, p.email)).concat([writer.meName()]).filter(n => n); Layout.fillWidth: true }
        RowLayout {
            visible: writer.mode === "wait"
            Layout.fillWidth: true
            spacing: 8
            OrnisThinking { text: writer.waitText }
            Item { Layout.fillWidth: true }
            OButton { height_: 30; text: OrnisMail.t("stop"); onClicked: writer.halt() }
        }
        OrnisProblem {
            objectName: "ornisProblem"
            Layout.fillWidth: true
            problem: writer.problem
            onRetry: { const f = writer.again; if (f) f(); else writer.compose(idea.text) }
            onClosed: { writer.problem = null; if (writer.mode === "fail") writer.stop() }
        }
        RowLayout {
            visible: writer.note !== ""
            Layout.fillWidth: true
            spacing: 8
            Icon { name: writer.undoable ? "check" : "info"; size: 16; color: writer.undoable ? writer.c.okInk : writer.c.muted }
            Text {
                objectName: "ornisSmall"
                textFormat: Text.PlainText
                text: writer.note
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: writer.c.text
                Accessible.role: Accessible.AlertMessage
                Accessible.name: text
            }
            OButton { visible: writer.undoable; height_: 28; text: OrnisMail.t("undo"); onClicked: { writer.hush(); writer.editor.area.undo() } }
        }
    }
}
