// The event's card, next to where it was clicked: when, where, the trip, Meet, its files and what it is linked to, its guests,
// the answer to an invitation (with a word, or another time), then edit, find another time, delete.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "../mail"
import "repeat.js" as R
import "words.js" as W

Popup {
    id: card
    property var info: ({})
    signal editRequested(var info)
    signal deleteRequested(var info)
    signal duplicateRequested(var info)
    signal openRequested(var occ)                  // another event, from what Ornis found around this one
    signal answered(var occ, string status)        // written, and the organizer told, by the view
    signal wordRequested(var occ, string status)   // an answer with a word, or another time proposed
    signal findTimeRequested(var info)
    signal agendaWritten(var info, string text)    // the points Ornis wrote, after the notes there were
    property int pen: 0                            // being written
    function writeAgenda() { pen = agenda.web.writeAgenda(info.eventId, info.rid || "") }
    property var occ: ({})
    readonly property bool mine: !info.readonly && !info.canRespond
    readonly property var links: (info.links || []).filter(l => l.url !== info.meet)
    property bool upcoming: false        // still worth preparing
    property var brief: null             // « Avant d'y aller »: {rows, points, ask}, being made while `job`
    property int job: 0
    property bool allGuests: false
    property point anchorPoint
    property real anchorWidth
    property Item anchorItem: null
    // Ornis beside, when it is open: one writes to it about this event, so the card stays, whole, next to it
    property Item beside: null
    onBesideChanged: if (visible) Qt.callLater(stand)
    readonly property bool typing: !!beside && beside.activeFocus
    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)

    function show(occ, anchorItem) {
        info = agenda.details(occ.eventId, occ.rid)
        card.occ = occ
        if (!info.eventId)
            return
        allGuests = false
        upcoming = info.status !== "CANCELLED" && new Date(info.end).getTime() > Date.now()
        stopBrief()
        card.anchorItem = anchorItem || null
        stand()
        open()
        Qt.callLater(place)
        if (toPrepare) { toPrepare = false; prepare() }
    }
    property bool toPrepare: false       // opened to be prepared at once
    /** « Préparer »: what the other apps know of it, then what is worth knowing before going */
    function prepare() {
        stopBrief()
        const mails = []
        for (const p of others.slice(0, 3))
            for (const m of plume.modules.indexOf("mail") >= 0 ? mailornis.around.exchanges(p.email, 3) : [])
                mails.push({ title: m.subject, who: p.name || p.email, mid: m.mid, at: m.at })
        brief = { rows: [], points: [], ask: [] }
        job = agenda.web.prepare(info.eventId, info.rid || "", mails.sort((a, b) => b.at - a.at).slice(0, 3), mailornis.ready)
        if (!job) brief = null
    }
    function stopBrief() {
        if (job) agenda.web.stop(job)
        job = 0; brief = null
    }
    Connections {
        target: agenda.web
        function onNear(number, rows) { if (number === card.job) card.brief = Object.assign({}, card.brief, { rows: rows }) }
        function onOrnisSaid(number, answer) {
            if (number && number === card.pen) {
                card.pen = 0
                const before = (card.info.description || "").trim()
                card.agendaWritten(card.info, (before ? before + "\n\n" : "") + answer.say)
                card.info = agenda.details(card.info.eventId, card.info.rid || "")
                return
            }
            if (number && number === card.job) { card.job = 0; card.brief = Object.assign({}, card.brief, { points: answer.points || [], ask: answer.ask || [] }) }
        }
        function onOrnisFailed(number, phrase) { if (number && number === card.pen) { card.pen = 0; card.brief = { rows: [], points: [], ask: [], problem: phrase } } else if (number && number === card.job) { card.job = 0; card.brief = Object.assign({}, card.brief, { problem: phrase }) } }
    }
    onClosed: { stopBrief(); if (pen) agenda.web.stop(pen); pen = 0 }

    // nothing on the page to stand beside: in the middle
    function stand() {
        const o = Overlay.overlay
        anchorPoint = anchorItem ? anchorItem.mapToItem(o, 0, 0) : Qt.point((o.width - width) / 2 - 10, o.height / 6)
        anchorWidth = anchorItem ? anchorItem.width : 0
        place()
    }
    // beside what was clicked, and always whole in the window (its height is known once laid out)
    function place() {
        const overlay = Overlay.overlay, from = parent === overlay || !parent ? Qt.point(0, 0) : parent.mapToItem(overlay, 0, 0)
        const right = beside ? beside.mapToItem(overlay, 0, 0).x : overlay.width
        const p = anchorPoint
        const w = width
        let x = p.x + anchorWidth + 10
        if (x + w > right - 16)
            x = Math.min(p.x, right) - w - 10
        if (x < 16)
            x = Math.min(right - w - 16, Math.max(16, p.x))
        card.x = x - from.x
        card.y = Math.max(16, Math.min(p.y, overlay.height - height - 16)) - from.y
    }
    onHeightChanged: if (visible) place()
    height: Math.min(implicitHeight, Overlay.overlay ? Overlay.overlay.height - 32 : implicitHeight)
    // the links of a description: plain text with its addresses made clickable
    function linkify(text) {
        const esc = String(text || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        return esc.replace(/(https?:\/\/[^\s<]+[^\s<.,;:!?)\]'"])/g, '<a href="$1">$1</a>').replace(/\n/g, "<br>")
    }
    readonly property var split: plume.textLinks(info.description || "")
    function mapUrl(place) { return "https://www.openstreetmap.org/search?query=" + encodeURIComponent(place) }
    readonly property var others: (info.attendees || []).filter(a => a.email !== (plume.profile.email || "").toLowerCase())

    function when() {
        if (!info.start)
            return ""
        const s = new Date(info.start), e = new Date(info.end)
        const year = s.getFullYear() === new Date().getFullYear() ? "" : " yyyy"      // another year is said
        if (info.allDay) {
            const last = D.addDays(e, -1)
            return D.sameDay(s, last) || e <= s ? D.capitalize(loc.toString(s, "dddd d MMMM" + year))
                   : D.capitalize(loc.toString(s, "d MMM")) + " – " + loc.toString(last, "d MMM yyyy")
        }
        if (D.sameDay(s, e))
            return D.capitalize(loc.toString(s, "dddd d MMMM" + year)) + " · " + D.hm(s) + " – " + D.hm(e)
        return D.capitalize(loc.toString(s, "d MMM HH:mm")) + " – " + loc.toString(e, "d MMM" + year + " HH:mm")
    }

    // keyboard: E or Enter edits, Suppr deletes, D duplicates (the card has the focus while it is open)
    Shortcut { enabled: card.opened && !card.typing && !card.info.readonly && !card.info.canRespond; sequences: ["E", "Return", "Enter"]; onActivated: { card.close(); card.editRequested(card.info) } }
    Shortcut { enabled: card.opened && !card.typing && !card.info.readonly; sequences: [StandardKey.Delete, "Backspace"]; onActivated: { card.close(); card.deleteRequested(card.info) } }
    Shortcut { enabled: card.opened && !card.typing && agenda.defaultCalendar > 0; sequence: "D"; onActivated: { card.close(); card.duplicateRequested(card.info) } }

    parent: beside || Overlay.overlay
    closePolicy: Popup.CloseOnEscape | (beside ? Popup.CloseOnPressOutsideParent : Popup.CloseOnPressOutside)
    width: 380
    padding: 0
    focus: true
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 90 } }

    background: Item {
        RectangularShadow { anchors.fill: box; radius: 10; blur: 32; offset.y: 12; color: card.c.shadow }
        Rectangle { id: box; anchors.fill: parent; radius: 10; color: card.c.overlay; border.width: 1; border.color: card.c.overlayLine }
    }

    contentItem: ColumnLayout {
        spacing: 0
        // the details scroll when the card would not fit the window (many guests, a long description)
        ScrollView {
            id: detailsScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: details.implicitHeight + 30
            contentWidth: availableWidth
            contentHeight: details.implicitHeight + 30
            clip: true
        ColumnLayout {
            id: details
            x: 18; y: 18
            width: detailsScroll.availableWidth - 36
            spacing: 10
            RowLayout {
                spacing: 8
                Rectangle { implicitWidth: 10; implicitHeight: 10; radius: 3; color: Colors.display(card.info.eventColor || card.info.color || "#002FA7", theme.dark) }
                // the calendar: another one is picked here, an invitation too (it has no editor)
                AbstractButton {
                    id: calendarPick
                    readonly property var others: card.info.readonly ? [] : agenda.calendars.filter(c => !c.readonly && c.id !== card.info.calendarId)
                    Layout.fillWidth: true
                    enabled: others.length > 0
                    hoverEnabled: true
                    Accessible.name: plume.t.event_move
                    onClicked: calendarMenu.open()
                    contentItem: RowLayout {
                        spacing: 4
                        Text {
                            textFormat: Text.PlainText
                            Layout.maximumWidth: calendarPick.width - 20
                            text: (card.info.calendarName || "") + (card.info.readonly ? " · " + plume.t.readonly : "")
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            font.underline: calendarPick.enabled && calendarPick.hovered
                            color: calendarPick.hovered ? card.c.text : card.c.muted; elide: Text.ElideRight
                        }
                        Icon { visible: calendarPick.enabled; name: "chevronDown"; size: 13; color: card.c.muted }
                        Item { Layout.fillWidth: true }
                    }
                    background: null
                    OMenu {
                        id: calendarMenu
                        y: calendarPick.height + 4
                        heading: plume.t.event_move
                        Repeater {
                            model: calendarPick.others
                            OMenuItem {
                                required property var modelData
                                text: modelData.label
                                dot: Colors.display(modelData.color, theme.dark)
                                onTriggered: { agenda.moveEvent(card.info.eventId, modelData.id); card.close() }
                            }
                        }
                    }
                }
                OButton { kind: "quiet"; iconName: "close"; iconSize: 16; height_: 28; implicitWidth: 28; tip: plume.t.close; onClicked: card.close() }
            }
            component Note: Rectangle {
                property alias text: noteText.text
                property bool bad: false
                Layout.fillWidth: true
                implicitHeight: noteText.implicitHeight + 16
                radius: 8
                color: bad ? card.c.dangerTint : card.c.saffronTint
                Txt { id: noteText; x: 12; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 24; font.pixelSize: 13; font.weight: Font.Medium; color: parent.bad ? card.c.danger : card.c.saffronInk }
            }
            Note { visible: card.info.status === "CANCELLED"; bad: true; text: W.t("cancelledBy", { n: card.info.organizerName || card.info.organizer || W.t("organiser") }) }
            Note { visible: !!card.info.counter; text: W.t("youProposed", { w: card.info.counter || "" }) }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                font.strikeout: card.info.status === "CANCELLED"
                text: card.info.title || plume.t.untitled
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 19; font.weight: Font.DemiBold
                color: card.c.text
            }
            RowLayout {
                spacing: 10
                Icon { name: "clock"; size: 16; color: card.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: card.when() + (card.info.recurring ? "\n" + (R.describe(card.info.repeat, new Date(card.info.start), card.loc, plume.t) || plume.t.recurring) : "")
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: card.c.text
                }
            }
            // set in another time zone: its hours there too
            Text {
                textFormat: Text.PlainText
                visible: !!card.info.zoneTimes
                Layout.fillWidth: true
                Layout.leftMargin: 26
                Layout.topMargin: -6
                text: plume.t.zone_times.replace("%1", (card.info.tzid || "").split("/").pop().replace(/_/g, " ")).replace("%2", card.info.zoneTimes || "")
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: card.c.muted
            }
            RowLayout {
                visible: !!card.info.location
                spacing: 10
                Icon { name: "pin"; size: 16; color: card.c.muted }
                // a click: the address on a map (or the page, when the place is a link)
                Text {
                    id: placeText
                    Layout.fillWidth: true
                    text: card.info.location || ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    font.underline: placeArea.containsMouse
                    color: card.c.text
                    MouseArea {
                        id: placeArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        Accessible.role: Accessible.Link
                        Accessible.name: plume.t.open_map
                        onClicked: {
                            const place = (card.info.location || "").trim()
                            plume.openUrl(/^https?:\/\//.test(place) ? place : card.mapUrl(place))
                        }
                    }
                    ToolTip.visible: placeArea.containsMouse
                    ToolTip.delay: 600
                    ToolTip.text: /^https?:\/\//.test(card.info.location || "") ? plume.t.open_link : plume.t.open_map
                }
            }
            // when to leave, kept before it
            RowLayout {
                visible: card.info.travel > 0 && !card.info.allDay
                spacing: 10
                Icon { name: "clock"; size: 16; color: card.c.muted }
                Txt {
                    Layout.fillWidth: true
                    text: W.t("trip") + ", " + W.durLong(card.info.travel || 0) + ". " + W.t("leaveAt", { t: card.info.start ? D.hm(new Date(new Date(card.info.start).getTime() - (card.info.travel || 0) * 60000)) : "" })
                }
            }
            RowLayout {
                visible: (card.info.reminders || []).length > 0
                spacing: 10
                Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; name: "bell"; size: 16; color: card.c.muted }
                Txt { Layout.fillWidth: true; font.pixelSize: 13; color: card.c.muted; text: W.list((card.info.reminders || []).map(r => W.alarmText(r, !!card.info.allDay))) }
            }
            RowLayout {
                readonly property var words: (card.info.tags || []).concat(card.info.focus ? [W.t("focus")] : [], card.info.cls === "PRIVATE" ? [W.t("clsPrivate")] : card.info.cls === "CONFIDENTIAL" ? [W.t("clsBusy")] : [],
                                                                         card.info.status === "TENTATIVE" ? [W.t("stMaybe")] : [])
                visible: words.length > 0
                spacing: 10
                Icon { name: "tag"; size: 16; color: card.c.muted }
                Txt { Layout.fillWidth: true; font.pixelSize: 13; color: card.c.muted; text: parent.words.join(", ") }
            }
            OButton {
                visible: !!card.info.meet
                kind: "primary"
                iconName: "video"
                text: card.info.meetName ? plume.t.join_on.replace("%1", card.info.meetName) : plume.t.join_meet
                onClicked: { plume.openUrl(card.info.meet); card.close() }
            }
            Flow {
                Layout.fillWidth: true
                visible: card.upcoming && (card.brief === null || writing.visible)
                spacing: 8
                OButton {
                    objectName: "eventPrepare"
                    visible: card.brief === null
                    iconName: mailornis.ready ? "ornis" : "search"
                    text: W.t("prepare")
                    onClicked: card.prepare()
                }
                OButton {
                    id: writing
                    objectName: "eventAgenda"
                    visible: mailornis.ready && card.mine && card.others.length > 0
                    enabled: card.pen === 0
                    iconName: "ornis"
                    text: W.t(card.pen ? "writing" : "writeAgenda")
                    onClicked: card.writeAgenda()
                }
            }
            Rectangle {
                visible: card.brief !== null
                Layout.fillWidth: true
                implicitHeight: before.implicitHeight + 24
                radius: 10
                color: card.c.tint
                ColumnLayout {
                    id: before
                    x: 14; y: 12
                    width: parent.width - 28
                    spacing: 8
                    RowLayout {
                        spacing: 8
                        Icon { name: "ornis-mascot"; size: 22; thinking: card.job > 0 }
                        Txt { Layout.fillWidth: true; font.weight: Font.Bold; text: W.t("beforeGoing") }
                        OButton { kind: "quiet"; iconName: "close"; iconSize: 14; height_: 26; implicitWidth: 26; tip: plume.t.close; onClicked: card.stopBrief() }
                    }
                    Txt { visible: card.job > 0; Layout.fillWidth: true; font.pixelSize: 13; color: card.c.muted; text: W.t(card.brief && card.brief.rows.length ? "thinking" : "lookingAround") }
                    Repeater {
                        model: card.brief ? card.brief.points : []
                        RowLayout {
                            required property string modelData
                            spacing: 8
                            Rectangle { Layout.alignment: Qt.AlignTop; Layout.topMargin: 7; implicitWidth: 5; implicitHeight: 5; radius: 2.5; color: card.c.saffron }
                            Txt { Layout.fillWidth: true; text: parent.modelData }
                        }
                    }
                    Txt { visible: !!card.brief && card.brief.ask.length > 0; Layout.fillWidth: true; font.pixelSize: 13; text: W.t("toAsk") + " " + (card.brief ? card.brief.ask.join(" ") : "") }
                    Txt { visible: !!card.brief && !card.job && !card.brief.points.length && !card.brief.rows.length && !card.brief.problem; Layout.fillWidth: true; font.pixelSize: 13; color: card.c.muted; text: W.t("nothingAround") }
                    Txt { visible: !!card.brief && !!card.brief.problem; Layout.fillWidth: true; font.pixelSize: 13; color: card.c.danger; text: card.brief ? card.brief.problem || "" : "" }
                    Repeater {
                        model: card.brief ? card.brief.rows.slice(0, 7) : []
                        AbstractButton {
                            id: found
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: 40
                            hoverEnabled: true
                            Accessible.name: modelData.title
                            onClicked: {
                                const x = modelData
                                if (x.occ) { card.openRequested(x.occ); return }
                                if (x.kind === "mail") plume.openItem("mail", x.mid)
                                else plume.openUrl(x.url)
                                card.close()
                            }
                            background: Rectangle { radius: 8; color: found.hovered || found.visualFocus ? card.c.hover : card.c.card }
                            contentItem: RowLayout {
                                spacing: 10
                                Icon { Layout.leftMargin: 10; name: W.KIND_ICON[found.modelData.kind] || "link"; size: 16; color: card.c.accent }
                                ColumnLayout {
                                    Layout.fillWidth: true; Layout.rightMargin: 10
                                    spacing: 0
                                    Txt { Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 13; font.weight: Font.DemiBold; text: found.modelData.title }
                                    Txt { Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 12; color: card.c.muted; text: found.modelData.occ ? W.when(found.modelData.occ.startTs, true) : found.modelData.sub }
                                }
                            }
                        }
                    }
                }
            }
            // the mails, notes, tasks it is linked to: a line each, opened by a click (never their address as text)
            Repeater {
                model: card.split.links.concat((card.info.attach || []).map(a => ({ url: a.url, title: a.name || a.url.replace(/^https?:\/\//, ""), icon: /^image/.test(a.type) ? "image" : "clip" })),
                                              card.links.map(l => ({ url: l.url, title: l.title || l.url.replace(/^https?:\/\//, ""), icon: W.KIND_ICON[l.kind] || "link" })),
                                              card.info.url && card.info.url !== card.info.meet ? [{ url: card.info.url, title: card.info.url.replace(/^https?:\/\//, ""), icon: "globe" }] : [])
                AbstractButton {
                    id: cardLink
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: 34
                    hoverEnabled: true
                    onClicked: { plume.openUrl(modelData.url); card.close() }
                    Accessible.name: modelData.title
                    background: Rectangle { radius: 8; color: cardLink.hovered ? card.c.hover : "transparent"; border.width: 1; border.color: card.c.hairline }
                    contentItem: RowLayout {
                        spacing: 8
                        Icon { Layout.leftMargin: 10; name: cardLink.modelData.icon; size: 15; color: card.c.accent }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true; Layout.rightMargin: 10
                            text: cardLink.modelData.title
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: card.c.text
                        }
                    }
                }
            }
            Text {
                id: description
                property bool more: false
                visible: !!card.split.text
                Layout.fillWidth: true
                text: card.linkify(card.split.text)
                textFormat: Text.StyledText
                linkColor: card.c.accent
                wrapMode: Text.Wrap
                maximumLineCount: more ? 200 : 6
                elide: Text.ElideRight
                lineHeight: 1.25
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: card.c.muted
                onLinkActivated: link => plume.openUrl(link)
                HoverHandler { cursorShape: description.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
            }
            Text {
                textFormat: Text.PlainText
                visible: description.visible && description.truncated && !description.more
                text: plume.t.show_more
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                color: card.c.accent
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: description.more = true }
            }
            ColumnLayout {
                visible: (card.info.attendees || []).length > 0
                Layout.fillWidth: true
                spacing: 6
                Text {
                    textFormat: Text.PlainText
                    visible: !!card.info.organizer
                    text: plume.t.organizer.replace("%1", card.info.organizerName || card.info.organizer || "")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: card.c.muted
                }
                Repeater {
                    model: (card.info.attendees || []).slice(0, card.allGuests ? 500 : 6)
                    RowLayout {
                        required property var modelData
                        spacing: 8
                        Face { size: 24; name: modelData.name || ""; email: modelData.email }
                        Text {
                            Layout.fillWidth: true
                            text: (modelData.name || modelData.email) + (({ "OPT-PARTICIPANT": " · " + W.t("optional"), "CHAIR": modelData.email === card.info.organizer ? "" : " · " + W.t("leads"), "NON-PARTICIPANT": " · " + W.t("forInfo") })[modelData.role] || "")
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: card.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            readonly property bool lost: !!modelData.lost && modelData.status === "NEEDS-ACTION" && !card.info.canRespond
                            text: lost ? W.t("notDelivered") : plume.t["status_" + modelData.status] || ""
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: modelData.status === "ACCEPTED" ? card.c.ok : modelData.status === "DECLINED" || lost ? card.c.danger : card.c.muted
                        }
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !card.allGuests && (card.info.attendees || []).length > 6
                    text: plume.t.more_guests.replace("%1", (card.info.attendees || []).length - 6)
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: card.c.accent
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: card.allGuests = true }
                }
            }
        }

        }

        // the answer to an invitation
        Rectangle {
            visible: !!card.info.canRespond
            Layout.fillWidth: true
            Layout.preferredHeight: rsvp.implicitHeight + 24
            color: card.info.myStatus === "NEEDS-ACTION" ? card.c.saffronTint : "transparent"
            Rectangle { width: parent.width; height: 1; color: card.c.hairline }
            ColumnLayout {
                id: rsvp
                anchors.fill: parent; anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 12; anchors.bottomMargin: 12
                spacing: 8
                Text {
                    textFormat: Text.PlainText
                    text: plume.t.rsvp
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: card.info.myStatus === "NEEDS-ACTION" ? card.c.saffronInk : card.c.text
                }
                RowLayout {
                    spacing: 6
                    Repeater {
                        model: [["ACCEPTED", plume.t.accept], ["TENTATIVE", plume.t.maybe], ["DECLINED", plume.t.decline]]
                        OButton {
                            required property var modelData
                            Layout.fillWidth: true
                            kind: card.info.myStatus === modelData[0] ? "primary" : "secondary"
                            height_: 32
                            text: modelData[1]
                            onClicked: { const o = card.occ, s = modelData[0]; card.close(); card.answered(o, s) }
                        }
                    }
                }
                OButton {
                    Layout.leftMargin: -8
                    kind: "quiet"; height_: 28; iconName: "chat"; iconSize: 14; text: W.t("addWord")
                    onClicked: { const o = card.occ, s = card.info.myStatus === "NEEDS-ACTION" ? "ACCEPTED" : card.info.myStatus; card.close(); card.wordRequested(o, s) }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: card.c.hairline }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 10; Layout.leftMargin: 12
            spacing: 6
            OButton { visible: !card.info.readonly && !card.info.canRespond; kind: "secondary"; iconName: "draft"; text: plume.t.edit; onClicked: { card.close(); card.editRequested(card.info) } }
            // read-only calendar: a copy goes into mine
            OButton {
                visible: !!card.info.readonly && agenda.defaultCalendar > 0
                kind: "secondary"; iconName: "copy"; text: plume.t.copy_to_mine
                onClicked: { card.close(); card.duplicateRequested(card.info) }
            }
            Item { Layout.fillWidth: true }
            OButton { visible: !card.info.readonly; kind: "quiet"; iconName: "trash"; tip: plume.t.delete; implicitWidth: 34; onClicked: { card.close(); card.deleteRequested(card.info) } }
            OButton {
                id: moreButton
                kind: "quiet"; iconName: "more"; tip: plume.t.more_actions; implicitWidth: 34
                onClicked: moreMenu.open()
                OMenu {
                    id: moreMenu
                    y: moreButton.height + 4
                    OMenuItem {
                        visible: !card.info.readonly && !card.info.canRespond; height: visible ? implicitHeight : 0
                        text: plume.t.duplicate; iconName: "copy"
                        onTriggered: { card.close(); card.duplicateRequested(card.info) }
                    }
                    OMenuItem {
                        visible: card.mine && !card.info.allDay; height: visible ? implicitHeight : 0
                        text: W.t("findTime"); iconName: "people"
                        onTriggered: { card.close(); card.findTimeRequested(card.info) }
                    }
                    OMenuItem {
                        visible: card.others.length > 0 || (!!card.info.organizer && card.info.canRespond); height: visible ? implicitHeight : 0
                        text: plume.t.write_guests; iconName: "mail"
                        onTriggered: {
                            const to = card.others.map(a => a.email)
                            if (card.info.organizer && to.indexOf(card.info.organizer) < 0 && card.info.organizer !== (plume.profile.email || "").toLowerCase())
                                to.unshift(card.info.organizer)
                            card.close()
                            plume.compose("mailto:" + to.join(",") + "?subject=" + encodeURIComponent(card.info.title || ""))
                        }
                    }
                    OMenuItem {
                        text: plume.t.event_to_notes; iconName: "note"
                        onTriggered: { if (!agenda.toNotes(card.info.eventId, card.info.rid || "")) plume.toast(plume.t.app_missing); card.close() }
                    }
                    OMenuItem {
                        text: plume.t.event_to_tasks; iconName: "done"
                        onTriggered: { if (!agenda.toTasks(card.info.eventId, card.info.rid || "")) plume.toast(plume.t.app_missing); card.close() }
                    }
                    OMenuItem {
                        visible: !!card.info.meet; height: visible ? implicitHeight : 0
                        text: plume.t.copy_meet; iconName: "link"
                        onTriggered: { plume.copyText(card.info.meet); card.close() }
                    }
                }
            }
        }
    }
}
