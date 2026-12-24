// « Préparer » a meeting (as inbox-person.js › prepare): who, when, their documents and the last messages, with what is still
// open between them, said by Ornis in a few lines — asked on that click only, once for a meeting. Each line rests on words
// that are in the messages (mail-ornis-core.js › parsePrep). Opened from the top of the inbox, someone's card, the agenda.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../contacts"

ODialog {
    id: prep
    objectName: "meetingPrep"
    readonly property var around: mailornis.around
    property var event: ({ people: [] })
    property var people_: []
    property var points: null            // null: not known
    property bool working
    property var problem: null
    property var mails: []
    property var docs: []
    property var asked: []               // the messages given to Ornis
    property int request: 0
    property int docsRequest: 0
    property var said: ({})
    readonly property string names: people_.map(p => p.label).join(", ")
    signal messageRequested(var message)
    signal fileRequested(var doc)
    signal noteRequested(string title, string text)
    title: OrnisMail.t("prepTitle")
    tint: theme.c.famCommunicate
    width: Math.min(620, parent ? parent.width - 32 : 620)

    // the event a line or a card is about, among those to come; people: with whom (else those of the event one writes to)
    function show(ev, people) {
        stop()
        const all = Array.from(people && people.length ? people : ev.people || [])
        const known = all.filter(p => around.exchanges(p.email, 1).length)
        event = ev
        people_ = (known.length ? known : all).slice(0, 3).map(p => Object.assign({}, p, around.face(p.label, p.email)))
        points = null; problem = null; docs = []
        const seen = {}, once = m => { if (seen[m.id]) return false; seen[m.id] = true; return true }, late = (a, b) => b.at - a.at
        const last = [].concat(...people_.map(p => OrnisMail.plain(around.exchanges(p.email, 8)).map(m => Object.assign(m, { who: p.label })))).filter(once).sort(late)
        const files = [].concat(...people_.map(p => OrnisMail.plain(around.exchanges(p.email, 3, true)))).sort(late).map(m => m.id)
        mails = last.slice(0, 4)
        if (files.length) docsRequest = OrnisMail.wait(around.documents(files, 5), found => { docs = found }, () => {})
        asked = last.filter(m => !m.sealed).slice(0, 6)
        open()
        if (asked.length) ask()
        else points = []
    }
    function stop() { OrnisMail.cancel(request); OrnisMail.cancel(docsRequest); request = 0; working = false }
    onClosed: stop()
    function ask() {
        const key = [event.uid, event.start, asked[0].mid || asked[0].id, plume.lang].join("|")
        if (said[key]) { points = said[key]; return }
        problem = null; working = true
        const lost = e => { working = false; problem = e }
        request = OrnisMail.wait(OrnisWaiting.kept.readTexts(asked.map(m => m.id)), texts => {
            const read = asked.filter(m => !(texts[String(m.id)] || {}).sealed)
            // not one message could be read again: no network, and nothing of them here
            if (!read.some(m => texts[String(m.id)])) throw { kind: "offline" }
            const d = { uiLang: plume.lang, now: new Date(), title: event.title, when: OrnisMail.whenOf(event), person: names, messages: read.map(m => ({
                sent: m.sent, from: m.name || m.who, date: Qt.locale(plume.locale).toString(new Date(m.at * 1000), Locale.LongFormat), subject: m.subject,
                text: ((texts[String(m.id)] || {}).text || m.preview).split(/\n-- ?\n/)[0] })) }
            request = OrnisMail.ask(OrnisMail.rules.prepPrompt(d), 90, answer => {
                const got = OrnisMail.rules.parsePrep(OrnisMail.rules.clean(answer), d)
                if (!got) throw { kind: "unclear" }
                said[key] = got
                working = false
                points = got
            }, lost)
        }, lost)
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        Row {
            Layout.alignment: Qt.AlignTop
            spacing: -10
            Repeater {
                model: prep.people_
                Rectangle {
                    required property var modelData
                    width: 44; height: 44; radius: 22
                    color: theme.c.overlay
                    Avatar { anchors.centerIn: parent; size: 40; initials: parent.modelData.initials; tint: parent.modelData.tint }
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: prep.event.title || OrnisMail.t("noTitle"); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 17; font.weight: Font.Bold; color: theme.c.text }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: prep.event.start ? OrnisMail.whenOf(prep.event) + (prep.event.allDay ? "" : " – " + OrnisMail.hour(prep.event.end)) + (prep.event.place ? " · " + prep.event.place : "") : ""
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: theme.c.muted
            }
            Text { textFormat: Text.PlainText; visible: text !== ""; Layout.fillWidth: true; text: prep.names; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.muted }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 8
        OButton { visible: !!prep.event.join; kind: "primary"; iconName: "video"; text: OrnisMail.t("prepJoin"); onClicked: { plume.openUrl(prep.event.join); prep.close() } }
        OButton { iconName: "calendar"; text: OrnisMail.t("prepAgenda"); onClicked: { prep.close(); plume.openItem("event", prep.event.ref) } }
    }
    // what Ornis says of it
    Rectangle {
        Layout.fillWidth: true
        visible: prep.working || !!prep.points
        implicitHeight: brief.implicitHeight + 28
        radius: 12
        color: theme.c.tint
        ColumnLayout {
            id: brief
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 9
            OrnisThinking { visible: prep.working; text: OrnisMail.t("prepReading") }
            Text { textFormat: Text.PlainText; visible: !!prep.points && prep.points.length === 0; Layout.fillWidth: true; text: OrnisMail.t("prepNothing"); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.muted }
            RowLayout {
                visible: !!prep.points && prep.points.length > 0
                spacing: 8
                Icon { name: "ornis"; size: 18; color: theme.c.accent }
                Text { textFormat: Text.PlainText; text: OrnisMail.t("prepWhere"); font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Bold; color: theme.c.text }
            }
            Repeater {
                model: prep.points || []
                RowLayout {
                    id: point
                    required property string modelData
                    objectName: "prepPoint"
                    Layout.fillWidth: true
                    spacing: 10
                    Rectangle { Layout.alignment: Qt.AlignTop; Layout.topMargin: 8; Layout.leftMargin: 6; implicitWidth: 6; implicitHeight: 6; radius: 3; color: theme.c.accent }
                    TextEdit { textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; Layout.fillWidth: true; text: OrnisMail.whole(point.modelData); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15
                               color: theme.c.text; selectionColor: theme.c.accentLine; selectedTextColor: theme.c.text }
                }
            }
            OButton {
                objectName: "prepNote"
                visible: !!prep.points && prep.points.length > 0
                height_: 30; iconName: "note"; iconSize: 15
                text: OrnisMail.t("prepToNote")
                onClicked: { const title = OrnisMail.t("prepNote", { s: prep.event.title || prep.names }), text = prep.points.map(p => "- " + p).join("\n"); prep.close(); prep.noteRequested(title, text) }
            }
        }
    }
    OrnisProblem { Layout.fillWidth: true; problem: prep.problem; closable: false; onRetry: prep.ask() }
    PersonPart {
        visible: prep.docs.length > 0
        title: OrnisMail.t("personDocs"); iconName: "clip"
        Repeater {
            model: prep.docs
            PersonLine {
                required property var modelData
                iconName: /pdf/.test(modelData.type) ? "pdf" : "document"; iconColor: theme.c.famDocs
                text: modelData.name; when: OrnisMail.shortDate(modelData.at)
                action: OrnisMail.t("saveToFiles"); actionIcon: "cloud"
                onOpened: mail.openAttachment(modelData.index, modelData.id)
                onActed: { const d = modelData; prep.close(); prep.fileRequested(d) }
            }
        }
    }
    PersonPart {
        visible: prep.mails.length > 0
        title: OrnisMail.t("personMails"); iconName: "mail"
        Repeater {
            model: prep.mails
            PersonLine {
                required property var modelData
                iconName: modelData.sent ? "send" : "inbox"; iconTip: OrnisMail.t(modelData.sent ? "personSent" : "personGot")
                text: modelData.subject || OrnisMail.t("noSubject"); when: OrnisMail.shortDate(modelData.at)
                onOpened: { const m = modelData; prep.close(); prep.messageRequested(m) }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: OrnisMail.t("close"); onClicked: prep.close() }
    ]
}
