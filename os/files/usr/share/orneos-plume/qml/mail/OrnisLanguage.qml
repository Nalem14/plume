// A message in a language one does not read (aid « read »; js/inbox-watch.js › language in the browser): said above its
// text, translated in its place on a click, the original one click away. « Je lis cette langue »: never proposed again for
// it (mailornis.langs, the same in the browser). An opened message has this bar; in a conversation each message of the
// page has its own, drawn there by Reader from the same states.
import QtQuick
import QtQuick.Layouts
import "../components"

Rectangle {
    id: bar
    objectName: "ornisLanguage"
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    property var message: ({})
    property bool possible
    property var states: ({})            // by number: {lang, text, mid, state: "" | wait | done | ko, shown, why}
    property int revision: 0
    property string about
    readonly property bool thread: !!message.members
    // a copy: the same object again would say nothing to what is drawn from it
    readonly property var one: { revision; const s = thread ? null : states[message.messageId]; return s ? Object.assign({}, s) : null }
    signal drawRequested(int messageId)  // its text in the page follows: put(id) says what
    signal said(string text, var undo)

    visible: !!one
    implicitHeight: visible ? (one.state === "ko" ? problem.implicitHeight : row.implicitHeight + 14) : 0
    radius: 8
    color: one && one.state === "ko" ? "transparent" : one && one.shown ? c.tint : c.bg
    border.width: one && (one.shown || one.state === "ko") ? 0 : 1
    border.color: c.line
    Accessible.role: Accessible.Grouping

    function look() {
        const key = possible && OrnisMail.aid("read") ? message.messageId + "|" + message.mid + "|" + (thread ? message.members.length : 1) + "|" + OrnisMail.reads.join() : ""
        if (key === about) return
        about = key
        const old = states, next = {}
        if (key)
            for (const x of thread ? Array.from(message.members) : [{ id: message.messageId, mid: OrnisMail.bare(message.mid), text: message.words || "", mine: false }]) {
                const lang = x.mine || x.sealed ? "" : rules.foreign(x.text, plume.lang, OrnisMail.reads)
                if (lang) next[x.id] = old[x.id] && old[x.id].mid === x.mid ? old[x.id]
                                     // translated a moment ago: shown so again
                                     : { lang: lang, text: x.text, mid: x.mid, state: "", shown: !!OrnisMail.translations[plume.lang + x.mid], why: null, request: 0 }
            }
        for (const id in old) {
            if (next[id]) continue
            OrnisMail.cancel(old[id].request)
            if (old[id].shown) { old[id].shown = false; states = next; drawRequested(id) }
        }
        states = next
        revision++
        for (const id in next) drawRequested(id)
    }
    function set(id, more) { if (!states[id]) return; Object.assign(states[id], more); revision++; drawRequested(id) }
    function translated(id) { const s = states[id]; return s && s.shown ? OrnisMail.translations[plume.lang + s.mid] : "" }
    function translate(id) {
        const s = states[id]
        if (!s || s.state === "wait") return
        const key = plume.lang + s.mid
        if (OrnisMail.translations[key]) { set(id, { state: "done", shown: true }); return }
        set(id, { state: "wait", why: null })
        s.request = OrnisMail.ask(rules.rewritePrompt({ mode: "translate", lang: plume.lang, text: s.text }), 90, answer => {
            const md = rules.marks(rules.tidy(rules.clean(answer)), s.text)
            if (!md) throw { kind: "unclear" }
            OrnisMail.translations[key] = md
            s.request = 0
            set(id, { state: "done", shown: true })
        }, e => { s.request = 0; set(id, { state: "ko", why: e }) })
    }
    function original(id) { set(id, { state: "", shown: false }) }
    function halt(id) { const s = states[id]; if (s) { OrnisMail.cancel(s.request); s.request = 0; set(id, { state: "" }) } }
    function readIt(id) {
        const s = states[id]
        if (!s) return
        OrnisMail.readsLang(s.lang, true)
        said(OrnisMail.t("langKept", { l: OrnisMail.langName(s.lang) }), () => OrnisMail.readsLang(s.lang, false))
    }
    // what its bar says, in words (the page draws the same)
    function words(s) { return s.state === "wait" ? OrnisMail.t("langWait") : s.state === "ko" ? OrnisMail.why(s.why) : OrnisMail.t(s.shown ? "langDone" : "langIn", { l: OrnisMail.langName(s.lang) }) }
    function cut(s) { return s.text.length > rules.LIMIT }
    Connections { target: OrnisMail; function onAidsChanged() { bar.look() } function onReadsChanged() { bar.look() } }
    Component.onDestruction: { for (const id in states) OrnisMail.cancel(states[id].request) }

    OrnisProblem { id: problem; width: parent.width; problem: bar.one && bar.one.state === "ko" ? bar.one.why : null; onRetry: bar.translate(bar.message.messageId); onClosed: bar.original(bar.message.messageId) }
    RowLayout {
        id: row
        visible: !!bar.one && bar.one.state !== "ko"
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12; rightMargin: 6 }
        spacing: 9
        OrnisThinking { visible: !!bar.one && bar.one.state === "wait"; Layout.fillWidth: true; text: OrnisMail.t("langWait") }
        Icon { visible: !!bar.one && bar.one.state !== "wait"; name: bar.one && bar.one.shown ? "ornis" : "globe"; size: 17; color: bar.one && bar.one.shown ? bar.c.accent : bar.c.muted }
        Text {
            objectName: "langText"
            visible: !!bar.one && bar.one.state !== "wait"
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: bar.one ? bar.words(bar.one) : ""
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: bar.c.text
        }
        OButton { objectName: "langStop"; visible: !!bar.one && bar.one.state === "wait"; height_: 30; kind: "quiet"; text: OrnisMail.t("stop"); onClicked: bar.halt(bar.message.messageId) }
        OButton { objectName: "langDo"; visible: !!bar.one && bar.one.state !== "wait" && !bar.one.shown; height_: 30; iconName: "ornis"; iconSize: 15; text: OrnisMail.t("ornisTranslate"); onClicked: bar.translate(bar.message.messageId) }
        OButton { objectName: "langBack"; visible: !!bar.one && bar.one.shown; height_: 30; text: OrnisMail.t("langOriginal"); onClicked: bar.original(bar.message.messageId) }
        OButton {
            id: more
            objectName: "langMore"
            visible: !!bar.one && bar.one.state !== "wait"
            height_: 30; implicitWidth: 30; kind: "quiet"; iconName: "more"; iconSize: 15
            tip: OrnisMail.t("more")
            onClicked: menu.open()
            OMenu { id: menu; y: more.height + 4; x: more.width - width; OMenuItem { text: OrnisMail.t("langIread"); iconName: "check"; onTriggered: bar.readIt(bar.message.messageId) } }
        }
    }
}
