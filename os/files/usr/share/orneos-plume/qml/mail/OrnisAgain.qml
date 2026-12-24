// A text sent for the third time could be a template (aid « check »; js/inbox-hints.js in the browser): proposed once the
// message has really left. The texts sent are not kept, only marks of their sentences, on this computer. Rules: prints, again.
import QtQuick

QtObject {
    id: again
    readonly property var rules: OrnisMail.rules
    property var last: []
    signal offered(string text, string yes, var run, string no, var refuse)
    signal templateRequested(string name, var fields)

    // what the person wrote (Markdown), its subject
    function sent(md, subject) { if (OrnisMail.aid("check") && rules.prints(md).length) { last = last.concat([{ md: md, subject: subject }]); left.restart() } }
    // cancelled: it was not sent
    property Connections mails: Connections { target: mail; function onSendCancelled() { again.last = again.last.slice(0, -1) } }
    // the few seconds that allow cancelling it
    property Timer left: Timer { interval: 7000; onTriggered: { const all = again.last; again.last = []; all.forEach(again.look) } }
    function kept() { try { return JSON.parse(mailornis.remembered("again") || "null") } catch (e) { return null } }
    function no(prints) { mailornis.remember("again", JSON.stringify(rules.noAgain(kept(), prints))) }
    function look(x) {
        const prints = rules.prints(x.md), r = rules.again(kept(), prints, new Date())
        mailornis.remember("again", JSON.stringify(r.kept))
        if (!r.times || r.times % rules.AGAIN) return
        // there is one already
        if (OrnisMail.plain(mail.templates).some(b => rules.alike(rules.prints(b.text || String(b.html || "").replace(/<br[^>]*>|<\/(p|div|li)>/gi, "\n").replace(/<[^>]+>/g, "")), prints))) { no(prints); return }
        const text = rules.template(x.md)
        offered(OrnisMail.n("againText", r.times), OrnisMail.t("againDo"),
                () => { no(prints); templateRequested(x.subject.replace(/^((re|aw|fwd?|tr|wg)\s*:\s*)+/i, "").slice(0, 120), { subject: "", html: rules.html(text), body: rules.plain(text) }) },
                OrnisMail.t("againNo"), () => no(prints))
    }
}
