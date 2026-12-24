// A long conversation opened again (aid « read »; js/inbox-watch.js › changes in the browser): how many messages came
// since, and what changed in them, one line each, that leads to its words in the page. One request by conversation, kept
// for the session; what fails by itself stays silent, « Aller au premier » is there anyway. Rules: fresh, changesPrompt.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Rectangle {
    id: changes
    objectName: "ornisChanges"
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    property var message: ({})
    property bool possible
    property var fresh: null             // {from, count, since}
    property var lines: []
    property var members: []
    property bool working
    property string about
    property int request: 0
    signal revealRequested(int messageId, string quote)

    visible: !!fresh
    implicitHeight: visible ? col.implicitHeight + 24 : 0
    radius: 10
    color: c.tint
    Accessible.role: Accessible.Grouping
    Accessible.name: OrnisMail.t("chgLabel")

    function reset() { OrnisMail.cancel(request); request = 0; later.stop(); working = false; fresh = null; lines = []; members = [] }
    function look() {
        const all = possible && OrnisMail.aid("read") && message.members ? Array.from(message.members) : []
        const last = all[all.length - 1], key = last ? (last.mid || "#" + last.id) + "|" + plume.lang : ""
        if (key === about) return
        reset()
        about = key
        if (all.length <= rules.CHANGES_MIN) return
        // read in a moment, they would no longer be new: what was unread is kept as it was found
        const kept = OrnisMail.changesOf[key] || (OrnisMail.changesOf[key] = { fresh: rules.fresh(all.map(x => ({ at: x.at, seen: x.seen, mine: x.mine }))), lines: null })
        if (!kept.fresh || !kept.fresh.from) return      // nothing read yet: it is not « since »
        members = all
        fresh = kept.fresh
        if (kept.lines) { lines = kept.lines; return }
        const some = all.slice(fresh.from).slice(-8)
        if (!mailornis.ready || some.some(x => x.sealed || !x.mine && OrnisMail.neverRead([x.email]))) return
        working = true
        later.restart()
    }
    Timer { id: later; interval: 700; onTriggered: changes.read() }
    function read() {
        const key = about, all = members, data = x => ({ id: x.id, from: x.name ? x.name + " <" + x.email + ">" : x.email, subject: x.subject, text: x.text,
                                                          date: Qt.locale(plume.locale).toString(new Date(x.at * 1000), Locale.LongFormat) })
        const me = OrnisMail.identity(message.box || "orneos")
        const d = { uiLang: plume.lang, now: new Date(), me: me.email ? OrnisMail.who({ label: me.name, email: me.email }) : "",
                    before: all.slice(Math.max(0, fresh.from - 3), fresh.from).map(data), messages: all.slice(fresh.from).slice(-8).filter(x => x.text).map(data) }
        request = OrnisMail.ask(rules.changesPrompt(d), 45, answer => {
            const got = rules.parseChanges(rules.clean(answer), d)
            if (!got) throw { kind: "unclear" }
            const out = got.map(x => ({ line: x.line, ask: !!x.ask, quote: x.quote, id: d.messages[x.at].id }))
            OrnisMail.changesOf[key].lines = out
            request = 0; working = false
            lines = out
        }, () => { request = 0; working = false })
    }
    Connections { target: OrnisMail; function onAidsChanged() { changes.look() } }
    Component.onDestruction: OrnisMail.cancel(request)

    function since(at) {
        const d = new Date(at * 1000), now = new Date(), loc = Qt.locale(plume.locale)
        const days = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000)
        if (days <= 0) return loc.toString(d, "HH:mm")
        return days === 1 ? OrnisMail.t("chgYesterday") : days < 7 ? loc.toString(d, "dddd") : OrnisMail.t("chgDate", { d: loc.toString(d, plume.lang === "de" ? "d. MMMM" : "d MMMM") })
    }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 14; rightMargin: 10; topMargin: 12 }
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            Icon { name: "ornis"; size: 18; color: changes.c.accent }
            Text {
                objectName: "changesTitle"
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: changes.fresh ? OrnisMail.n("chgTitle", changes.fresh.count, { d: changes.since(changes.fresh.since) }) : ""
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Bold
                color: changes.c.text
            }
            OButton { objectName: "changesFirst"; kind: "quiet"; height_: 30; text: OrnisMail.t("chgFirst"); onClicked: changes.revealRequested(changes.members[changes.fresh.from].id, "") }
        }
        Skeleton { visible: changes.working; Layout.fillWidth: true; Layout.topMargin: 6; Layout.bottomMargin: 6; tone: changes.c.accentLine; lead: false; rows: 2; rowHeight: 34 }
        Repeater {
            model: changes.lines
            AbstractButton {
                id: line
                required property var modelData
                objectName: "changesLine"
                Layout.fillWidth: true
                implicitHeight: row.implicitHeight + 14
                hoverEnabled: true
                Accessible.name: changes.rules.plain(modelData.line)
                ToolTip.text: OrnisMail.quoted(modelData.quote); ToolTip.delay: 600; ToolTip.visible: hovered
                onClicked: changes.revealRequested(modelData.id, modelData.quote)
                background: Rectangle { radius: 8; color: line.hovered ? changes.c.accentLine : "transparent"; border.width: line.visualFocus ? 2 : 0; border.color: changes.c.saffron }
                contentItem: Item {
                    RowLayout {
                        id: row
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 2; rightMargin: 8 }
                        spacing: 11
                        Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; name: line.modelData.ask ? "reply" : "chevronRight"; size: 15; color: line.modelData.ask ? changes.c.saffronInk : changes.c.accent }
                        Text { textFormat: Text.StyledText; Layout.fillWidth: true; text: OrnisMail.richBold(line.modelData.line); wrapMode: Text.Wrap; lineHeight: 1.15; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: changes.c.text }
                    }
                }
            }
        }
    }
}
