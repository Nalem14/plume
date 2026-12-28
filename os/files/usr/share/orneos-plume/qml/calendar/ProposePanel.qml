// « Proposer des créneaux »: the times painted on the grid beside it, sent as a link (the first one chooses), a vote, or
// a text to paste.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: offer
    readonly property var c: theme.c
    property var picks: []                       // [seconds], in order
    property int minutes: 60
    property string shownFrom: D.iso(new Date()) // the first day of the grid
    property string way: "link"                  // link, vote, text
    property var guests: []                      // [{email, name, optional}] of a vote
    // those who must be there: the hours lit on the grid, and « three times », are theirs too
    readonly property var needed: way === "vote" ? guests.filter(p => !p.optional).map(p => p.email) : []
    property bool looking: false                 // three times asked, their days being read
    property int pollId: 0                       // a vote being changed
    property int calendarId: 0
    property string url: ""                      // the link, once made (the same one as long as nothing changes)
    property string next: ""                     // what to do with it when it arrives: copy or mail
    readonly property bool busy: agenda.web.working.indexOf("offer") >= 0 || agenda.web.working.indexOf("poll") >= 0
    readonly property var calendar: agenda.calendars.find(x => x.id === (calendarId || agenda.defaultCalendar)) || ({ id: 0, name: "", color: "#002FA7" })
    signal picksWanted(var picks)
    signal minutesWanted(int minutes)
    signal closed()
    signal pageWanted(string page)
    signal said(string text)
    onPicksChanged: url = ""
    onMinutesChanged: url = ""
    color: c.card

    function open(form) {
        const f = form || {}
        way = f.way || (agenda.web.open ? way : "text")
        guests = f.guests || []; pollId = f.pollId || 0; url = ""
        title.text = f.title || ""; place.text = f.place || ""; note.text = f.note || ""; meet.checked = !!f.meet; tell.checked = f.notify !== false; looking = false
        calendarId = 0
    }
    function three() {
        looking = needed.length > 0 && agenda.web.reading(needed, shownFrom)
        if (looking) return
        const more = agenda.web.slots3(minutes, shownFrom, picks, needed)
        if (more.length) picksWanted(picks.concat(more).sort((a, b) => a - b))
        else said(W.t("noFree"))
    }
    /** A guest's day at the times chosen: how many they cannot make, or that they can make them all */
    function dayOf(email) {
        agenda.web.rev
        const l = picks.map(s => { const x = W.at(s); return agenda.web.personFree(email, x.day, x.min, x.min + minutes) }), no = l.filter(x => x === 0).length
        return no ? { bad: true, text: W.n("busyAtN", no) } : l.length && l.every(x => x === 1) ? { bad: false, text: W.t("freeAtAll") } : { bad: false, text: "" }
    }
    function text() {
        return W.t("offerHello") + "\n" + W.t("offerProposes") + "\n"
            + picks.map(s => { const x = W.at(s); return "• " + W.t("dayAt", { d: W.dl(x.day), t: plume.lang === "fr" ? W.hm(x.min).replace(":", " h ").replace(/ 00$/, "") : W.hm(x.min) }) }).join("\n")
            + (url ? "\n" + W.t("offerLink", { u: url }) : "")
    }
    function use(how) {
        if (way === "link" && !url) {
            next = how
            agenda.web.addOffer({ title: title.text.trim() || W.t("meetingWith", { n: plume.profile.name || "" }), place: place.text, note: "", meet: meet.checked, minutes: minutes, slots: picks, calendarId: calendar.id })
            return
        }
        if (how === "copy") { plume.copyText(text()); said(W.t(way === "link" ? "offerCopied" : "copied")) }
        else plume.compose(W.mailto([], title.text.trim() || W.t("offerSubject"), text()))
    }
    Connections {
        target: agenda.web
        function onChanged() { if (offer.looking && offer.visible && !agenda.web.reading(offer.needed, offer.shownFrom)) Qt.callLater(offer.three) }
        function onDone(what, value) {
            if (what === "offer" && offer.next) { offer.url = value.url; const how = offer.next; offer.next = ""; offer.use(how) }
            else if (what === "poll" && offer.visible) { offer.said(W.t("pollSent")); offer.closed(); offer.pageWanted("polls") }
        }
        function onFailed(what, phrase) { if (what === "offer" || what === "poll") { offer.next = ""; if (offer.visible) offer.said(phrase) } }
    }
    Rectangle { width: 1; height: parent.height; color: offer.c.line }

    component Label: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: offer.c.text; wrapMode: Text.WordWrap }
    component Field: ColumnLayout {
        property alias label: fieldLabel.text
        property alias text: fieldInput.text
        property alias hint: fieldInput.placeholderText
        Layout.fillWidth: true
        spacing: 4
        Label { textFormat: Text.PlainText; id: fieldLabel; font.pixelSize: 13; font.weight: Font.DemiBold; color: offer.c.muted }
        OTextField { id: fieldInput; Layout.fillWidth: true; Accessible.name: fieldLabel.text; maximumLength: 250; onTextEdited: offer.url = "" }
    }

    Flickable {
        anchors.fill: parent
        contentHeight: body.implicitHeight + 36
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: body
            x: 18; y: 16
            width: parent.width - 36
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: W.t(offer.pollId ? "editPoll" : "offerTitle"); font.pixelSize: 19; font.weight: Font.ExtraBold; Accessible.role: Accessible.Heading }
                OButton { kind: "quiet"; iconName: "close"; iconSize: 14; implicitWidth: 34; tip: W.t("close"); onClicked: offer.closed() }
            }
            Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: W.t("offerTip", { n: W.dur(offer.minutes) }); font.pixelSize: 13; color: offer.c.muted }
            Segments { Layout.fillWidth: true; stretch: true; options: [30, 60, 90, 120].map(m => [m, W.durShort(m)]); value: offer.minutes; onPicked: m => offer.minutesWanted(m) }
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: chosen.height + 2
                radius: 10; color: offer.c.bg; border.width: 1; border.color: offer.c.line
                Column {
                    id: chosen
                    x: 1; y: 1; width: parent.width - 2
                    Label { textFormat: Text.PlainText; visible: offer.picks.length === 0; padding: 14; text: W.t("noSlot"); color: offer.c.muted }
                    Repeater {
                        model: offer.picks
                        Item {
                            id: slot
                            required property var modelData
                            required property int index
                            readonly property var at: W.at(modelData)
                            width: chosen.width; height: 54
                            Rectangle { visible: slot.index > 0; width: parent.width; height: 1; color: offer.c.line }
                            Icon { x: 14; anchors.verticalCenter: parent.verticalCenter; name: "clock"; size: 17; color: offer.c.okInk }
                            Column {
                                x: 42; width: parent.width - 84; anchors.verticalCenter: parent.verticalCenter
                                Label { textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: D.capitalize(W.dl(slot.at.day)) }
                                Label { textFormat: Text.PlainText; text: W.span(slot.at.min, slot.at.min + offer.minutes); font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium }
                            }
                            OButton { anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; iconName: "close"; iconSize: 12; height_: 28; implicitWidth: 28; tip: W.t("remove"); onClicked: offer.picksWanted(offer.picks.filter(x => x !== slot.modelData)) }
                        }
                    }
                }
            }
            OButton {
                Layout.fillWidth: true
                iconName: "calendar"; text: W.t(offer.looking ? "askingFree" : "offerThree"); enabled: !offer.looking
                onClicked: offer.three()
            }
            Segments {
                visible: !offer.pollId && agenda.web.open
                Layout.fillWidth: true; stretch: true
                options: [["link", W.t("firstTakes")], ["vote", W.t("eachVotes")], ["text", W.t("textOnly")]]
                value: offer.way
                onPicked: way => offer.way = way
            }
            Label { textFormat: Text.PlainText; Layout.fillWidth: true; font.pixelSize: 13; color: offer.c.muted; text: W.t({ link: "firstTakesSub", vote: "eachVotesSub", text: "textOnlySub" }[offer.way]) }
            Field { id: title; visible: offer.way !== "text"; label: W.t("subject"); hint: W.t("subjectPh") }
            Field { id: place; visible: offer.way !== "text"; label: W.t("place"); hint: W.t("placePh") }
            RowLayout {
                visible: offer.way !== "text"
                Layout.fillWidth: true
                Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: W.t("meetRoomNew") }
                OSwitch { id: meet; Accessible.name: W.t("meetRoomNew"); onToggled: offer.url = "" }
            }
            RowLayout {
                visible: offer.way === "link"
                Layout.fillWidth: true
                Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: W.t("writtenIn") }
                Chip {
                    id: calChip
                    iconName: "chevronDown"
                    text: offer.calendar.name
                    readonly property color tone: Colors.display(offer.calendar.color, theme.dark)
                    ink: Colors.over(tone, 0.75, offer.c.text); ground: Colors.over(tone, theme.dark ? 0.30 : 0.15, offer.c.card)
                    onClicked: calMenu.open()
                    OMenu {
                        id: calMenu
                        x: parent.width - width; y: parent.height + 6
                        Repeater {
                            model: agenda.calendars.filter(x => !x.readonly && !x.behalf)
                            OMenuItem { required property var modelData; text: modelData.label; iconName: modelData.id === offer.calendar.id ? "check" : "calendar"; onTriggered: { offer.calendarId = modelData.id; offer.url = "" } }
                        }
                    }
                }
            }
            ColumnLayout {
                visible: offer.way === "vote"
                Layout.fillWidth: true
                spacing: 4
                Label { textFormat: Text.PlainText; text: W.t("pollWord"); font.pixelSize: 13; font.weight: Font.DemiBold; color: offer.c.muted }
                OTextArea { id: note; Layout.fillWidth: true; Layout.preferredHeight: 62; placeholderText: W.t("pollWordPh"); Accessible.name: W.t("pollWord") }
            }
            ColumnLayout {
                visible: offer.way === "vote"
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: offer.way === "vote" ? offer.guests : []
                    RowLayout {
                        id: asked
                        required property var modelData
                        readonly property var free: offer.dayOf(modelData.email)
                        Layout.fillWidth: true
                        spacing: 8
                        Face { size: 28; name: asked.modelData.name || asked.modelData.email; email: asked.modelData.email }
                        Column {
                            Layout.fillWidth: true
                            Label { textFormat: Text.PlainText; width: parent.width; text: asked.modelData.name || asked.modelData.email; wrapMode: Text.NoWrap; elide: Text.ElideRight }
                            Label { textFormat: Text.PlainText; width: parent.width; visible: text !== ""; font.pixelSize: 12; wrapMode: Text.NoWrap; elide: Text.ElideRight; color: asked.free.bad ? offer.c.danger : offer.c.muted; text: asked.free.text || (asked.modelData.name ? asked.modelData.email : "") }
                        }
                        OButton {
                            readonly property bool on: !!asked.modelData.optional
                            height_: 28; kind: on ? "accent" : "quiet"; text: W.t("roleOpt")
                            Accessible.role: Accessible.CheckBox; Accessible.checked: on
                            onClicked: offer.guests = offer.guests.map(p => p.email === asked.modelData.email ? Object.assign({}, p, { optional: !p.optional }) : p)
                        }
                        OButton { height_: 28; implicitWidth: 28; kind: "quiet"; iconName: "close"; iconSize: 12; tip: W.t("removeN", { n: asked.modelData.name || asked.modelData.email }); onClicked: offer.guests = offer.guests.filter(p => p.email !== asked.modelData.email) }
                    }
                }
                Chip {
                    iconName: "plus"; text: W.t("invite"); ink: offer.c.tintText; ground: offer.c.tint
                    onClicked: picker.open()
                    PeoplePick { id: picker; y: parent.height + 6; without: offer.guests.map(p => p.email); onPicked: (email, name) => offer.guests = offer.guests.concat([{ email: email, name: name, optional: false }]) }
                }
            }
            RowLayout {
                visible: offer.way === "vote"
                Layout.fillWidth: true
                Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: W.t("pollTell") }
                OSwitch { id: tell; checked: true; Accessible.name: W.t("pollTell") }
            }
            OButton {
                visible: offer.way === "vote"
                Layout.fillWidth: true
                kind: "primary"; height_: 40
                enabled: offer.picks.length > 0 && offer.guests.length > 0 && !offer.busy
                text: W.t(offer.busy ? "sending" : offer.pollId ? "savePoll" : "sendPoll")
                onClicked: agenda.web.savePoll({ id: offer.pollId, title: title.text, place: place.text, note: note.text, meet: meet.checked, notify: tell.checked, minutes: offer.minutes, people: offer.guests, slots: offer.picks })
            }
            Rectangle {
                visible: offer.way !== "vote"
                Layout.fillWidth: true
                implicitHeight: words.implicitHeight + 24
                radius: 10; color: offer.c.bg; border.width: 1; border.color: offer.c.line
                Label { textFormat: Text.PlainText; id: words; x: 12; y: 12; width: parent.width - 24; text: { offer.url; return offer.picks.length ? offer.text() : W.t("offerEmpty") } color: offer.picks.length ? offer.c.text : offer.c.muted }
            }
            RowLayout {
                visible: offer.way !== "vote"
                Layout.fillWidth: true
                OButton { Layout.fillWidth: true; kind: "primary"; height_: 38; enabled: offer.picks.length > 0 && !offer.busy; text: W.t(offer.busy ? "making" : offer.way === "link" ? "copyWithLink" : "copy"); onClicked: offer.use("copy") }
                OButton { height_: 38; iconName: "mail"; enabled: offer.picks.length > 0 && !offer.busy; text: W.t("byMail"); onClicked: offer.use("mail") }
            }
            OButton { visible: agenda.web.open; kind: "quiet"; height_: 30; text: W.t(offer.way === "vote" ? "seePolls" : "seeOffers"); onClicked: { const to = offer.way === "vote" ? "polls" : "offers"; offer.closed(); offer.pageWanted(to) } }
        }
    }
}
