// Above a message (aid « read »; js/inbox-watch.js in the browser): bank details that are not the usual ones of this
// sender, compared with their earlier messages and PDF — or with those of someone else under the same name, which is how it
// is most often done. Nothing is asked to Ornis, nothing leaves this computer; what the person confirms is kept as a mark,
// never as an account number (mailornis.ribs). The rules: ibans, billing, ribAlert (mail-ornis-core.js).
import QtQuick
import QtQuick.Layouts
import "../components"

Rectangle {
    id: rib
    objectName: "ornisRib"
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    property var message: ({})
    property bool possible
    property var alert: null             // {iban, usual, times, last, email, other, name, at, box}
    property string about
    property int turn: 0                 // what comes back for an older message is dropped
    readonly property string who: alert ? alert.name || alert.email : ""
    readonly property var lands: alert ? [rules.land(alert.iban, plume.lang), rules.land(alert.usual, plume.lang)] : ["", ""]
    signal openRequested(var message)
    signal said(string text, var undo)

    visible: !!alert
    implicitHeight: visible ? col.implicitHeight + 24 : 0
    radius: 10
    color: c.saffronTint
    Accessible.role: Accessible.AlertMessage
    Accessible.name: title.text + ". " + words.text

    // the messages worth a check: the opened one, in a conversation the last ones that are not mine
    function targets() {
        const m = message
        const all = m.members ? Array.from(m.members).filter(x => !x.mine && !x.sealed && (x.id === m.messageId || !x.seen)).reverse().slice(0, 3)
                              : [{ id: m.messageId, mid: OrnisMail.bare(m.mid), at: Math.floor(new Date(m.date || Date.now()).getTime() / 1000), name: (m.from || {}).name || "", email: (m.from || {}).email || "", box: m.box || "orneos" }]
        return all.filter(x => x.email && !OrnisMail.mine(x.email) && !OrnisMail.neverRead([x.email]))
    }
    function look() {
        const key = possible && OrnisMail.aid("read") ? message.messageId + "|" + message.mid : ""
        if (key === about) return
        about = key; alert = null; ++turn; later.stop()
        if (key) later.restart()
    }
    // one stays on it: going through the list reads nothing
    Timer { id: later; interval: 500; onTriggered: rib.check(rib.targets(), rib.turn) }
    function check(list, now) {
        if (now !== turn || !list.length) return
        const x = list[0]
        accountsOf(x, found => {
            if (now !== turn) return
            const next = () => check(list.slice(1), now)
            if (!found.length) { next(); return }
            const email = x.email.toLowerCase()
            const say = (before, other) => {
                const a = rules.ribAlert({ email: email, now: found, before: before, known: OrnisMail.ribs })
                if (!a) return false
                alert = Object.assign(a, { email: email, other: other, name: x.name, at: x.at, box: x.box })
                return true
            }
            history(email, x, before => {
                if (now !== turn) return
                if (before.length) { if (!say(before, "")) next(); return }
                const twins = Array.from(mailornis.watch.twins(x.name, email))
                const twin = () => {
                    const other = twins.shift()
                    if (now !== turn) return
                    if (!other) { next(); return }
                    history(other, x, b => { if (now === turn && !(b.length && say(b, other))) twin() })
                }
                twin()
            })
        })
    }
    // the accounts given in a message and in its PDF, once by message: done([iban])
    function accountsOf(x, done) {
        const key = x.mid || "#" + x.id
        if (OrnisMail.accounts[key]) { done(OrnisMail.accounts[key]); return }
        const end = list => { OrnisMail.accounts[key] = list; done(list) }
        OrnisMail.wait(OrnisWaiting.kept.readTexts([x.id]), texts => {
            const m = texts[String(x.id)]
            if (!m || m.sealed) { done([]); return }
            if (!m.pdfs.length || !rules.billing([x.subject || message.subject || "", m.text].concat(m.pdfs).join("\n"))) { end(rules.ibans(m.text)); return }
            OrnisMail.wait(mailornis.watch.pdfWords(x.id), words => end(rules.ibans(m.text + "\n\n" + words)), () => done(rules.ibans(m.text)))
        }, () => done([]))
    }
    // the accounts of what this address sent before, the documents first; enough to compare: it stops there
    function history(email, x, done) {
        const around = mailornis.around, seen = {}, out = []
        const list = OrnisMail.plain(around.exchanges(email, 10)).filter(m => !m.sent).concat(OrnisMail.plain(around.exchanges(email, 10, true)))
            .filter(m => { if (seen[m.id] || m.id === x.id || m.sealed || m.at >= x.at || m.size > 8 << 20) return false; seen[m.id] = true; return true })
            .sort((a, b) => b.files - a.files || b.at - a.at)
        const next = () => {
            const m = list.shift()
            if (!m || out.length >= 5) { done(out); return }
            accountsOf(m, ibans => { if (ibans.length) out.push({ at: m.at, ibans: ibans, m: m }); next() })
        }
        next()
    }
    function trust() {
        const a = alert, mark = rules.ribMark(a.email, a.iban), key = about
        mailornis.knowRib(mark, a.box, true)
        compare.close()
        alert = null
        said(OrnisMail.t("ribKept", { s: a.name || a.email }), () => { mailornis.knowRib(mark, a.box, false); if (rib.about === key) rib.alert = a })
    }
    Connections { target: OrnisMail; function onAidsChanged() { rib.look() } }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 14; rightMargin: 12; topMargin: 12 }
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            spacing: 11
            Icon { name: "warning"; size: 20; color: rib.c.saffronInk; Layout.alignment: Qt.AlignTop; Layout.topMargin: 1 }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text { id: title; textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("ribTitle"); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Bold; color: rib.c.saffronInk }
                Text {
                    id: words
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: !rib.alert ? "" : [OrnisMail.n("ribText", rib.alert.times, { s: rib.who }), rib.alert.other ? OrnisMail.t("ribOther", { s: rib.alert.other }) : "",
                                             rib.lands[0] && rib.lands[1] && rib.lands[0] !== rib.lands[1] ? OrnisMail.t("ribLand", { a: rib.lands[0], b: rib.lands[1] }) : "", OrnisMail.t("ribAdvice")].filter(x => x).join(" ")
                    wrapMode: Text.Wrap
                    lineHeight: 1.2
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: rib.c.text
                }
            }
        }
        Flow {
            Layout.fillWidth: true
            Layout.leftMargin: 31
            spacing: 6
            OButton { objectName: "ribCompare"; height_: 32; text: OrnisMail.t("ribCompare"); onClicked: compare.open() }
            OButton { objectName: "ribKnown"; height_: 32; kind: "quiet"; text: OrnisMail.t("ribKnown"); onClicked: rib.trust() }
        }
    }

    // four characters at a time, those that differ marked
    component Account: Rectangle {
        id: account
        property string head
        property string iban
        property string other
        property string sub
        property bool odd
        default property alias more: inside.data
        Layout.fillWidth: true
        implicitHeight: inside.implicitHeight + 28
        radius: 12
        color: odd ? theme.c.saffronTint : theme.c.bg
        border.width: 1; border.color: odd ? theme.c.saffron : theme.c.hairline
        ColumnLayout {
            id: inside
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 8
            Text { textFormat: Text.PlainText; text: account.head; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Bold; color: account.odd ? theme.c.saffronInk : theme.c.text }
            Flow {
                Layout.fillWidth: true
                spacing: 4
                Accessible.role: Accessible.StaticText
                Accessible.name: account.iban
                Repeater {
                    model: account.iban ? rib.rules.ibanParts(account.iban, account.other) : []
                    Rectangle {
                        required property var modelData
                        width: part.implicitWidth + 10; height: 28; radius: 6
                        color: modelData.same ? "transparent" : account.odd ? theme.c.saffron : theme.c.accentLine
                        Text { id: part; textFormat: Text.PlainText; anchors.centerIn: parent; text: parent.modelData.text; font.family: "JetBrains Mono"; font.pixelSize: 15; font.weight: parent.modelData.same ? Font.Normal : Font.DemiBold
                               color: !parent.modelData.same && account.odd ? "#0F2440" : theme.c.text }
                    }
                }
            }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: account.sub; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
        }
    }
    ODialog {
        id: compare
        objectName: "ribDialog"
        title: OrnisMail.t("ribCompare")
        tint: theme.c.saffron
        width: Math.min(560, parent ? parent.width - 32 : 560)
        Account {
            odd: true
            head: OrnisMail.t("ribHere"); iban: rib.alert ? rib.alert.iban : ""; other: rib.alert ? rib.alert.usual : ""
            sub: rib.alert ? [rib.lands[0], OrnisMail.shortDate(rib.alert.at)].filter(x => x).join(" · ") : ""
        }
        Account {
            head: OrnisMail.t("ribUsual"); iban: rib.alert ? rib.alert.usual : ""; other: rib.alert ? rib.alert.iban : ""
            sub: rib.alert ? [rib.lands[1], OrnisMail.shortDate(rib.alert.last.at), rib.alert.other].filter(x => x).join(" · ") : ""
            OButton { objectName: "ribOpen"; height_: 32; iconName: "mail"; iconSize: 15; text: OrnisMail.t("ribOpenUsual"); onClicked: { const m = rib.alert.last.m; compare.close(); rib.openRequested(m) } }
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("ribAdvice"); wrapMode: Text.Wrap; lineHeight: 1.2; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.muted }
        footer: [
            OButton { text: OrnisMail.t("ribKnown"); onClicked: rib.trust() },
            Item { Layout.fillWidth: true },
            OButton { kind: "primary"; text: OrnisMail.t("close"); onClicked: compare.close() }
        ]
    }
}
