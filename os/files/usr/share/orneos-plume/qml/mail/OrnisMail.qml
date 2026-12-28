// Ornis in Courrier: what its screens share. The rules and the texts are the browser's (mail-ornis-core.js,
// mail-ornis-text.js, copied by tools/mail-core.py); the network and what is kept are `mailornis` (Python).
// - ask(): one request, its answer or why there is none; cancel() when its screen goes away.
// - the person's tones (nextcloud/apps/inbox/js/inbox-tone.js): learnt from what they sent from a box to someone, the
//   cards of the Orneos box shared with the browser, those of an external box kept on this computer.
// - what Ornis read of a message, for this session.
pragma Singleton
import QtQuick
import "mail-ornis-core.js" as Core
import "mail-ornis-text.js" as Words

QtObject {
    id: o
    readonly property var rules: Core.OrneosMailCore
    function t(key, v) { return Words.t(plume.lang, key, v) }
    function n(key, count, v) { return Words.n(plume.lang, key, count, v) }
    // what Python gives: real arrays and objects (a list from Python has no map() nor filter())
    function plain(v) { return v === undefined || v === null ? v : JSON.parse(JSON.stringify(v)) }

    // ---- the aids: what the person ticked, nothing by itself otherwise ----
    readonly property var aids: rules.parseAids(mailornis.aids) || ({})
    readonly property var aidList: [["read", "eye"], ["reply", "edit"], ["tone", "user"], ["check", "send"], ["inbox", "inbox"], ["notify", "bell"]]
    function aid(k) { return aids[k] === true }
    function setAid(k, on) {
        const next = Object.assign({}, aids)
        next[k] = on
        mailornis.setAids(rules.formatAids(next))
    }

    // people Ornis never reads by itself, « Jamais lus tout seul » (settings, menu of a message), the same in the browser
    readonly property var never: rules.parseNever(mailornis.never)
    function neverRead(emails) { return rules.never(never, emails) }
    function setNever(list) { mailornis.setNever(rules.parseNever(list.join(",")).join(",")) }

    // what the person confirmed, the same in the browser: the languages they read, the accounts they know (marks)
    readonly property var reads: rules.parseLangs(mailornis.langs)
    readonly property var ribs: rules.parseMarks(mailornis.ribs)
    function readsLang(k, on) { mailornis.setLangs(rules.parseLangs(reads.filter(x => x !== k).concat(on ? [k] : []).join(",")).join(",")) }
    function langName(k) { return t("lang_" + k) }

    // ---- asking ----
    property var waiting: ({})
    function wait(id, done, fail) { waiting[id] = { done: done, fail: fail }; return id }
    function take(id, how, value) {
        const w = waiting[id]
        if (!w) return
        delete waiting[id]
        try {
            w[how](value)
        } catch (e) {
            if (e.kind === undefined) console.warn("ornis:", e, e.stack)
            if (how !== "fail") w.fail({ kind: e.kind || "failed", when: "" })
        }
    }
    // done(answer) or fail({kind, when}); → a number for cancel()
    function ask(prompt, seconds, done, fail) { return wait(mailornis.run(rules.SYSTEM, prompt, seconds), done, fail) }
    function cancel(id) {
        if (id && waiting[id]) { delete waiting[id]; mailornis.cancel(id) }
    }
    property Connections answers: Connections {
        target: mailornis
        function onAnswered(id, text) { o.take(id, "done", text) }
        function onStopped(id, why) { o.take(id, "fail", why) }
        function onSamplesRead(id, texts) { o.take(id, "done", Array.from(texts)) }
        function onFilesFound(id, files) { o.take(id, "done", o.plain(files)) }
        function onFetched(id, files, lost) { o.take(id, "done", { files: Array.from(files), lost: Array.from(lost) }) }
        function onTonesChanged() { o.toneRevision++ }
    }
    property Connections watched: Connections {
        target: mailornis.watch
        function onPdfRead(id, text) { o.take(id, "done", text) }
        function onFound(id, list) { o.take(id, "done", o.plain(list)) }
    }
    property Connections found: Connections {
        target: mailornis.around
        function onDocumentsFound(id, list) { o.take(id, "done", o.plain(list)) }
        function onFolderFound(id, path) { o.take(id, "done", path) }
        function onFoldersRead(id, r) { o.take(id, "done", o.plain(r)) }
        function onFiled(id, r) { o.take(id, "done", o.plain(r)) }
        function onMade(id, r) { o.take(id, "done", o.plain(r)) }
    }
    // why there is no answer, in a sentence
    function why(e) {
        switch (e ? e.kind : "") {
        case "quota": return e.when ? t("ornisQuotaUntil", { when: e.when }) : t("ornisQuota")
        case "busy": return t("ornisBusy")
        case "unclear": return t("ornisUnclear")
        case "empty": return t("ornisEmpty")
        case "offline": return t("offlineShort")
        case "slow": return t("ornisSlow")
        case "session": return plume.t.ornis_session
        case "mic": return plume.t.ornis_mic
        case "nomic": return t("micMissing")
        case "silence": return t("micSilence")
        case "long": return t("micLong")
        }
        return t("ornisFailed")
    }

    property var listening: null         // the OrnisVoice that listens: one at a time in Plume

    // ---- people: « Inès Morel <ines@…> » or an address → {label, email}, as the rules want them ----
    function person(text) {
        const m = /^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/.exec(String(text || ""))
        const email = m ? m[2].trim() : String(text || "").trim()
        return { label: rules.labelOf(m && m[1] ? m[1] : knownName(email), email) || email, email: email }
    }
    function knownName(email) {
        const m = mail.current, at = String(email).toLowerCase()
        for (const a of [m.from || {}].concat(Array.from(m.to || []), Array.from(m.cc || [])))
            if (a.name && String(a.email).toLowerCase() === at)
                return a.name
        return people.knownAs(email)
    }
    function who(a) { return a.label && a.label !== a.email ? a.label + " <" + a.email + ">" : a.email }
    function mine(email) {
        const at = String(email || "").toLowerCase()
        return Array.from(mail.account.identities || []).some(i => String(i.email).toLowerCase() === at)
    }
    function identity(box) { return Array.from(mail.account.identities || []).find(i => (i.box || "orneos") === (box || "orneos")) || {} }

    // ---- how the person writes to them ----
    property int toneRevision: 0
    property bool correcting: false      // a card is open (ToneSheet)
    property var few: ({})               // box|key: how many messages there were, not enough (-1: no answer from Ornis)
    property var learning: ({})
    // the person's names, whatever the mailbox; who a card is about (none for the general tone or a group)
    function me() { return Array.from(mail.account.identities || []).map(i => ({ label: i.name || "", email: i.email })) }
    function about(key, label) { return key === "*" || key.indexOf(",") > 0 ? null : { label: label || "", email: key } }
    function cards(box) { toneRevision; return plain(mailornis.tones(box || "orneos")) || {} }
    function now() { return Math.floor(Date.now() / 1000) }
    // reads a few messages sent to `key` (an address, several, "*") and writes the card: done(card), or done(null) with
    // too few of them. o: {wish, label, asked: a click}
    function learn(box, key, o_, done, fail) {
        const at = box + "|" + key, more = o_ || {}
        if (learning[at] && !more.wish) { learning[at].push([done, fail]); return }
        const all = learning[at] = [[done, fail]]
        const end = (i, value) => { if (learning[at] === all) delete learning[at]; all.forEach(x => { if (x[i]) x[i](value) }) }
        wait(mailornis.readSamples(box, key, rules.TONE_MAX_MESSAGES), texts => {
            if (texts.length < rules.TONE_MIN) { few[at] = texts.length; end(0, null); return }
            const old = cards(box)[key]
            ask(rules.tonePrompt({ uiLang: plume.lang, wish: more.wish || (old && old.wish) || "", messages: texts }), more.asked ? 90 : 45, answer => {
                const fresh = rules.parseTone(answer, texts, me(), about(key, more.label || (old && old.label)))
                if (!fresh) throw { kind: "unclear" }
                const card = rules.mergeTone(old, fresh)
                card.at = now(); card.count = texts.length
                card.wish = more.wish || (old && old.wish) || ""
                card.label = more.label || (old && old.label) || ""
                mailornis.setTone(box, key, card)
                end(0, card)
            }, e => end(1, e))
        }, e => end(1, e))
    }
    // before writing to them: what is missing or older than 90 days, one after the other; done(whether something is new)
    function prepare(box, to, cc, done) {
        if (!aid("tone") || !mailornis.ready) return
        const known = cards(box), keys = to.slice(0, 3).map(a => [rules.toneKey([a.email]), a.label === a.email ? "" : a.label])
        const all = rules.toneKey(to.concat(cc).map(a => a.email)), size = all.split(",").length
        // one person: their own card decides, whoever is in copy
        if (to.length > 1 && size <= 6) keys.push([all, ""])
        keys.push(["*", ""])
        keys.splice(0, keys.length, ...keys.filter(k => k[0] === "*" || !neverRead(k[0].split(","))))
        let some = false
        const next = () => {
            const k = keys.shift()
            if (!k) { if (some && done) done(); return }
            if (!rules.toneStale(known[k[0]], now()) || few[box + "|" + k[0]] !== undefined || !mailornis.ready) { next(); return }
            learn(box, k[0], { label: k[1] }, card => { some = some || !!card; next() }, () => { few[box + "|" + k[0]] = -1; next() })
        }
        next()
    }
    // before answers are proposed to someone: how I write to them, learnt now when it never was (else my general tone); an
    // old card serves as it is. Never fails; done() once, after 20 s at most: the learning goes on behind.
    function before(box, who, done) {
        if (!aid("tone")) { done(); return }
        const key = rules.toneKey([who.email])
        const missing = k => !cards(box)[k] && few[box + "|" + k] === undefined && mailornis.ready && (k === "*" || !neverRead([k]))
        const one = (k, label, next) => { if (missing(k)) learn(box, k, { label: label }, next, e => { if (!/^(quota|busy|offline|slow)$/.test(e ? e.kind : "")) few[box + "|" + k] = -1; next() }); else next() }
        let told = false
        const end = () => { if (!told) { told = true; late.destroy(); done() } }
        const late = patience.createObject(o)
        late.triggered.connect(end)
        one(key, rules.labelOf(who.label, who.email), () => { if (cards(box)[key]) end(); else one("*", "", end) })
    }
    property Component patience: Component { Timer { interval: 20000; running: true } }
    // the tone for these recipients; choice: "auto", a key, "*", "neutral"
    function pick(box, to, cc, choice) {
        const all = aid("tone") ? cards(box) : {}
        return rules.pickTone(to, cc, all, all["*"] || null, choice || "auto")
    }
    function toneLines(p) { return rules.toneLines(p) }
    function toneMark(p) { return rules.toneMark(p) }
    function readMark(p) { return p ? rules.readMark(p) : "" }
    function quoted(s) { return rules.quoted(s, plume.lang) }
    function short_(card) { return rules.toneShort(card, plume.lang) }
    // « Votre ton avec Inès : « tu », court. »
    function toneSaid(p) {
        if (p.mode === "neutral") return t("toneNeutral")
        if (!p.card) return t("toneNone")
        const d = short_(p.card)
        const s = p.mode === "person" ? t("toneWith", { n: p.who ? p.who.label : p.card.label || p.key, d: d })
                : p.mode === "group" ? t("toneGroup", { d: d })
                : p.mode === "several" ? t("toneSeveral", { n: p.who.label, d: d }) : t("toneGeneral", { d: d })
        return p.careful ? s + " " + t("toneCareful", { n: p.careful.label }) : s
    }
    // the card says {name}: the person reads and writes the first name itself, « (prénom) » when there is none
    function toneNames(key, label, card) {
        const w = about(key, label), c = w ? rules.toneNames(card, w) : {}
        return [[c.lastname || "(" + t("toneLastName") + ")", "{lastname}"], [c.name || "(" + t("toneFirstName") + ")", "{name}"]]
    }
    function toneShown(v, names) { return names.reduce((s, x) => s.split(x[1]).join(x[0]), String(v || "")) }
    function toneStored(v, names) { return names.reduce((s, x) => s.split(x[0]).join(x[1]), String(v || "")) }

    // ---- what was read, for this session ----
    property bool limitTold: false       // the limit met by an aid that runs by itself: said once
    property var readings: ({})
    property var readingOf: ({})         // Message-ID: the last one of it (« Oui à tout » from the top of the inbox)
    property int readRevision: 0
    property var changesOf: ({})         // by the last message of a conversation: what was new in it, and what Ornis said of it
    property var accounts: ({})          // by message: the bank accounts it gives, never kept further
    property var translations: ({})      // language + Message-ID: the text
    function bare(mid) { return String(mid || "").trim().replace(/^<|>$/g, "") }
    function keepReading(key, value, mid) {
        if (mid) { readingOf[bare(mid).toLowerCase()] = value; readRevision++ }
        readings[key] = value
        const keys = Object.keys(readings)
        keys.slice(0, Math.max(0, keys.length - 60)).forEach(k => { delete readings[k] })
    }

    // « 3 850 € », « 10 h »: never cut at the end of a line
    function whole(s) { return rules.whole(s) }
    function esc(s) { return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    // light Markdown → rich text with its bold only
    function richBold(md) { return rules.runs(whole(md)).map(r => r.bold ? "<b>" + esc(r.text) + "</b>" : esc(r.text)).join("") }
    // ---- the meetings to come, read once in a while (as inbox-person.js › events) ----
    property var coming: null
    property real comingAt: 0
    property int comingOf: -1
    function events() {
        if (!coming || Date.now() - comingAt > 120000 || comingOf !== agenda.revision) {
            coming = plain(mailornis.around.meetings(61)); comingAt = Date.now(); comingOf = agenda.revision
        }
        return coming
    }
    function hour(ms) { return Qt.locale(plume.locale).toString(new Date(ms), "HH:mm") }
    // « Aujourd'hui, 16:00 », « Demain, 9:30 », « Mardi 12 janvier, 10:00 »
    function whenOf(ev) {
        const d = new Date(ev.start), now = new Date()
        const gap = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(now.getFullYear(), now.getMonth(), now.getDate())) / 86400000)
        const day = gap === 0 ? t("dayToday") : gap === 1 ? t("dayTomorrow") : dateText(Qt.formatDate(d, "yyyy-MM-dd"))
        return ev.allDay ? day : day + ", " + hour(ev.start)
    }
    // today: the hour; else the day
    function shortDate(at) {
        const d = new Date(at * 1000), now = new Date(), loc = Qt.locale(plume.locale)
        return d.toDateString() === now.toDateString() ? loc.toString(d, "HH:mm") : loc.toString(d, d.getFullYear() === now.getFullYear() ? "d MMM" : "d MMM yyyy")
    }
    // « 2026-12-29T14:00 » → « Mardi 29 décembre, 14:00 »
    function dateText(v) {
        const d = new Date(v.length === 10 ? v + "T12:00" : v), loc = Qt.locale(plume.locale)
        const day = loc.toString(d, plume.lang === "en" ? "dddd d MMMM" : plume.lang === "de" ? "dddd, d. MMMM" : "dddd d MMMM")
        return day.charAt(0).toUpperCase() + day.slice(1) + (v.length > 10 ? ", " + loc.toString(d, "HH:mm") : "")
    }
}
