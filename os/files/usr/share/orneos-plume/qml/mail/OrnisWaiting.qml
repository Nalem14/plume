// Nothing forgotten (as nextcloud/apps/inbox/js/inbox-board.js): who waits for the person, who has not answered them, what
// is worth knowing now, one line each. Ornis reads several messages in one request, each message once: its line is kept
// (plume_core/mailwaiting.py, shared with the browser), only with the aid « inbox » or « notify », never someone excluded.
// What fails by itself stays silent: the inbox is there as usual. The rules: worth, triage…, board (mail-ornis-core.js).
pragma Singleton
import QtQuick

QtObject {
    id: w
    readonly property var rules: OrnisMail.rules
    readonly property var kept: mailornis.waiting
    readonly property bool on: OrnisMail.aid("inbox")
    property var open: ({ reply: [], wait: [], know: [] })
    property var files: ({})             // the words of a document asked for: what the Drive has
    property int fileRevision: 0
    property var asked: ({})
    property var bulky: ({})
    property bool working
    property bool again
    property int runs: 0                 // in a row: the oldest wait for the next look
    property real held: 0                // nothing asked by itself before then: the last try failed

    // ---- what is shown ----
    onOnChanged: { runs = 0; swept = 0; letterAsked = {}; letterProblem = null; if (on) look(); refresh(); lookMeets() }
    function refresh() { drawing.restart() }
    property Timer drawing: Timer {
        interval: 150
        onTriggered: {
            const next = w.on && mail.state === "ready" ? w.rules.board(OrnisMail.plain(w.kept.open()), new Date()) : { reply: [], wait: [], know: [] }
            // the same lines: the ones on screen stay (their buttons keep the keyboard)
            if (JSON.stringify(next) !== JSON.stringify(w.open)) w.open = next
            const rows = w.on && mail.state === "ready" ? OrnisMail.plain(w.kept.letters(w.rules.LETTERS_DAYS)) : []
            if (JSON.stringify(rows) !== JSON.stringify(w.letterRows)) w.letterRows = rows
        }
    }
    // a line for this folder's mailbox; "" : every one
    function lines(kind, box) { return open[kind].filter(x => !box || x.box === box) }
    // what is still open with someone, on either side
    function about(email) {
        const at = String(email).toLowerCase()
        return on ? open.reply.concat(open.wait, open.know).filter(x => String(x.email).toLowerCase() === at) : []
    }
    // a meeting of the next hours with someone one writes to: from the agenda and the mailboxes, nothing is asked to Ornis
    property var meets: []
    function lookMeets() {
        const off = mailornis.around.putOff()
        const next = !on ? [] : rules.soon(OrnisMail.events(), new Date()).map(ev => {
            const with_ = ev.people.slice(0, 5).filter(p => mailornis.around.exchanges(p.email, 1).length), key = ev.uid + "|" + ev.start
            if (!with_.length || off.indexOf(key) >= 0) return null
            const names = with_.map(p => p.label).join(", ")
            return Object.assign({ kind: "meet", mid: "meet:" + key, key: key, event: ev, people: with_, name: names, at: ev.start / 1000,
                                   line: OrnisMail.t("meetSoon", { s: ev.title || OrnisMail.t("noTitle") }) + (ev.place ? " · " + ev.place : "") }, mailornis.around.face(with_[0].label, with_[0].email))
        }).filter(x => x)
        if (JSON.stringify(next) !== JSON.stringify(meets)) meets = next
    }
    property Timer meeting: Timer { interval: 60000; repeat: true; running: w.on; triggeredOnStart: true; onTriggered: if (Qt.application.state === Qt.ApplicationActive || !w.meets.length) w.lookMeets() }
    property Connections days: Connections { target: agenda; function onChanged() { if (w.on) soonAgain.restart() } }
    property Timer soonAgain: Timer { interval: 400; onTriggered: w.lookMeets() }
    function filesOf(line) {
        fileRevision
        if (!line.file || ["reply", "do"].indexOf(line.kind) < 0) return []
        if (!files[line.file]) {
            files[line.file] = []
            OrnisMail.wait(mailornis.findFiles(line.file.split(/\s+/)), found => { if (found.length) { files[line.file] = found; fileRevision++ } }, () => {})
        }
        return files[line.file]
    }
    function settle(line, done) {
        if (line.kind === "meet") { if (done) { mailornis.around.putOffOne(line.key); lookMeets() } return }
        if (line.kind === "wait") { mail.setFollowUp("<" + line.mid + ">", 0); return }
        const some = {}
        some[line.mid] = { done: done }
        kept.keep(some)
    }

    // ---- the newsletters, one folded row (js/inbox-letters.js): only those not opened yet, one line by sender. What they
    // are is known without Ornis (one can unsubscribe from them); what is new in them is asked when the row is unfolded ----
    property var letterRows: []
    property var letterStay: ({})        // opened from the row: they stay in it for now
    property var letterRare: ({})        // by sender: {count, unseen}, for the one never opened
    property var letterAsked: ({})
    property var letterProblem: null     // the limit, said since the row was unfolded for that; otherwise the subjects are there
    property bool letterWork
    property int swept: 0
    function letters(box) {
        const list = letterRows.filter(x => !box || x.box === box)
            .map(x => ({ email: x.email, name: x.name, at: x.at, seen: x.seen && !letterStay[x.mid], line: x.lang === plume.lang ? x.line : "", id: x.id, row: x }))
        return rules.letters(list, letterRare, new Date())
    }
    function keepLetter(row) { const next = Object.assign({}, letterStay); next[row.mid] = true; letterStay = next }
    function whoIsRare() {
        const next = {}
        OrnisMail.plain(mail.cleanupSenders()).forEach(s => { if (!s.unsubscribed && !s.person) next[s.email] = { count: s.count, unseen: s.unseen } })
        if (JSON.stringify(next) !== JSON.stringify(letterRare)) letterRare = next
    }
    // the row is unfolded: a line for those that have none yet, several in one request, each once
    function readLetters(list) {
        const some = list.filter(x => !x.line && !letterAsked[x.first.row.mid] && !OrnisMail.neverRead([x.email])).slice(0, rules.TRIAGE_MAX)
        if (!some.length || letterWork || !on || !mailornis.ready) return
        letterWork = true
        some.forEach(x => { letterAsked[x.first.row.mid] = true })
        const lost = e => {
            letterWork = false
            some.forEach(x => { delete letterAsked[x.first.row.mid] })
            if (e.kind === "quota") letterProblem = e
        }
        OrnisMail.wait(kept.readTexts(some.map(x => x.first.id)), texts => {
            const items = some.map(x => ({ row: x.first.row, m: texts[String(x.first.id)] })).filter(x => x.m && x.m.text && !x.m.sealed)
                .map(x => ({ row: x.row, from: OrnisMail.who({ label: x.row.name, email: x.row.email }), subject: x.row.subject, text: x.m.text }))
            if (!items.length) { letterWork = false; return }
            OrnisMail.ask(rules.lettersPrompt({ uiLang: plume.lang, items: items }), 45, answer => {
                const got = rules.parseLetters(rules.clean(answer), items), put = {}
                letterWork = false
                if (!got) return
                got.forEach((line, i) => { if (line) put[items[i].row.mid] = Object.assign(none(items[i].row, "letter"), { line: line }) })
                if (Object.keys(put).length) kept.keep(put)
            }, lost)
        }, lost)
    }
    // the letters of the last days older than what is read above: what they are is in the message, a few at each visit
    function sweep() {
        if (swept >= 3 || !on) return
        const some = OrnisMail.plain(kept.candidates(rules.LETTERS_DAYS)).filter(x => !x.sent && !x.seen && !asked[x.mid] && rules.machine(x.email) && !OrnisMail.neverRead([x.email])).slice(0, 8)
        if (!some.length) return
        swept++
        OrnisMail.wait(kept.readTexts(some.map(x => x.id)), texts => {
            const put = {}
            some.forEach(x => { const m = texts[String(x.id)]; if (m) put[x.mid] = none(x, m.bulk && !m.sealed ? "letter" : "none") })
            if (Object.keys(put).length) kept.keep(put)
        }, () => {})
    }

    // ---- what a message wants ----
    // settled without asking: nothing to do with it, or sent out in number
    function none(x, kind) { return { kind: kind || "none", line: "", due: "", file: "", lang: plume.lang, at: x.at, box: x.box } }
    function worth(x) {
        return !!x.mid && !asked[x.mid] && !OrnisMail.neverRead([x.email])
            && (x.sent || rules.worth({ at: x.at, mine: x.mine, machine: rules.machine(x.email), bulk: bulky[x.mid], answered: x.answered, encrypted: false, inbox: true }, OrnisMail.now()))
    }
    // these messages in one request (TRIAGE_MAX at most), those sent out in number settled without asking
    function read(list, seconds, done, fail) {
        list.forEach(x => { asked[x.mid] = true })
        const lost = e => { list.forEach(x => { delete asked[x.mid] }); fail(e) }
        OrnisMail.wait(kept.readTexts(list.map(x => x.id)), texts => {
            const out = {}, items = []
            for (const x of list) {
                const m = texts[String(x.id)]
                if (!m) { delete asked[x.mid]; continue }
                if (!x.sent && m.bulk || m.sealed) { bulky[x.mid] = true; out[x.mid] = none(x, m.sealed ? "none" : "letter") }
                else if (m.text || x.subject) items.push({ line: x, sent: x.sent, from: OrnisMail.who({ label: x.name, email: x.email }), to: OrnisMail.who({ label: x.name, email: x.email }),
                                                           date: Qt.locale(plume.locale).toString(new Date(x.at * 1000), Locale.LongFormat), at: x.at, subject: x.subject, text: m.text })
            }
            if (Object.keys(out).length) kept.keep(out)          // known already, whatever Ornis answers
            if (!items.length) { done(); return }
            OrnisMail.ask(rules.triagePrompt({ uiLang: plume.lang, now: new Date(), items: items }), seconds, answer => {
                const got = rules.parseTriage(rules.clean(answer), items, new Date())
                if (!got) throw { kind: "unclear" }
                const now = {}
                got.forEach((x, i) => { if (x) now[items[i].line.mid] = Object.assign(none(items[i].line), x) })
                kept.keep(now)
                done()
            }, lost)
        }, lost)
    }
    // a little after the list is there: what is new and worth it, the latest first
    function look() { looking.restart() }
    property Timer looking: Timer { interval: 1500; onTriggered: w.consider() }
    function consider() {
        if (!on || !mailornis.ready || mail.state !== "ready" || Date.now() < held || runs >= 4 || Qt.application.state !== Qt.ApplicationActive) return
        if (working) { again = true; return }
        const all = OrnisMail.plain(kept.candidates(rules.TRIAGE_DAYS)).filter(worth)
        const some = all.filter(x => x.sent).slice(0, 2).concat(all.filter(x => !x.sent)).slice(0, rules.TRIAGE_MAX)
        if (!some.length) { sweep(); return }
        working = true
        runs++
        read(some, 45, () => { working = false; if (all.length > some.length || again) { again = false; look() } else sweep() },
             () => { working = false; held = Date.now() + 10 * 60000; sweep() })
    }

    // ---- the notification says what is asked ----
    function notice(request, list) {
        const kind = x => (x.note || {}).kind || "", fresh = list.filter(x => !kind(x) && worth(x))
        const say = () => {
            const now = {}
            OrnisMail.plain(kept.notes(list.map(x => x.mid))).forEach(n => { now[n.mid] = n })
            kept.tell(request, list.filter(x => !(["none", "letter"].indexOf((now[x.mid] || {}).kind) >= 0 && (bulky[x.mid] || rules.machine(x.email))))
                .map(x => ({ mid: x.mid, name: x.name, line: (now[x.mid] || {}).line || x.subject || plume.t.subject_empty })))
        }
        if (fresh.length) read(fresh, 14, say, () => kept.usual(request))
        else say()
    }

    property Connections keeping: Connections {
        target: w.kept
        function onChanged() { w.refresh() }
        function onTextsRead(id, texts) { OrnisMail.take(id, "done", OrnisMail.plain(texts)) }
        function onNoticeWanted(request, list) { w.notice(request, OrnisMail.plain(list)) }
    }
    property Connections mails: Connections {
        target: mail
        function onChanged() { if (w.on) { w.refresh(); w.look() } }
        function onCleanupChanged(sender, state) { if (state === "done") w.whoIsRare() }
    }
    property Connections aids: Connections {
        target: mailornis
        // turned off: what was kept goes away with it
        function onAidsChanged() {
            if (OrnisMail.aid("inbox") || OrnisMail.aid("notify") || mailornis.aids === "ask") return
            w.asked = {}
            if (w.kept.any()) w.kept.forget()
        }
    }
    // back in Plume: what came meanwhile is read, what was settled in the browser is
    property Connections active: Connections {
        target: Qt.application
        function onStateChanged() { if (Qt.application.state === Qt.ApplicationActive && w.on) { w.runs = 0; w.swept = 0; mailornis.loadSoon(); w.look(); w.refresh() } }
    }
    Component.onCompleted: { refresh(); look() }
}
