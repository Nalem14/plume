// The quick creation, beside the slot chosen in the grid (a second click, a double click, a drag, Entrée): a title,
// the calendar (the last one used, changed in one click), Entrée creates it at once. What I already wrote that
// starts the same way is offered below the title, with its calendar, its length, its place and its reminders: a
// week of the same appointments is typed in a few letters. The phrase can say the rest, read here as it is typed
// by the same parser as the browser (sentence.js): « Dentiste demain 18h30 », « Sport tous les lundis de 7h à 8h #Perso », « Call friday 3pm for 45 min
// @ Bureau »; or be dictated (the microphone). « Plus d'options » opens the whole editor with it.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "sentence.js" as S
import "words.js" as W

Popup {
    id: quick
    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)
    property date from: new Date()
    property date to: new Date()
    property bool allDay: false
    property bool sized: false                 // the slot was dragged: a suggestion keeps its length
    property int calendarId: 0
    property string place: ""
    property var alarms: []
    property int current: -1                   // the suggestion under the arrows
    property bool saved: false
    property string problem: ""                // the dictation did not work
    // guests (each with a dot: free or busy then, for those of the cloud) and a Meet
    property var guests: []
    property var freeBusy: []
    property string freeBusyKey: ""
    property string meet: ""
    property bool creatingMeet: false
    property bool savingAfterMeet: false
    readonly property int fromMin: allDay ? 0 : D.minutes(from)
    readonly property int toMin: allDay ? 1440 : (D.sameDay(from, to) ? Math.max(fromMin + 15, D.minutes(to)) : 1440)
    function busyOf(email) {
        const p = freeBusy.find(x => x.email === email)
        return !p || !p.known ? "" : p.busy.some(b => b[0] < toMin && b[1] > fromMin) ? "busy" : "free"
    }
    function guestName(email) {
        const hit = people.suggest(email).find(h => h.email.toLowerCase() === email)
        return hit && hit.name ? hit.name : email
    }
    function askFreeBusy() {
        freeBusyKey = guests.length ? agenda.freeBusy(D.iso(from), guests) : ""
        if (!freeBusyKey)
            freeBusy = []
    }
    onGuestsChanged: freeBusyTimer.restart()
    onFromChanged: if (guests.length) freeBusyTimer.restart()
    Timer { id: freeBusyTimer; interval: 350; onTriggered: if (quick.visible) quick.askFreeBusy() }
    Connections {
        target: agenda
        function onFreeBusyReady(result) { if (result.key === quick.freeBusyKey) quick.freeBusy = result.people }
        function onMeetCreated(url) {
            if (!quick.creatingMeet)
                return
            quick.creatingMeet = false
            if (url)
                quick.meet = url
            else
                plume.toast(plume.t.meet_failed)
            const go = quick.savingAfterMeet
            if (!url) quick.noMeet = true          // said above: the event is kept all the same
            quick.savingAfterMeet = false
            if (go && quick.visible) quick.save()
        }
    }
    property var folk: []                      // the people a phrase can name
    property int travel: 0
    property bool noMeet: false                // taken away by hand
    readonly property var writable: agenda.calendars.filter(c => !c.readonly)
    readonly property var calendar: writable.find(c => c.id === calendarId) || ({ name: "", color: "#002FA7" })
    // the slot it was opened on, and what the phrase and a suggestion taken change of it
    property date baseFrom: new Date()
    property date baseTo: new Date()
    property bool baseAllDay: false
    property int baseCalendar: 0
    property var picked: null
    property string rrule: ""
    // {title, rest: the words read, day, start, end, minutes, allDay, location, calendarId, rrule, who, meet, travel, alarm}
    readonly property var parsed: {
        const text = titleField.text
        if (!text.trim()) return { title: "", rest: "", day: null, start: null, end: null, minutes: null, allDay: false, location: "", calendarId: 0, rrule: "", who: [], meet: false, travel: 0, alarm: null }
        const r = S.read(text, folk), dated = r.spans.some(x => x[2] === "day" || x[2] === "repeat")
        return { title: r.title, rest: r.spans.filter(x => x[2] !== "who").map(x => text.slice(x[0], x[1]).trim()).filter(x => x).join(" "),
                 day: dated && r.day ? W.date(r.day) : null, days: r.days || 1, start: r.start, end: r.end, minutes: r.minutes || null, allDay: !!r.all || (r.start === null && r.days > 1),
                 location: r.place || "", calendarId: r.cal || 0, rrule: r.rrule || "", who: r.who || [], meet: !!r.meet, travel: r.travel || 0, alarm: r.alarm }
    }
    readonly property bool understood: parsed.rest !== ""
    readonly property var suggestions: parsed.title.length >= 2 ? agenda.suggestions(parsed.title) : []
    onParsedChanged: recompute()
    property alias titleText: titleField.text
    property point anchorPoint
    property real anchorWidth
    property real anchorHeight
    signal changedRange(date from, date to, bool allDay)     // the slot in the grid follows (a suggestion's length)
    signal titleTyped(string title, string color)
    signal moreRequested(var fields)
    signal created(string title)
    signal saveRequested(var fields)             // the view writes it (and keeps it for Ctrl+Z)

    function defaultAlarms(allDayEvent) {
        return agenda.web.alarms(calendarId, allDayEvent)
    }
    function show(start, end, wholeDay, anchorItem, calendar) {
        baseFrom = start; baseTo = end; baseAllDay = wholeDay; baseCalendar = calendar
        from = start; to = end; allDay = wholeDay
        sized = !wholeDay && Math.round((end - start) / 60000) !== (agenda.web.prefs.minutes)
        calendarId = calendar
        place = ""
        rrule = ""
        travel = 0
        noMeet = false
        folk = agenda.web.known()
        picked = null
        alarms = defaultAlarms(wholeDay)
        current = -1
        saved = false
        problem = ""
        guests = []
        freeBusy = []
        meet = ""
        creatingMeet = false
        savingAfterMeet = false
        guestField.text = ""
        titleField.text = ""
        anchorPoint = anchorItem.mapToItem(Overlay.overlay, 0, 0)
        anchorWidth = anchorItem.width
        anchorHeight = anchorItem.height
        place_()
        open()
        Qt.callLater(place_)
        titleField.forceActiveFocus()
    }
    // beside the slot (right, else left), else under it; always whole in the window
    function place_() {
        const overlay = Overlay.overlay
        if (!overlay)
            return
        const p = anchorPoint
        let x = p.x + anchorWidth + 10
        if (x + width > overlay.width - 16)
            x = p.x - width - 10
        let y = p.y
        if (x < 16) {
            x = Math.min(overlay.width - width - 16, Math.max(16, p.x))
            y = p.y + anchorHeight + 8
        }
        quick.x = x
        quick.y = Math.max(16, Math.min(y, overlay.height - height - 16))
    }
    onHeightChanged: if (visible) place_()

    // a suggestion taken: its title (the words of the phrase about when and where stay), calendar, length,
    // place and reminders
    function apply(s) {
        picked = s
        current = -1
        const rest = parsed.rest
        titleField.text = s.title + (rest ? " " + rest : "")
        recompute()
        titleField.cursorPosition = titleField.text.length
    }
    // the event as the slot, the phrase and the suggestion taken say it
    function recompute() {
        if (!visible && !opened)
            return
        const p = parsed, s = picked
        const day = p.day ? p.day : D.startOfDay(baseFrom)
        let whole = baseAllDay
        if (p.allDay || (s && s.allDay && p.start === null))
            whole = true
        if (p.start !== null)
            whole = false
        let f, t
        if (whole) {
            if (!p.day && baseAllDay) {
                f = baseFrom; t = baseTo
            } else {
                f = day; t = D.addDays(day, p.days || 1)
            }
        } else {
            const usual = agenda.web.prefs.minutes
            const startMin = p.start !== null ? p.start
                           : baseAllDay ? ((agenda.web.freeTimes(D.iso(day), usual, 1)[0] || [540])[0]) : D.minutes(baseFrom)
            const length = p.end !== null ? p.end - p.start
                         : p.minutes !== null ? p.minutes
                         : s && !s.allDay && s.minutes > 0 && !sized ? s.minutes
                         : baseAllDay ? usual : Math.round((baseTo - baseFrom) / 60000)
            f = new Date(day.getFullYear(), day.getMonth(), day.getDate(), 0, startMin)
            t = new Date(f.getTime() + Math.max(5, length) * 60000)
        }
        const changed = +f !== +from || +t !== +to || whole !== allDay
        from = f; to = t; allDay = whole
        calendarId = p.calendarId || (s && writable.some(c => c.id === s.calendarId) ? s.calendarId : baseCalendar)
        place = p.location || (s ? s.location || "" : "")
        alarms = p.alarm !== null ? [String(p.alarm)] : s && (s.alarms || []).length ? s.alarms.slice() : defaultAlarms(whole)
        rrule = p.rrule
        travel = whole ? 0 : p.travel || agenda.web.trip(place)
        if (changed)
            changedRange(from, to, allDay)
    }
    function fields() {
        const more = {}
        if (rrule) more.rrule = rrule
        if (travel) more.travel = travel
        return Object.assign(more, {
            eventId: 0, rid: "", calendarId: calendarId, title: parsed.title || plume.t.untitled,
            allDay: allDay, start: allDay ? D.iso(from) : D.isoLocal(from),
            end: allDay ? D.iso(to > from ? to : D.addDays(from, 1)) : D.isoLocal(to),
            location: place, description: meet ? "Orneos Meet : " + meet : "", meet: meet, attendees: guests.slice(), alarms: alarms
        })
    }
    function save() {
        if (current >= 0 && current < suggestions.length) {
            apply(suggestions[current])
        }
        // a guest typed and not yet added: invited too; the Meet link on its way: waited for
        if (guestField.text.trim() && !guestField.add(guestField.text)) {
            guestField.forceActiveFocus()
            return
        }
        if (creatingMeet) {
            savingAfterMeet = true
            return
        }
        if (!meet && !noMeet && (parsed.meet || (agenda.web.prefs.meet && guests.length))) {
            creatingMeet = true; savingAfterMeet = true
            agenda.createMeet(parsed.title || plume.t.untitled)
            return
        }
        const f = fields()
        saved = true
        saveRequested(f)
        close()
        created(f.title)
    }
    function more() {
        if (guestField.text.trim()) guestField.add(guestField.text)
        const f = fields()
        f.title = parsed.title
        saved = true
        close()
        moreRequested(f)
    }
    onCalendarChanged: titleTyped(parsed.title, calendar.color)

    parent: Overlay.overlay
    width: 360
    padding: 0
    focus: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 110; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 80 } }

    background: Item {
        RectangularShadow { anchors.fill: box; radius: 12; blur: 32; offset.y: 12; color: quick.c.shadow }
        Rectangle { id: box; anchors.fill: parent; radius: 12; color: quick.c.overlay; border.width: 1; border.color: quick.c.overlayLine }
        Rectangle {
            x: 1; y: 1; width: parent.width - 2; height: 4
            topLeftRadius: 11; topRightRadius: 11
            color: Colors.display(quick.calendar.color, theme.dark)
        }
    }

    contentItem: ColumnLayout {
        spacing: 0
        ColumnLayout {
            Layout.fillWidth: true
            Layout.margins: 16
            Layout.topMargin: 14
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 6
            OTextField {
                id: titleField
                objectName: "quickTitle"
                Layout.fillWidth: true
                plain: true
                placeholderText: plume.t.cal_quick_ph
                font.pixelSize: 19; font.weight: Font.DemiBold
                Accessible.name: plume.t.cal_quick_ph
                onTextChanged: {
                    quick.current = -1
                    if (text.trim() === "")
                        quick.picked = null
                    quick.titleTyped(quick.parsed.title, quick.calendar.color)
                }
                onAccepted: quick.save()
                Keys.onDownPressed: event => {
                    if (quick.suggestions.length) quick.current = Math.min(quick.suggestions.length - 1, quick.current + 1)
                }
                Keys.onUpPressed: event => { quick.current = Math.max(-1, quick.current - 1) }
                Keys.onTabPressed: event => {
                    if (quick.suggestions.length) { quick.apply(quick.suggestions[Math.max(0, quick.current)]); event.accepted = true }
                    else event.accepted = false
                }
            }
            // said rather than typed: « dentiste demain à dix-huit heures trente »
            DictateButton {
                onSaid: text => {
                    titleField.text = (titleField.text.trim() + " " + text.trim().replace(/[.!]+$/, "")).trim()
                    titleField.forceActiveFocus()
                    titleField.cursorPosition = titleField.text.length
                }
                onProblem: text => { quick.problem = text; titleField.forceActiveFocus() }
            }
            }
            // what the phrase said beyond the title, read as typed
            RowLayout {
                Layout.fillWidth: true
                visible: quick.understood || quick.problem !== ""
                spacing: 8
                Icon { name: quick.problem ? "warning" : "check"; size: 14; color: quick.problem ? quick.c.danger : quick.c.action }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: quick.problem || plume.t.cal_quick_understood.replace("%1", quick.parsed.rest)
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                    color: quick.problem ? quick.c.danger : quick.c.action
                }
            }

            // what I already wrote like this: a click (or Tab, or the arrows then Entrée) takes it whole
            Column {
                Layout.fillWidth: true
                visible: quick.suggestions.length > 0
                spacing: 2
                Repeater {
                    model: quick.suggestions
                    AbstractButton {
                        id: sug
                        required property var modelData
                        required property int index
                        readonly property var cal: agenda.calendars.find(c => c.id === modelData.calendarId) || ({ name: "", color: "#002FA7" })
                        width: parent.width
                        height: 34
                        hoverEnabled: true
                        Accessible.name: modelData.title
                        onClicked: { quick.apply(modelData); titleField.forceActiveFocus() }
                        background: Rectangle {
                            radius: 7
                            color: sug.hovered || quick.current === sug.index ? quick.c.hover : "transparent"
                        }
                        contentItem: RowLayout {
                            spacing: 9
                            Rectangle {
                                Layout.leftMargin: 8
                                implicitWidth: 8; implicitHeight: 8; radius: 4
                                color: Colors.display(sug.cal.color, theme.dark)
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: sug.modelData.title
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                                color: quick.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.rightMargin: 8
                                text: [sug.modelData.allDay ? plume.t.all_day
                                       : sug.modelData.minutes >= 60 && sug.modelData.minutes % 30 === 0
                                         ? plume.t.cal_suggest_h.replace("%1", String(sug.modelData.minutes / 60).replace(".", ","))
                                         : sug.modelData.minutes > 0 ? plume.t.cal_suggest_min.replace("%1", sug.modelData.minutes) : "",
                                       sug.cal.name].filter(x => x).join(" · ")
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                color: quick.c.muted
                            }
                        }
                    }
                }
            }

            // when
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Icon { name: "clock"; size: 17; color: quick.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: {
                        const day = D.capitalize(quick.loc.toString(quick.from, "dddd d MMMM"))
                        if (quick.allDay) {
                            const last = D.addDays(quick.to, -1)
                            return (last > quick.from ? day + " – " + quick.loc.toString(last, "d MMMM") : day) + " · " + plume.t.all_day
                        }
                        return day + " · " + D.hm(quick.from) + " – " + D.hm(quick.to)
                    }
                    font.weight: quick.understood ? Font.DemiBold : Font.Normal
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: quick.c.text
                }
            }
            // repeated (« tous les lundis », « every day »)
            RowLayout {
                Layout.fillWidth: true
                visible: quick.rrule !== ""
                spacing: 10
                Icon { name: "repeat"; size: 17; color: quick.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: quick.rrule ? D.capitalize(W.ruleText(quick.rrule)) : ""
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: quick.c.text
                }
            }
            // where (a suggestion brings its place)
            RowLayout {
                Layout.fillWidth: true
                visible: quick.place !== ""
                spacing: 10
                Icon { name: "pin"; size: 17; color: quick.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: quick.place
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: quick.c.text
                }
            }
            // the people the phrase names: invited with a click, never without it
            Flow {
                Layout.fillWidth: true
                visible: named.count > 0
                spacing: 5
                Repeater {
                    id: named
                    model: quick.parsed.who.filter(x => quick.guests.indexOf(x.email) < 0)
                    Chip {
                        required property var modelData
                        iconName: "people"; ink: quick.c.okInk; ground: quick.c.okTint
                        text: W.t("inviteN", { n: modelData.name.split(/\s+/)[0] })
                        onClicked: { quick.guests = quick.guests.concat([modelData.email]); titleField.forceActiveFocus() }
                    }
                }
            }
            // guests: a name or an address, Entrée adds it; each shows whether that slot is free for them
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Icon { name: "people"; size: 17; color: quick.c.muted; Layout.alignment: Qt.AlignTop; Layout.topMargin: 6 }
                Flow {
                    Layout.fillWidth: true
                    spacing: 5
                    Repeater {
                        model: quick.guests
                        Rectangle {
                            id: pill
                            required property string modelData
                            required property int index
                            readonly property string state_: quick.busyOf(modelData)
                            height: 26; radius: 13
                            width: pillRow.implicitWidth + 14
                            color: quick.c.hover
                            Row {
                                id: pillRow
                                anchors.centerIn: parent
                                spacing: 6
                                Rectangle {
                                    visible: pill.state_ !== ""
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 7; height: 7; radius: 3.5
                                    color: pill.state_ === "busy" ? quick.c.saffron : quick.c.ok
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: quick.guestName(pill.modelData) + (pill.state_ === "busy" ? " · " + plume.t.cal_guest_busy : "")
                                    textFormat: Text.PlainText
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                    color: quick.c.text
                                }
                                OButton {
                                    anchors.verticalCenter: parent.verticalCenter
                                    kind: "quiet"; iconName: "close"; iconSize: 10; height_: 18; implicitWidth: 18
                                    tip: plume.t.delete
                                    onClicked: { const g = quick.guests.slice(); g.splice(pill.index, 1); quick.guests = g }
                                }
                            }
                        }
                    }
                    OTextField {
                        id: guestField
                        objectName: "quickGuest"
                        width: Math.max(140, parent.width - 4)
                        plain: true
                        placeholderText: plume.t.cal_quick_guests
                        font.pixelSize: 14
                        property var hits: text.length > 0 ? people.suggest(text).slice(0, 5) : []
                        // false when what was typed is no address: it stays there, to be corrected
                        function add(typed) {
                            const found = String(typed).toLowerCase().match(/[^\s<>,;:"'()]+@[^\s<>,;:"'()]+\.[^\s<>,;:"'().]{2,}/g) || []
                            const list = quick.guests.slice()
                            for (const email of found) if (list.indexOf(email) < 0) list.push(email)
                            if (list.length !== quick.guests.length) quick.guests = list
                            if (found.length) text = ""
                            else plume.toast(plume.t.guest_wrong.replace("%1", String(typed).trim()))
                            return found.length > 0
                        }
                        onAccepted: {
                            if (text.trim() === "")
                                quick.save()
                            else
                                add(hits.length && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(text.trim()) ? hits[0].email : text)
                        }
                        Keys.onPressed: event => {
                            if (event.key === Qt.Key_Comma || event.key === Qt.Key_Semicolon) { if (text.trim()) add(text); event.accepted = true }
                            else if (event.key === Qt.Key_Backspace && text === "" && quick.guests.length) {
                                quick.guests = quick.guests.slice(0, -1); event.accepted = true
                            }
                        }
                        Popup {
                            y: guestField.height + 4
                            width: Math.max(guestField.width, 240)
                            visible: guestField.activeFocus && guestField.hits.length > 0
                            padding: 4
                            background: Rectangle { radius: 10; color: quick.c.overlay; border.width: 1; border.color: quick.c.overlayLine }
                            contentItem: Column {
                                Repeater {
                                    model: guestField.hits
                                    AbstractButton {
                                        id: hit
                                        required property var modelData
                                        width: Math.max(guestField.width, 240) - 8; height: 38
                                        hoverEnabled: true
                                        onClicked: { guestField.add(modelData.email); guestField.forceActiveFocus() }
                                        background: Rectangle { radius: 6; color: hit.hovered ? quick.c.hover : "transparent" }
                                        contentItem: Column {
                                            leftPadding: 8
                                            anchors.verticalCenter: parent ? parent.verticalCenter : undefined
                                            Text { textFormat: Text.PlainText; text: hit.modelData.name || hit.modelData.email; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: quick.c.text }
                                            Text { textFormat: Text.PlainText; text: hit.modelData.email; visible: !!hit.modelData.name; font.family: "Schibsted Grotesk"; font.pixelSize: 11; color: quick.c.muted }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            // a Meet for it: one click
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Icon { name: "video"; size: 17; color: quick.meet ? quick.c.action : quick.c.muted }
                OButton {
                    visible: !quick.meet
                    kind: "quiet"; height_: 28
                    objectName: "quickMeet"
                    text: quick.creatingMeet ? "…" : plume.t.add_meet
                    enabled: !quick.creatingMeet
                    onClicked: { quick.creatingMeet = true; agenda.createMeet(quick.parsed.title || plume.t.untitled) }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !!quick.meet
                    Layout.fillWidth: true
                    text: plume.t.cal_quick_meet
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                    color: quick.c.action
                }
                OButton {
                    visible: !!quick.meet
                    kind: "quiet"; iconName: "close"; iconSize: 12; height_: 24; implicitWidth: 24
                    tip: plume.t.delete
                    onClicked: { quick.meet = ""; quick.noMeet = true }
                }
                Item { Layout.fillWidth: !quick.meet }
            }
            // the calendar: one click to change it, the next event starts in the same one
            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Icon { name: "calendar"; size: 17; color: quick.c.muted }
                AbstractButton {
                    id: calButton
                    Layout.fillWidth: true
                    implicitHeight: 30
                    hoverEnabled: true
                    enabled: quick.writable.length > 1
                    Accessible.name: quick.calendar.name
                    onClicked: calMenu.open()
                    background: Rectangle { radius: 7; color: calButton.hovered ? quick.c.hover : "transparent" }
                    contentItem: RowLayout {
                        spacing: 8
                        Rectangle { Layout.leftMargin: 6; implicitWidth: 10; implicitHeight: 10; radius: 3; color: Colors.display(quick.calendar.color, theme.dark) }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: quick.calendar.name
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14
                            color: quick.c.text
                        }
                        Icon { visible: calButton.enabled; Layout.rightMargin: 6; name: "chevronDown"; size: 13; color: quick.c.muted }
                    }
                    OMenu {
                        id: calMenu
                        y: calButton.height + 4
                        Repeater {
                            model: quick.writable
                            OMenuItem {
                                required property var modelData
                                text: modelData.label
                                dot: Colors.display(modelData.color, theme.dark)
                                onTriggered: { quick.baseCalendar = modelData.id; quick.calendarId = modelData.id; titleField.forceActiveFocus() }
                            }
                        }
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: quick.c.hairline }
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 10
            Layout.leftMargin: 16
            spacing: 8
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: plume.t.cal_quick_hint
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: quick.c.faint
            }
            OButton { text: plume.t.cal_more_options; kind: "quiet"; onClicked: quick.more() }
            OButton { text: plume.t.save; kind: "primary"; enabled: quick.calendarId > 0 && !quick.savingAfterMeet; onClicked: quick.save() }
        }
    }
}
