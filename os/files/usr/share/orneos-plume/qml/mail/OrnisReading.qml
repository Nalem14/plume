// The opened message read by Ornis (as nextcloud/apps/inbox/js/inbox-read.js): one sentence on what is expected, the
// passages that call for something, the answers to prefill. One request by message, kept for the session. By itself only
// with the aid « read », on a message a person wrote to me, after a moment on it; on demand otherwise (run). What fails by
// itself stays silent (the limit: said once, small); what was asked for says why. No screen here: Reader shows `got`.
import QtQuick

Item {
    id: read
    property var message: ({})
    property var got: null               // {reading, tone, asked}
    property bool working                // asked for: shown as being read
    property var problem: null
    property var limit: null             // met by the aid itself, once
    property string shown                // what `got` is about
    property int request: 0
    readonly property var r: got ? got.reading : null
    readonly property var facts: r ? r.facts : []
    readonly property bool answers: !!r && r.expects && r.points.length > 0 && (got.asked || OrnisMail.aid("reply"))
    readonly property var presets: !answers ? [] : r.presets.length ? r.presets
                                   : [{ label: OrnisMail.t("prefillYes"), picks: r.points.map(() => 0) }]
    readonly property var from: person(message.from || {})
    // the others who would get « Répondre à tous »
    readonly property var others: {
        const seen = {}, sender = String(from.email).toLowerCase()
        return Array.from(message.to || []).concat(Array.from(message.cc || [])).filter(a => {
            const k = String(a.email || "").toLowerCase()
            if (!k || k === sender || seen[k] || OrnisMail.mine(k)) return false
            seen[k] = true
            return true
        })
    }
    // an answer as it will open: the greeting and the closing the person corrected since
    function words(picks) {
        const tone = OrnisMail.aid("tone") ? OrnisMail.pick(message.box || "orneos", [from], [], "auto") : null
        return OrnisMail.rules.compose(OrnisMail.rules.dressReading(r, tone), picks, {})
    }
    // the first name in the answers (« À Hugo »): what the person calls them, else theirs
    readonly property string called: {
        OrnisMail.toneRevision
        const card = OrnisMail.aid("tone") ? OrnisMail.cards(message.box || "orneos")[OrnisMail.rules.toneKey([from.email])] : null
        return OrnisMail.rules.toneNames(card, from).name || from.label
    }
    readonly property bool possible: !!message.messageId && !message.loading && !message.partial && !message.failed
                                     && ["drafts", "sent", "junk", "trash"].indexOf(message.role) < 0 && !!from.email && !OrnisMail.mine(from.email)
                                     && !/-----BEGIN PGP MESSAGE-----/.test(message.text || "")

    function person(a) { return { label: a.name || a.email || "", email: a.email || "" } }
    // written by someone, to me, not long ago
    function personal() {
        const u = message.unsubscribe || {}
        return possible && !OrnisMail.rules.machine(from.email) && !OrnisMail.neverRead([from.email]) && !u.https && !u.mailto && !message.calendar
            && Date.now() - new Date(message.date || 0) < 45 * 86400000
    }
    // the last messages of a conversation, the oldest cut first when it is too long
    function threadPart() {
        const parts = String(message.threadText || "").split("\n\n-----\n\n").slice(-4)
        while (parts.length > 1 && parts.join("\n\n-----\n\n").length > OrnisMail.rules.LIMIT) parts.shift()
        return parts.join("\n\n-----\n\n")
    }
    // by the content, not the number: the cache gives the number of a deleted message to another
    function key() { return plume.lang + ":" + Qt.md5((message.subject || "") + "\n" + (message.date || "") + "\n" + (message.threadText || message.text || "")) }

    function reset() {
        OrnisMail.cancel(request)
        later.stop()
        request = 0; got = null; working = false; problem = null; limit = null; shown = ""
    }
    // the message changed: what is known of it, or the aid in a moment
    function look() {
        if (!possible) { if (!message.loading) reset(); return }
        const k = key()
        if (k === shown) return
        reset()
        shown = k
        const known = OrnisMail.readings[k]
        if (known) { got = OrnisMail.aid("read") ? known : null; return }
        if (OrnisMail.aid("read") && mailornis.ready && personal()) later.restart()
    }
    // one stays on it: going through the list asks nothing
    Timer { id: later; interval: 700; onTriggered: if (!read.request && !read.got) read.start(false) }

    // « Lire avec Ornis »
    function run() {
        if (working || !possible) return
        later.stop()
        shown = key()
        const known = OrnisMail.readings[shown]
        if (known) { got = Object.assign({}, known, { asked: true }); return }
        OrnisMail.cancel(request)
        start(true)
    }
    function start(asked) {
        const text = String(message.text || "") + (message.inviteText ? "\n\n" + message.inviteText : "")
        problem = null
        if (text.trim().length < (asked ? 2 : 30)) { if (asked) problem = { kind: "empty", when: "" }; return }
        working = asked
        const thread = (message.count || 1) > 1 && !!message.threadText, about = shown
        const wants = OrnisMail.rules.wantsTime(text)
        const slots = wants ? Array.from(agenda.freeSlots(30, 3)).map(x => x.label) : []
        const box = message.box || "orneos", to = [from]
        const tone = OrnisMail.aid("tone") ? OrnisMail.pick(box, to, [], "auto") : null
        const me = OrnisMail.identity(box)
        const prompt = OrnisMail.rules.readPrompt({
            from: OrnisMail.who(from), date: Qt.locale(plume.locale).toString(new Date(message.date || Date.now()), Locale.LongFormat), subject: message.subject || "",
            text: thread ? threadPart() : text, thread: thread, uiLang: plume.lang, me: me.email ? OrnisMail.who({ label: me.name, email: me.email }) : "",
            now: new Date(), tone: tone ? OrnisMail.toneLines(tone) : "", slots: slots })
        request = OrnisMail.ask(prompt, asked ? 90 : 45, answer => {
            const reading = OrnisMail.rules.parseReading(OrnisMail.rules.clean(answer), text)
            if (!reading) throw { kind: "unclear" }
            request = 0; working = false
            const out = { reading: reading, tone: OrnisMail.toneMark(tone) }
            OrnisMail.keepReading(about, out, message.mid)
            got = asked ? Object.assign({ asked: true }, out) : out
        }, e => {
            request = 0; working = false
            if (asked) problem = e
            else if (e.kind === "quota" && !OrnisMail.limitTold) { OrnisMail.limitTold = true; limit = e }
        })
    }
    Connections {
        target: OrnisMail
        // an aid ticked or not, in the settings or the first window: the message on screen follows
        function onAidsChanged() { if (!OrnisMail.aid("read") && read.got && !read.got.asked) read.got = null; if (OrnisMail.aid("read") && !read.got) { read.shown = ""; read.look() } }
    }
    // « Préparer ma réponse » from the top of the inbox: read now; ready() once there is something to choose, or not
    property bool wanted
    signal ready()
    function prepare() {
        if (!possible || got && (got.asked || answers)) { ready(); return }
        wanted = true
        run()
    }
    onGotChanged: if (got && wanted) { wanted = false; Qt.callLater(ready) }       // once what follows from it is known
    onShownChanged: if (shown === "") wanted = false
    Component.onDestruction: OrnisMail.cancel(request)
}
