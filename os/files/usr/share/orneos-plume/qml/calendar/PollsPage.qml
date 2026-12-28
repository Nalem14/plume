// Votes: the times proposed to several people, who can make which, my own agenda under them, the best one lit.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

PageFrame {
    id: page
    readonly property var got: { agenda.web.rev; return visible ? agenda.web.polls() : { state: "ready", why: "", list: [] } }
    readonly property var live: got.list.filter(p => p.live)
    readonly property var over: got.list.filter(p => !p.live)
    readonly property bool keeping: agenda.web.working.indexOf("closePoll") >= 0
    property string shown: ""                    // the vote to bring to the screen (a link of a mail)
    signal proposeWanted(var form)
    signal said(string text)
    signal ask(string title, string text, string action, bool danger, var fn)
    title: W.t("polls")
    sub: W.t("pollsSub")
    wide: true
    state_: got.state
    why: got.why
    onAgain: agenda.web.again("polls")
    actions: OButton { kind: "primary"; iconName: "plus"; text: W.t("newPoll"); onClicked: page.proposeWanted({ way: "vote" }) }

    function first(name) { return String(name || "").split(/[\s@]/)[0] }
    function linked(place) { return /^https?:\/\//.test(place || "") }
    function edit(p) { return { way: "vote", pollId: p.id, title: p.title, place: p.place, note: p.note, meet: /\/call\//.test(p.place + p.note), guests: p.people.map(x => ({ email: x.email, name: x.name === x.email ? "" : x.name, optional: x.optional })), notify: p.notify, minutes: p.minutes, picks: p.dates.map(d => d.ts), day: W.at((p.dates.find(d => !d.past) || { ts: Date.now() / 1000 }).ts).day } }
    function nudge(p, x) { plume.compose(W.mailto([x.email], W.t("nudgeSubject", { t: p.title }), W.t("pollNudge", { t: p.title, u: x.url }))) }

    component Cell: Rectangle {
        property bool best
        width: 104; height: 46
        color: best ? page.c.okTint : "transparent"
    }
    component Poll: Card {
        id: poll
        property var p
        readonly property var late: p.people.filter(x => !x.said)
        spacing: 12
        RowLayout {
            width: parent.width
            spacing: 8
            Column {
                Layout.fillWidth: true
                spacing: 2
                Txt { width: parent.width; text: poll.p.title; font.pixelSize: 18; font.weight: Font.ExtraBold; font.letterSpacing: -0.3 }
                Txt { width: parent.width; color: page.c.muted; text: W.dur(poll.p.minutes) + (page.linked(poll.p.place) ? ", Meet" : poll.p.place ? ", " + poll.p.place : "") + ". " + W.t("answersN", { n: poll.p.people.length - poll.late.length, m: poll.p.people.length }) }
            }
            OButton {
                id: nudgeButton
                visible: poll.late.length > 0 && poll.p.live
                iconName: "mail"; height_: 32
                text: poll.late.length === 1 ? W.t("nudgeN", { n: page.first(poll.late[0].name) }) : W.t("nudge")
                onClicked: poll.late.length === 1 ? page.nudge(poll.p, poll.late[0]) : nudgeMenu.open()
                OMenu { id: nudgeMenu; x: parent.width - width; y: parent.height + 6; heading: W.t("nudge")
                    Repeater { model: poll.late; OMenuItem { required property var modelData; text: modelData.name; iconName: "mail"; onTriggered: page.nudge(poll.p, modelData) } } }
            }
            OButton {
                kind: "quiet"; iconName: "more"; implicitWidth: 34; tip: W.t("optionsOf", { n: poll.p.title })
                onClicked: pollMenu.open()
                OMenu {
                    id: pollMenu
                    x: parent.width - width; y: parent.height + 6
                    OMenuItem { text: W.t("editPoll"); iconName: "draft"; onTriggered: page.proposeWanted(page.edit(poll.p)) }
                    OMenuItem { text: W.t("linksOfEach"); iconName: "link"; onTriggered: linkMenu.open() }
                    OMenuItem { text: W.t("copyAsNew"); iconName: "copy"; onTriggered: page.proposeWanted(Object.assign(page.edit(poll.p), { pollId: 0, picks: [], day: "", meet: false, place: page.linked(poll.p.place) ? "" : poll.p.place })) }
                    OMenuItem { text: W.t("delete"); iconName: "trash"; danger: true; onTriggered: { const id = poll.p.id; page.ask(W.t("delPollQ"), W.t("delPollText"), W.t("delete"), true, () => agenda.web.removePoll(id)) } }
                }
                OMenu { id: linkMenu; x: parent.width - width; y: parent.height + 6; heading: W.t("linksOfEachSub")
                    Repeater { model: poll.p.people; OMenuItem { required property var modelData; text: modelData.name; iconName: "copy"; onTriggered: { plume.copyText(modelData.url); page.said(W.t("linkCopied")) } } } }
            }
        }
        Flickable {
            width: parent.width; height: table.height + 6
            contentWidth: table.width
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.horizontal: ScrollBar {}
            Column {
                id: table
                readonly property real who: Math.min(230, Math.max(150, poll.width * 0.28))
                Row {
                    Item { width: table.who; height: 46 }
                    Repeater {
                        model: poll.p.dates
                        Cell {
                            id: day
                            required property var modelData
                            readonly property var at: W.at(modelData.ts)
                            best: modelData.id === poll.p.best
                            radius: 8
                            Column {
                                anchors.centerIn: parent
                                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: W.fmt(day.at.day, plume.lang === "de" ? "ddd d. MMM" : "ddd d MMM"); font.pixelSize: 13; font.weight: Font.DemiBold; wrapMode: Text.NoWrap }
                                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: W.hm(day.at.min); font.family: "JetBrains Mono"; font.pixelSize: 12; color: page.c.muted }
                            }
                        }
                    }
                }
                Repeater {
                    model: poll.p.people
                    Row {
                        id: line
                        required property var modelData
                        required property int index
                        Item {
                            width: table.who; height: 46
                            Rectangle { width: parent.width; height: 1; color: page.c.line }
                            Face { id: face; anchors.verticalCenter: parent.verticalCenter; name: line.modelData.name; email: line.modelData.email }
                            Txt { anchors { left: face.right; leftMargin: 10; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } wrapMode: Text.NoWrap; elide: Text.ElideRight; text: line.modelData.name }
                        }
                        Repeater {
                            model: poll.p.dates
                            Cell {
                                id: said
                                required property var modelData
                                readonly property string vote: modelData.votes[line.index] || ""
                                best: modelData.id === poll.p.best
                                Rectangle { width: parent.width; height: 1; color: page.c.line }
                                Rectangle {
                                    anchors.centerIn: parent
                                    width: 28; height: 28; radius: 14
                                    color: said.vote === "Y" ? page.c.okTint : said.vote === "M" ? page.c.saffronTint : said.vote === "N" ? page.c.dangerTint : page.c.bg
                                    Accessible.role: Accessible.StaticText
                                    Accessible.name: W.t({ Y: "yesW", M: "maybe", N: "noW" }[said.vote] || "noAnswerYet")
                                    Icon { visible: said.vote !== "M"; anchors.centerIn: parent; size: 15; name: ({ Y: "check", N: "close" })[said.vote] || "more"; color: said.vote === "Y" ? page.c.okInk : said.vote === "N" ? page.c.danger : page.c.faint }
                                    Rectangle { visible: said.vote === "M"; anchors.centerIn: parent; width: 12; height: 2; radius: 1; color: page.c.saffronInk }
                                }
                            }
                        }
                    }
                }
                Row {
                    Item {
                        width: table.who; height: 46
                        Rectangle { width: parent.width; height: 1; color: page.c.line }
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: W.t("yourAgenda"); color: page.c.muted }
                    }
                    Repeater {
                        model: poll.p.dates
                        Cell {
                            id: mine
                            required property var modelData
                            best: modelData.id === poll.p.best
                            Rectangle { width: parent.width; height: 1; color: page.c.line }
                            Txt { id: mineWord; anchors.centerIn: parent; font.pixelSize: 13; font.weight: Font.Bold; text: W.t(mine.modelData.past ? "pastW" : mine.modelData.busy ? "busyW" : "freeWord"); color: mine.modelData.past ? page.c.muted : mine.modelData.busy ? page.c.danger : page.c.okInk }
                            HoverHandler { id: over }
                            ToolTip.visible: over.hovered && mine.modelData.busy !== ""; ToolTip.text: mine.modelData.busy; ToolTip.delay: 300
                        }
                    }
                }
                Row {
                    Item { width: table.who; height: 46 }
                    Repeater {
                        model: poll.p.dates
                        Cell {
                            id: keep
                            required property var modelData
                            best: modelData.id === poll.p.best
                            OButton {
                                anchors.centerIn: parent
                                height_: 32; kind: keep.best ? "primary" : "secondary"
                                text: W.t("keepIt")
                                enabled: !keep.modelData.past && !page.keeping
                                onClicked: {
                                    const id = poll.p.id, date = keep.modelData.id, late = poll.late.length
                                    page.ask(W.t("keepQ", { w: W.when(keep.modelData.ts, true) }), W.t(late ? "keepTextLate" : "keepText", { n: late }), W.t("keepIt"), false, () => agenda.web.closePoll(id, date))
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    Nothing { visible: page.got.state === "ready" && page.got.list.length === 0; title: W.t("noPoll"); text: W.t("noPollSub") }
    Repeater { model: page.live; Poll { required property var modelData; p: modelData } }
    Txt { visible: page.over.length > 0; topPadding: 10; text: W.t("pollsOver"); font.pixelSize: 17; font.weight: Font.ExtraBold }
    Repeater { model: page.over; Poll { required property var modelData; p: modelData } }
    Txt { visible: page.got.list.length > 0; width: parent.width; font.pixelSize: 13; color: page.c.muted; text: W.t("pollsNote") }
}
