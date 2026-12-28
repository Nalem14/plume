// New or edited event: title, when, repeat, calendar, place, Meet, guests (and when those of the cloud are busy),
// reminders, notes, files, links to the other apps, and the details (MoreFields.qml).
// Enter saves from the title; a recurring event asks whether the change is for one or all. When it is (start,
// end, all day, repeat) sits together in one well; the dialog carries Agenda's saffron band.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "repeat.js" as R
import "words.js" as W

ODialog {
    guard: true
    function state() { return JSON.stringify(fields()) }
    id: editor
    property var info: ({})
    property var guests: []
    property var roles: ({})           // address → its ROLE, when it is not simply expected to come
    readonly property var roleWords: ({ "REQ-PARTICIPANT": ["roleReq", ""], "OPT-PARTICIPANT": ["roleOpt", "optional"], "CHAIR": ["roleChair", "leads"], "NON-PARTICIPANT": ["roleInfo", "forInfo"] })
    property var knownNames: ({})      // names the event already had for its guests
    property var rule: R.empty()       // the repetition being edited (ical.repeat_info)
    property var ruleLoaded: R.empty() // as the event had it: unchanged, it is written back untouched
    property string preset: "none"
    property bool ruleKept: false      // a rule the editor cannot show: written back as it is unless changed
    property var reminders: []         // [{before (minutes), end, at, action, index (as the event had it, -1: new)}]
    property bool remindersOwn: false  // changed by hand: they no longer follow the calendar's usual one
    property int travel: 0             // the minutes to go there, kept before it
    property var was: ({})             // the other fields as the event had them: only what changed is written
    property alias extraFields: extra
    property alias alarmBox: alarmDialog
    function blank(d) {
        return { free: d ? !!d.free : false, cls: d && d.cls || "PUBLIC", status: d && d.status || "CONFIRMED", tags: d && d.tags || [], eventColor: d && d.eventColor || "",
                 focus: !!(d && d.focus), closed: !!(d && d.closed), attach: d && d.attach || [], links: d && d.links || [], zone: "", zoneEnd: "" }
    }
    function usual(calendar, allDay) { return agenda.web.alarms(calendar, allDay).map(m => ({ before: parseInt(m), end: false, at: "", action: usualAction, index: -1 })) }
    readonly property string usualAction: agenda.web.settings.alarmType === "EMAIL" ? "EMAIL" : "DISPLAY"
    /** Still the usual ones? They follow then a change of calendar or of kind, as those of a new event */
    function stillUsual(list, calendar, allDay) { const u = usual(calendar, allDay); return list.length === u.length && u.length > 0 && list.every((r, i) => !r.at && !r.end && r.before === u[i].before && r.action === u[i].action) }
    property string originalMeet: ""
    // the mails, notes, tasks linked to it (orneos:// addresses of its notes): shown as links, never as text
    property var linked: []
    function setNotes(text) {
        const r = plume.textLinks(text || "")
        notes.text = r.text
        linked = r.links
    }
    property string meet: ""
    property bool creatingMeet: false
    property bool noMeet: false              // taken away by hand: « Salle Meet dès qu'on invite » does not bring it back
    property bool savingAfterMeet: false
    property int ornisRequest: -1
    property string ornisError
    // the guests' busy times that day (only times, never what), asked to the cloud after each change
    property string freeBusyKey
    property var freeBusy: []
    readonly property int slotFrom: allDaySwitch.checked ? 0 : D.minutes(D.withTime(startDate.value, startTime.value))
    readonly property int slotTo: allDaySwitch.checked || D.iso(endDate.value) !== D.iso(startDate.value) ? 1440
                                  : Math.max(slotFrom + 15, D.minutes(D.withTime(endDate.value, endTime.value)))
    readonly property int viewFrom: Math.max(0, Math.min(7 * 60, slotFrom - 60))
    readonly property int viewTo: Math.min(1440, Math.max(21 * 60, slotTo + 60))
    readonly property var busyNow: freeBusy.filter(p => p.busy.some(b => b[0] < slotTo && b[1] > slotFrom)).map(p => p.email)
    readonly property date startValue: allDaySwitch.checked ? startDate.value : D.withTime(startDate.value, startTime.value)
    readonly property bool endInvalid: allDaySwitch.checked ? D.iso(endDate.value) < D.iso(startDate.value)
                                       : D.withTime(endDate.value, endTime.value) < D.withTime(startDate.value, startTime.value)
    signal saveRequested(var fields, bool askScope)

    // the length stays when the start moves (an hour and a half at 9:00 is an hour and a half at 14:00)
    property real span: 60                     // minutes; whole days times 1440 for an all-day event
    property bool sliding: false
    function measure() {
        if (sliding) return
        const m = allDaySwitch.checked ? Math.round((D.startOfDay(endDate.value) - D.startOfDay(startDate.value)) / 86400000) * 1440
                                       : (D.withTime(endDate.value, endTime.value) - D.withTime(startDate.value, startTime.value)) / 60000
        if (m >= 0) span = m
    }
    function slide() {
        if (sliding) return
        sliding = true
        if (allDaySwitch.checked) {
            endDate.value = D.addDays(startDate.value, Math.round(span / 1440))
        } else {
            const e = new Date(D.withTime(startDate.value, startTime.value).getTime() + span * 60000)
            endDate.value = e
            endTime.value = D.hm(e)
        }
        sliding = false
        freeBusyTimer.restart()
    }

    // ---- "Trouver un créneau": the first time from the chosen start when every guest of the cloud and I are free
    property string slotKey
    property int slotDay: 0
    property bool slotSearching: false
    property string slotNote
    function findSlot() {
        slotDay = 0
        slotNote = ""
        slotSearching = true
        askSlot()
    }
    function askSlot() {
        const day = D.addDays(D.startOfDay(startDate.value), slotDay)
        const me = plume.profile.email ? [plume.profile.email] : []
        slotKey = agenda.freeBusy(D.iso(day), guests.concat(me))
        if (!slotKey) { slotSearching = false; slotNote = plume.t.slot_none }
    }
    function slotFound(result) {
        const length = Math.max(15, slotTo - slotFrom)
        const day = D.addDays(D.startOfDay(startDate.value), slotDay)
        const busy = [].concat.apply([], result.people.filter(p => p.known).map(p => p.busy)).sort((a, b) => a[0] - b[0])
        const now = new Date()
        const opens = agenda.web.prefs.from * 60
        let from = slotDay === 0 ? slotFrom : opens
        if (D.sameDay(day, now))
            from = Math.max(from, Math.ceil(D.minutes(now) / 15) * 15)
        from = Math.max(from, opens)
        const last = agenda.web.prefs.to * 60
        let t = Math.ceil(from / 15) * 15
        for (const b of busy) {
            if (b[1] <= t) continue
            if (b[0] >= t + length) break
            t = Math.ceil(b[1] / 15) * 15
        }
        if (t + length <= last && (day.getDay() % 6 !== 0 || slotDay === 0)) {
            const start = new Date(day.getFullYear(), day.getMonth(), day.getDate(), Math.floor(t / 60), t % 60)
            const end = new Date(start.getTime() + length * 60000)
            startDate.value = start; startTime.value = D.hm(start)
            endDate.value = end; endTime.value = D.hm(end)
            slotSearching = false
            slotNote = slotDay === 0 ? "" : plume.t.slot_moved.replace("%1", D.capitalize(Qt.locale(plume.locale).toString(start, "dddd d MMMM")))
            return
        }
        if (++slotDay > 14) { slotSearching = false; slotNote = plume.t.slot_none; return }
        askSlot()
    }

    function askFreeBusy() {
        freeBusyKey = agenda.freeBusy(D.iso(startDate.value), guests)
        if (!freeBusyKey)
            freeBusy = []
    }
    function guestName(email) {
        if (knownNames[email]) return knownNames[email]
        const hit = people.suggest(email).find(h => h.email.toLowerCase() === email)
        return hit && hit.name ? hit.name : email
    }
    function setPreset(value) {
        if (value === preset) return
        preset = value
        if (value === "keep") return
        ruleKept = false
        rule = value === "none" ? R.empty() : R.fromPreset(value, startValue, rule)
    }
    function setRule(changes) {
        const r = Object.assign({}, rule, changes)
        ruleKept = false
        rule = r
        if (preset !== "custom") preset = R.presetOf(r, startValue)
    }
    onGuestsChanged: { slotNote = ""; freeBusyTimer.restart() }
    onOpened: { freeBusy = []; freeBusyTimer.restart() }
    Timer { id: freeBusyTimer; interval: 400; onTriggered: if (editor.opened) editor.askFreeBusy() }
    Connections {
        target: agenda
        function onFreeBusyReady(result) {
            if (result.key === editor.freeBusyKey) editor.freeBusy = result.people
            if (editor.slotSearching && result.key === editor.slotKey) editor.slotFound(result)
        }
    }

    width: Math.min(600, parent ? parent.width - 48 : 600)
    tint: theme.c.famOrganize

    // the calendar chosen in the settings of the account, else the last one used (a week planned in « Travail » stays
    // in « Travail »), else « Personnel »
    function newCalendar() { return agenda.web.newCalendar }

    function openNew(when, allDay, until) {
        const start = when || D.withTime(new Date(), (new Date().getHours() + 1) + ":00")
        info = { eventId: 0, calendarId: newCalendar(), rid: "", recurring: false }
        if (ornisRequest >= 0)
            ornis.cancel(ornisRequest)
        ornisRequest = -1
        ornisError = ""
        describeField.text = ""
        title.text = ""
        allDaySwitch.checked = !!allDay
        startDate.value = start
        startTime.value = D.hm(start)
        const end = until && until > start ? until : new Date(start.getTime() + agenda.web.prefs.minutes * 60000)
        endDate.value = allDay ? start : end
        endTime.value = D.hm(end)
        rule = R.empty()
        ruleLoaded = rule
        ruleKept = false
        preset = "none"
        calendarBox.select(newCalendar())
        guestField.text = ""
        creatingMeet = false; savingAfterMeet = false; noMeet = false
        location.text = ""
        guests = []
        roles = ({})
        knownNames = ({})
        meet = ""
        originalMeet = ""
        reminders = usual(newCalendar(), !!allDay); remindersOwn = false
        travel = 0
        was = blank(null)
        extra.v = Object.assign(blank(null), { free: !!allDay })      // a whole day takes no time, unless one says so
        extra.unfolded = false
        slotNote = ""
        slotSearching = false
        notes.text = ""
        linked = []
        open()
        title.forceActiveFocus()
    }

    // from the quick creation: what was typed and chosen there, the rest to fill in
    function openQuick(q) {
        const s = q.allDay ? new Date(q.start + "T00:00") : new Date(q.start)
        let e = q.allDay ? D.addDays(new Date(q.end + "T00:00"), -1) : new Date(q.end)
        openNew(s, q.allDay, q.allDay ? null : e)
        if (q.allDay) endDate.value = e < s ? s : e
        title.text = q.title || ""
        if (q.calendarId)
            calendarBox.select(q.calendarId)
        location.text = q.location || ""
        if (q.alarms) reminders = q.alarms.map(m => ({ before: parseInt(m), end: false, at: "", action: "DISPLAY", index: -1 }))
        if (q.guests && q.guests.length) guests = q.guests.slice()
        if (q.meet) meet = q.meet
        if (q.travel) travel = q.travel
        if (q.rrule) { rule = R.fromText(q.rrule); preset = R.presetOf(rule, startValue) }
    }
    // something dropped on the grid (a mail, a note): its title and link, at that time
    function openProposed(e) {
        openNew(new Date(e.start), !!e.allDay, e.end ? new Date(e.end) : null)
        fill(e)
    }

    // an event described in plain words (or found in a message) by Ornis
    function fill(e) {
        if (!e || !e.start)
            return
        if (e.title)
            title.text = e.title
        allDaySwitch.checked = !!e.allDay
        const s = e.allDay ? new Date(e.start.slice(0, 10) + "T00:00") : new Date(e.start)
        let end = e.end ? (e.allDay ? new Date(e.end.slice(0, 10) + "T00:00") : new Date(e.end)) : null
        if (!end || end < s)
            end = e.allDay ? s : new Date(s.getTime() + 3600000)
        startDate.value = s
        startTime.value = D.hm(s)
        endDate.value = end
        endTime.value = D.hm(end)
        if (e.location)
            location.text = e.location
        if (e.notes) {
            const before = linked
            setNotes(e.notes)
            linked = before.concat(linked.filter(l => !before.some(b => b.url === l.url)))
        }
    }
    // « Ajouter à l'agenda » on a mail: its subject as title, a link to it in the notes (a click opens it again);
    // what Ornis already found fills the rest, else Ornis reads the mail now (the form stays usable meanwhile)
    function fromMail(e) {
        const mail = e.mail || {}
        title.text = e.title || mail.subject || ""
        if (e.start)
            fill(e)
        const link = mail.mid ? plume.mailLink(mail.mid) : ""
        setNotes(e.notes || "")
        if (link)
            linked = [{ url: link, kind: "mail", icon: "mail", title: mail.subject || plume.t.untitled }]
        if (!e.start && mail.text) {
            ornisError = ""
            describeField.text = plume.t.event_reading_mail
            ornisRequest = ornis.ask("mailEvent", { from: mail.from || "", date: mail.date || "", subject: mail.subject || "",
                                                    text: mail.text })
        }
    }
    function describe(text) {
        if (!text.trim())
            return
        ornisError = ""
        ornisRequest = ornis.ask("event", { text: text })
    }

    function openEdit(details) {
        info = details
        title.text = details.title
        allDaySwitch.checked = details.allDay
        const s = new Date(details.start), e = new Date(details.end)
        startDate.value = s
        startTime.value = D.hm(s)
        endDate.value = details.allDay ? D.addDays(e, -1) : e
        endTime.value = D.hm(e)
        rule = details.repeat || R.empty()
        ruleLoaded = rule
        ruleKept = !!details.repeat && details.repeat.editable === false
        preset = R.presetOf(rule, s)
        calendarBox.select(details.calendarId)
        guestField.text = ""
        creatingMeet = false; savingAfterMeet = false; noMeet = false
        location.text = details.location
        guests = details.attendees.map(a => a.email)
        const had = {}
        for (const a of details.attendees) if (a.role !== "REQ-PARTICIPANT") had[a.email] = a.role
        roles = had
        const names = {}
        for (const a of details.attendees) if (a.name) names[a.email] = a.name
        knownNames = names
        meet = details.meet || ""
        originalMeet = meet
        reminders = (details.reminders || []).slice(); remindersOwn = !stillUsual(reminders, details.calendarId, details.allDay)
        travel = details.travel || 0
        was = blank(details); was.travel = travel; was.reminders = JSON.stringify(reminders)
        extra.v = blank(details)
        extra.unfolded = !!details.eventColor || (details.tags || []).length > 0 || was.cls !== "PUBLIC" || was.status !== "CONFIRMED" || was.focus
        slotNote = ""
        slotSearching = false
        // the Meet line Plume wrote stays out of the notes: the Meet row shows it
        setNotes(meet ? details.description.split("\n").filter(l => l.trim() !== "Orneos Meet : " + meet).join("\n").trim()
                      : details.description)
        open()
        title.forceActiveFocus()
    }

    // « Dupliquer » / « Copier dans mon agenda »: the same event, new, in my calendar; a copy of someone else's
    // event (read-only calendar, invitation) leaves its guests and its Meet behind
    function openDuplicate(details) {
        const theirs = !!details.readonly || !!details.canRespond
        openEdit(details)
        info = { eventId: 0, calendarId: newCalendar(), rid: "", recurring: false }
        was = {}
        reminders = reminders.map(r => Object.assign({}, r, { index: -1 }))
        calendarBox.select(newCalendar())
        if (details.rid && details.recurring) {     // one occurrence copied: not the whole series
            rule = R.empty(); ruleLoaded = rule; ruleKept = false; preset = "none"
        }
        if (theirs) {
            guests = []
            roles = ({})
            originalMeet = ""
        }
    }

    function fields() {
        let start, end
        if (allDaySwitch.checked) {
            start = D.iso(startDate.value)
            end = D.iso(D.addDays(endDate.value < startDate.value ? startDate.value : endDate.value, 1))
        } else {
            const s = D.withTime(startDate.value, startTime.value)
            let e = D.withTime(endDate.value, endTime.value)
            if (e < s)
                e = new Date(s.getTime() + 3600000)
            start = D.isoLocal(s)
            end = D.isoLocal(e)
        }
        // the links go back at the end, each mail with the line that says what it is (read on the web, a phone)
        const kept = linked.map(l => (l.kind === "mail" ? plume.t.event_from_mail.replace("%1", l.title) + "\n" : "") + l.url)
        let description = [notes.text.trim()].concat(kept).filter(x => x).join("\n\n")
        let place = location.text
        if (originalMeet && originalMeet !== meet) {
            // the link taken away goes from everywhere Plume or another app wrote it
            description = description.split("\n").filter(l => l.indexOf(originalMeet) === -1).join("\n").trim()
            if (place.indexOf(originalMeet) !== -1) place = place.replace(originalMeet, "").trim()
        }
        if (meet && description.indexOf(meet) === -1 && place.indexOf(meet) === -1)
            description = (description ? description + "\n\n" : "") + "Orneos Meet : " + meet
        const names = {}
        for (const g of guests) { const n = guestName(g); if (n !== g) names[g] = n }
        // a weekly or "2nd Tuesday" rule follows a start moved to another day
        let wanted = preset === "WEEKLY" || preset === "MONTHLY_NTH" ? R.fromPreset(preset, startValue, rule) : rule
        const plainRule = x => JSON.stringify([x.freq || "", x.interval || 1, (x.byday || []).slice().sort(), x.monthly || "day",
                                               x.monthly === "weekday" ? x.nth || 0 : 0, x.count || 0, x.until || ""])
        const unchanged = !!info.eventId && plainRule(wanted) === plainRule(ruleLoaded)
        const r = preset === "keep" || ruleKept || unchanged ? { keep: true } : Object.assign({}, wanted)
        // of the other fields, only what changed is written: what another app keeps in the event stays as it was
        const other = {}
        for (const k of Object.keys(extra.v))
            if (JSON.stringify(extra.v[k]) !== JSON.stringify(was[k])) other[k] = extra.v[k]
        if (other.attach) other.attach = other.attach.map(x => ({ url: x.url, name: x.name, type: x.type, id: x.id }))
        if (travel !== (was.travel || 0)) other.travel = allDaySwitch.checked ? 0 : travel
        if (JSON.stringify(reminders) !== was.reminders) other.reminders = reminders
        return Object.assign(other, {
            eventId: info.eventId || 0, rid: info.rid || "", calendarId: calendarBox.currentValue,
            title: title.text, allDay: allDaySwitch.checked, start: start, end: end,
            repeat: r, location: place, description: description, meet: meet,
            attendees: guests, guestNames: names, roles: guests.reduce((o, g) => { o[g] = roles[g] || "REQ-PARTICIPANT"; return o }, {})
        })
    }

    function save() {
        if (!allDaySwitch.checked) { startTime.commit(); endTime.commit() }     // the hour being typed counts
        if (endInvalid) {
            endDate.forceActiveFocus()
            return
        }
        // a guest typed and not yet added (no Enter): invited too, never dropped in silence
        if (guestField.text.trim() && !guestField.add(guestField.text)) {
            guestField.forceActiveFocus()
            return
        }
        // the Meet link is on its way: saved as soon as it is there, not without it
        if (creatingMeet) {
            savingAfterMeet = true
            return
        }
        const f = fields()
        if (!f.title.trim())
            f.title = plume.t.untitled
        const place = location.text.trim().slice(0, 120)
        if (place && travel > 0 && agenda.web.trip(place) !== travel) {        // proposed the next time one goes there
            const trips = Object.assign({}, agenda.web.prefs.trips)
            trips[place] = travel
            agenda.web.setPref("trips", trips)
        }
        saveRequested(f, !!info.eventId && !!info.recurring && !!info.rid)
        close()
    }

    Connections {
        target: ornis
        function onAnswered(id, kind, value) {
            if (id !== editor.ornisRequest) return
            editor.ornisRequest = -1
            if (kind === "mailEvent" && value) {
                // read from a mail: the title, the link already in the notes are kept; its date, place, and notes added
                const keepTitle = title.text, keepNotes = notes.text
                editor.fill(Object.assign({}, value, { notes: "" }))
                if (keepTitle && !value.title) title.text = keepTitle
                if (value.notes) notes.text = [value.notes, keepNotes].filter(x => x).join("\n\n")
                else notes.text = keepNotes
                if (value.none) editor.ornisError = plume.t.ornis_no_event
            } else {
                editor.fill(value)
            }
            describeField.text = ""
            title.forceActiveFocus()
        }
        function onFailed(id, kind, text) {
            if (id !== editor.ornisRequest) return
            editor.ornisRequest = -1
            editor.ornisError = text
        }
    }

    Connections {
        target: agenda
        function onMeetCreated(url) {
            if (!editor.creatingMeet)          // asked by the quick creation, or for an event closed since
                return
            editor.creatingMeet = false
            if (url)
                editor.meet = url
            else
                plume.toast(plume.t.meet_failed)
            const go = editor.savingAfterMeet && !!url
            editor.savingAfterMeet = false
            if (go && editor.opened) editor.save()
        }
    }

    // new event: describe it, Ornis fills the form
    Rectangle {
        visible: !editor.info.eventId
        Layout.fillWidth: true
        implicitHeight: describeRow.implicitHeight + 12
        radius: 8
        color: theme.c.tint
        RowLayout {
            id: describeRow
            anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: 12; anchors.rightMargin: 6
            spacing: 8
            Icon { name: "ornis"; size: 26; color: theme.c.accent }
            TextField {
                id: describeField
                visible: editor.ornisRequest < 0
                Layout.fillWidth: true
                background: null
                placeholderText: editor.ornisError || plume.t.ornis_event_ph
                placeholderTextColor: editor.ornisError ? theme.c.danger : theme.c.muted
                color: theme.c.text
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                selectByMouse: true
                onAccepted: editor.describe(text)
            }
            // Ornis at work: what was asked stays in sight, with the thinking dots
            ColumnLayout {
                visible: editor.ornisRequest >= 0
                Layout.fillWidth: true
                Layout.topMargin: 6; Layout.bottomMargin: 6
                spacing: 4
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: "« " + describeField.text.trim() + " »"
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: theme.c.text
                }
                OrnisThinking { visible: editor.ornisRequest >= 0; text: plume.t.ornis_event_working }
            }
            OButton {
                visible: editor.ornisRequest >= 0
                kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 12
                tip: plume.t.cancel
                onClicked: { ornis.cancel(editor.ornisRequest); editor.ornisRequest = -1; describeField.forceActiveFocus() }
            }
            OButton {
                visible: editor.ornisRequest < 0 && describeField.text.trim() !== ""
                kind: "quiet"; height_: 28; iconName: "arrow"; implicitWidth: 28
                tip: plume.t.ornis_event_go
                onClicked: editor.describe(describeField.text)
            }
            // said aloud: written in the box, then Ornis fills the event at once
            DictateButton {
                visible: editor.ornisRequest < 0 && !!ornis.voice && ornis.voice.available
                Layout.alignment: Qt.AlignVCenter
                onSaid: text => {
                    describeField.text = (describeField.text.trim() + " " + text).trim()
                    editor.describe(describeField.text)
                }
                onProblem: text => { editor.ornisError = text; describeField.forceActiveFocus() }
            }
        }
    }

    OTextField {
        id: title
        Layout.fillWidth: true
        plain: true
        placeholderText: plume.t.event_title_ph
        font.pixelSize: 24
        font.weight: Font.Bold
        onAccepted: editor.save()
    }

    Shortcut {
        sequences: ["Ctrl+Return", "Ctrl+Enter"]
        enabled: editor.opened && !editor.asking
        onActivated: editor.save()
    }

    component WhenLabel: Text {
        textFormat: Text.PlainText
        Layout.preferredWidth: 64
        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
        color: theme.c.muted
    }
    Rectangle {
        Layout.fillWidth: true
        Layout.topMargin: 4
        implicitHeight: when.implicitHeight + 24
        radius: 10
        color: theme.c.bg
        border.width: 1; border.color: theme.c.hairline
    ColumnLayout {
        id: when
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
        spacing: 10
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        WhenLabel { text: plume.t.starts }
        DateField { id: startDate; Layout.fillWidth: true; onValueChanged: editor.slide() }
        TimeField {
            id: startTime
            visible: !allDaySwitch.checked
            onValueChanged: editor.slide()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        WhenLabel { text: plume.t.ends }
        DateField { id: endDate; Layout.fillWidth: true; onValueChanged: { editor.measure(); freeBusyTimer.restart() } }
        TimeField { id: endTime; visible: !allDaySwitch.checked; onValueChanged: { editor.measure(); freeBusyTimer.restart() } }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 16
        OSwitch {
            id: allDaySwitch
            text: plume.t.all_day
            // the reminders follow: "10 minutes before" becomes "the day before at 9:00", and back
            onCheckedChanged: editor.measure()
            onToggled: {
                if (!editor.remindersOwn) editor.reminders = editor.usual(calendarBox.currentValue, checked)
                else {
                    const seen = []
                    editor.reminders = editor.reminders.map(r => r.at || r.end ? r : Object.assign({}, r, { before: parseInt(R.convert(String(r.before), checked)), index: -1 }))
                        .filter(r => { const k = [r.before, r.at, r.end].join("|"); return seen.indexOf(k) < 0 && seen.push(k) })
                }
                if (!editor.info.eventId) extra.set("free", checked)
            }
        }
        Item { Layout.fillWidth: true }
        OComboBox {
            id: repeat
            Layout.preferredWidth: 260
            Accessible.name: plume.t.repeat
            model: R.presets(editor.startValue, Qt.locale(plume.locale), plume.t, editor.preset === "keep")
            currentIndex: Math.max(0, model.findIndex(m => m.value === editor.preset))
            onActivated: index => editor.setPreset(model[index].value)
        }
    }
    Text {
        id: endWarning
        textFormat: Text.PlainText
        visible: editor.endInvalid
        Layout.fillWidth: true
        text: plume.t.end_before_start
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
        color: theme.c.danger
    }
    // custom: every N days/weeks/months/years, which days, which day of the month
    ColumnLayout {
        visible: editor.preset === "custom"
        Layout.fillWidth: true
        spacing: 8
        RowLayout {
            spacing: 8
            WhenLabel { text: plume.t.rep_every }
            Stepper {
                from: 1; to: 99
                value: editor.rule.interval || 1
                onEdited: v => editor.setRule({ interval: v })
            }
            OComboBox {
                Layout.preferredWidth: 150
                model: ["DAILY", "WEEKLY", "MONTHLY", "YEARLY"].map(v => ({ text: plume.t["rep_unit_" + v], value: v }))
                currentIndex: Math.max(0, ["DAILY", "WEEKLY", "MONTHLY", "YEARLY"].indexOf(editor.rule.freq))
                onActivated: index => {
                    const freq = model[index].value
                    editor.setRule({ freq: freq, byday: freq === "WEEKLY" ? [R.dayCode(editor.startValue)] : [],
                                     monthly: "day", nth: 0 })
                }
            }
        }
        Row {
            visible: editor.rule.freq === "WEEKLY"
            Layout.leftMargin: 72
            spacing: 6
            Repeater {
                model: R.DAYS
                AbstractButton {
                    id: dayToggle
                    required property string modelData
                    readonly property bool on: (editor.rule.byday || []).indexOf(modelData) >= 0
                    width: 34; height: 34
                    hoverEnabled: true
                    Accessible.role: Accessible.CheckBox
                    Accessible.checked: on
                    Accessible.name: Qt.locale(plume.locale).dayName(R.jsDay(modelData), Locale.LongFormat)
                    onClicked: {
                        let days = (editor.rule.byday || []).slice()
                        if (on) days = days.filter(d => d !== modelData)
                        else days.push(modelData)
                        if (!days.length) days = [R.dayCode(editor.startValue)]
                        editor.setRule({ byday: days })
                    }
                    background: Rectangle {
                        radius: 17
                        color: dayToggle.on ? theme.c.action : dayToggle.hovered ? theme.c.hover : "transparent"
                        border.width: dayToggle.on ? 0 : 1; border.color: theme.c.line
                    }
                    contentItem: Text {
                        textFormat: Text.PlainText
                        text: Qt.locale(plume.locale).dayName(R.jsDay(dayToggle.modelData), Locale.NarrowFormat).toUpperCase()
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                        color: dayToggle.on ? theme.c.actionText : theme.c.text
                    }
                }
            }
        }
        OComboBox {
            visible: editor.rule.freq === "MONTHLY"
            Layout.leftMargin: 72
            Layout.preferredWidth: 260
            readonly property int nth: R.nthOf(editor.startValue) > 4 ? -1 : R.nthOf(editor.startValue)
            model: [{ text: plume.t.rep_month_day.replace("%1", editor.startValue.getDate()), value: "day" },
                    { text: plume.t.rep_month_nth.replace("%1", R.nthText(nth, plume.t))
                                                .replace("%2", Qt.locale(plume.locale).dayName(editor.startValue.getDay(), Locale.LongFormat)), value: "weekday" }]
            currentIndex: editor.rule.monthly === "weekday" ? 1 : 0
            onActivated: index => editor.setRule({ monthly: model[index].value, nth: index === 1 ? nth : 0 })
        }
    }
    // the end of a repetition: never, on a date, after N times
    RowLayout {
        visible: editor.preset !== "none" && editor.preset !== "keep"
        Layout.fillWidth: true
        spacing: 8
        WhenLabel { text: plume.t.rep_end }
        OComboBox {
            id: endKind
            Layout.preferredWidth: 170
            model: [{ text: plume.t.rep_end_never, value: "never" }, { text: plume.t.rep_end_on, value: "until" },
                    { text: plume.t.rep_end_after, value: "count" }]
            currentIndex: editor.rule.count > 0 ? 2 : editor.rule.until ? 1 : 0
            onActivated: index => {
                const kind = model[index].value
                if (kind === "never") editor.setRule({ count: 0, until: "" })
                else if (kind === "until") editor.setRule({ count: 0, until: D.iso(D.addMonths(editor.startValue, 3)) })
                else editor.setRule({ until: "", count: 10 })
            }
        }
        DateField {
            id: untilField
            visible: !!editor.rule.until && !(editor.rule.count > 0)
            Layout.fillWidth: true
            // set by hand, not bound: a date picked in it would cut the binding, and the next event show it
            Connections {
                target: editor
                function onRuleChanged() {
                    if (editor.rule.until && D.iso(untilField.value) !== editor.rule.until)
                        untilField.value = new Date(editor.rule.until + "T00:00")
                }
            }
            onValueChanged: if (visible && D.iso(value) !== editor.rule.until) editor.setRule({ until: D.iso(value) })
        }
        Stepper {
            visible: editor.rule.count > 0
            from: 1; to: 999
            value: editor.rule.count || 10
            onEdited: v => editor.setRule({ count: v })
        }
        Text {
            textFormat: Text.PlainText
            visible: editor.rule.count > 0
            text: plume.t.rep_times_unit
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: theme.c.muted
        }
        Item { Layout.fillWidth: true }
    }
    Text {
        textFormat: Text.PlainText
        visible: editor.preset !== "none"
        Layout.fillWidth: true
        text: R.describe(editor.preset === "keep" ? { freq: "x", editable: false } : editor.rule, editor.startValue, Qt.locale(plume.locale), plume.t)
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: theme.c.muted
    }
    }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { name: "calendar"; size: 18; color: theme.c.muted }
        OComboBox {
            id: calendarBox
            Layout.fillWidth: true
            model: agenda.calendars.filter(c => !c.readonly).map(c => ({ text: c.label, value: c.id, color: c.color }))
            onActivated: if (!editor.remindersOwn && !editor.info.eventId) editor.reminders = editor.usual(currentValue, allDaySwitch.checked)
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { name: "pin"; size: 18; color: theme.c.muted }
        PlaceField { id: location; Layout.fillWidth: true; placeholderText: plume.t.location_ph }
        // the time to go there: kept before the event, on the grid too
        OButton {
            id: tripButton
            readonly property int usual: { agenda.web.rev; return agenda.web.trip(location.text) }
            visible: !allDaySwitch.checked && !editor.meet && (editor.travel > 0 || location.text.trim() !== "")
            kind: editor.travel > 0 ? "secondary" : "quiet"
            height_: 38; iconName: "clock"; iconSize: 15
            text: editor.travel > 0 ? W.t("trip") + ", " + W.durLong(editor.travel) : W.t("addTrip")
            onClicked: tripMenu.open()
            OMenu {
                id: tripMenu
                heading: W.t("tripLong")
                x: parent.width - width; y: parent.height + 4
                Repeater {
                    model: [tripButton.usual].concat([5, 10, 15, 20, 30, 45, 60, 90, 120].filter(m => m !== tripButton.usual)).filter(m => m > 0)
                    OMenuItem { required property int modelData; text: W.durLong(modelData); iconName: editor.travel === modelData ? "check" : modelData === tripButton.usual ? "history" : ""; onTriggered: editor.travel = modelData }
                }
                OMenuItem { visible: editor.travel > 0; height: visible ? implicitHeight : 0; text: W.t("noTrip"); iconName: "close"; onTriggered: editor.travel = 0 }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { name: "video"; size: 18; color: theme.c.muted }
        OButton {
            visible: !editor.meet
            kind: "accent"
            enabled: !editor.creatingMeet
            text: editor.creatingMeet ? "…" : plume.t.add_meet
            onClicked: { editor.creatingMeet = true; agenda.createMeet(title.text) }
        }
        Text {
            textFormat: Text.PlainText
            visible: !!editor.meet
            Layout.fillWidth: true
            text: editor.meet
            elide: Text.ElideMiddle
            font.family: "JetBrains Mono"; font.pixelSize: 12
            color: theme.c.accent
        }
        OButton { visible: !!editor.meet; kind: "quiet"; iconName: "close"; iconSize: 16; height_: 28; implicitWidth: 28; tip: plume.t.delete; onClicked: { editor.meet = ""; editor.noMeet = true } }
        Item { Layout.fillWidth: !editor.meet }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 10; name: "people"; size: 18; color: theme.c.muted }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            Flow {
                Layout.fillWidth: true
                visible: editor.guests.length > 0
                spacing: 6
                Repeater {
                    model: editor.guests
                    Rectangle {
                        id: guestPill
                        required property string modelData
                        required property int index
                        readonly property string role: editor.roles[modelData] || "REQ-PARTICIPANT"
                        readonly property string said: (editor.roleWords[role] || ["", ""])[1]
                        readonly property bool opt: role === "OPT-PARTICIPANT" || role === "NON-PARTICIPANT"
                        height: 30; radius: 15
                        width: guestRow.implicitWidth + 16
                        color: opt ? "transparent" : theme.c.hover
                        border.width: opt ? 1 : 0; border.color: theme.c.line
                        Row {
                            id: guestRow
                            anchors.centerIn: parent
                            spacing: 6
                            // a click on the name: expected, optional, who leads, for information
                            AbstractButton {
                                id: guestToggle
                                anchors.verticalCenter: parent.verticalCenter
                                hoverEnabled: true
                                Accessible.name: guestPill.modelData
                                ToolTip.visible: hovered
                                ToolTip.delay: 450
                                ToolTip.text: guestPill.modelData
                                onClicked: roleMenu.open()
                                OMenu {
                                    id: roleMenu
                                    y: guestPill.height + 2; heading: W.t("roleW")
                                    Repeater {
                                        model: Object.keys(editor.roleWords)
                                        OMenuItem {
                                            required property string modelData
                                            text: W.t(editor.roleWords[modelData][0]); iconName: guestPill.role === modelData ? "check" : ""
                                            onTriggered: editor.roles = Object.assign({}, editor.roles, { [guestPill.modelData]: modelData })
                                        }
                                    }
                                }
                                background: null
                                contentItem: Text {
                                    text: editor.guestName(guestPill.modelData) + (guestPill.said ? " · " + W.t(guestPill.said) : "")
                                    textFormat: Text.PlainText
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.underline: guestToggle.hovered
                                    color: guestPill.opt ? theme.c.muted : theme.c.text
                                }
                            }
                            OButton {
                                anchors.verticalCenter: parent.verticalCenter
                                kind: "quiet"; iconName: "close"; iconSize: 12; height_: 20; implicitWidth: 20
                                tip: plume.t.delete
                                onClicked: { const g = editor.guests.slice(); g.splice(guestPill.index, 1); editor.guests = g }
                            }
                        }
                    }
                }
            }
            OTextField {
                id: guestField
                Layout.fillWidth: true
                placeholderText: plume.t.guests_ph
                property var hits: text.length > 0 ? people.suggest(text) : []
                property string wrong              // typed, but no address: kept, and said
                property int picked: 0             // the suggestion Enter takes (↑ ↓)
                onTextChanged: { wrong = ""; picked = 0 }
                // one address or a pasted list (« Inès <ines@…>; marc@… »); false when something in it is none
                function add(typed) {
                    const pattern = /[^\s<>,;:"'()]+@[^\s<>,;:"'()]+\.[^\s<>,;:"'().]{2,}/g
                    const found = (String(typed).toLowerCase().match(pattern) || [])
                    const list = editor.guests.slice()
                    for (const email of found) if (list.indexOf(email) < 0) list.push(email)
                    if (list.length !== editor.guests.length) {
                        editor.guests = list
                        if (agenda.web.prefs.meet && !editor.meet && !editor.noMeet && !editor.creatingMeet) { editor.creatingMeet = true; agenda.createMeet(title.text) }
                    }
                    // what is left once the addresses and the names before them are gone
                    const rest = String(typed).split(/[,;\n]+/).map(x => x.trim()).filter(x => x && !(x.toLowerCase().match(pattern) || []).length).join(", ")
                    text = rest
                    wrong = rest
                    return !rest
                }
                function complete(text) { return /^[^\s<>,;]+@[^\s<>,;]+\.[^\s<>,;]{2,}$/.test(text.trim()) }
                onAccepted: if (text.trim()) add(hits.length && (!complete(text) || picked > 0) ? hits[Math.min(picked, hits.length - 1)].email : text)
                Keys.onDownPressed: if (hits.length) picked = (picked + 1) % hits.length
                Keys.onUpPressed: if (hits.length) picked = (picked + hits.length - 1) % hits.length
                Keys.onPressed: event => {
                    if (event.key === Qt.Key_Comma || event.key === Qt.Key_Semicolon) { if (text.trim()) add(text); event.accepted = true }
                }
                Popup {
                    y: guestField.height + 4
                    width: guestField.width
                    visible: guestField.activeFocus && guestField.hits.length > 0
                    padding: 4
                    background: Rectangle { radius: 10; color: theme.c.overlay; border.width: 1; border.color: theme.c.overlayLine }
                    contentItem: Column {
                        Repeater {
                            model: guestField.hits
                            AbstractButton {
                                id: hit
                                required property var modelData
                                required property int index
                                width: guestField.width - 8; height: 40
                                hoverEnabled: true
                                onClicked: guestField.add(modelData.email)
                                background: Rectangle { radius: 6; color: hit.hovered || hit.index === guestField.picked ? theme.c.hover : "transparent" }
                                contentItem: Row {
                                    spacing: 10; leftPadding: 8
                                    Rectangle {
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: 26; height: 26; radius: 13; color: theme.c.tint
                                        Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: hit.modelData.initials; font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold; color: theme.c.tintText }
                                    }
                                    Column {
                                        anchors.verticalCenter: parent.verticalCenter
                                        Text { textFormat: Text.PlainText; text: hit.modelData.name; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text }
                                        Text { textFormat: Text.PlainText; text: hit.modelData.email; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    Text {
        visible: guestField.wrong !== ""
        Layout.fillWidth: true
        Layout.leftMargin: 28
        text: plume.t.guest_wrong.replace("%1", guestField.wrong)
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
        color: theme.c.danger
    }
    // availability: one bar per guest of the cloud, the event's slot outlined
    ColumnLayout {
        visible: editor.guests.length > 0 && editor.freeBusy.some(p => p.known)
        Layout.fillWidth: true
        Layout.leftMargin: 28
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: plume.t.availability
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.6
                color: theme.c.muted
            }
            Text {
                textFormat: Text.PlainText
                text: Math.floor(editor.viewFrom / 60) + " h – " + Math.ceil(editor.viewTo / 60) + " h"
                font.family: "JetBrains Mono"; font.pixelSize: 11
                color: theme.c.faint
            }
        }
        Repeater {
            model: editor.freeBusy
            RowLayout {
                id: fbRow
                required property var modelData
                Layout.fillWidth: true
                spacing: 10
                Text {
                    Layout.preferredWidth: 140
                    text: editor.guestName(fbRow.modelData.email)
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: fbRow.modelData.known ? theme.c.text : theme.c.muted
                }
                Rectangle {
                    id: bar
                    visible: fbRow.modelData.known
                    Layout.fillWidth: true
                    implicitHeight: 16
                    radius: 4
                    color: theme.c.hover
                    readonly property real scale: width / Math.max(1, editor.viewTo - editor.viewFrom)
                    Repeater {
                        model: fbRow.modelData.busy
                        Rectangle {
                            required property var modelData
                            readonly property int from: Math.max(editor.viewFrom, modelData[0])
                            readonly property int to: Math.min(editor.viewTo, modelData[1])
                            visible: to > from
                            x: (from - editor.viewFrom) * bar.scale
                            width: Math.max(2, (to - from) * bar.scale)
                            height: parent.height
                            radius: 4
                            color: editor.busyNow.indexOf(fbRow.modelData.email) >= 0 && modelData[0] < editor.slotTo && modelData[1] > editor.slotFrom
                                   ? theme.c.saffron : theme.c.faint
                        }
                    }
                    Rectangle {
                        x: (Math.max(editor.viewFrom, editor.slotFrom) - editor.viewFrom) * bar.scale
                        width: Math.max(2, (Math.min(editor.viewTo, editor.slotTo) - Math.max(editor.viewFrom, editor.slotFrom)) * bar.scale)
                        height: parent.height
                        radius: 4
                        color: "transparent"
                        border.width: 2; border.color: theme.c.accent
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: !fbRow.modelData.known
                    Layout.fillWidth: true
                    text: plume.t.availability_unknown
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: theme.c.muted
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                Layout.fillWidth: true
                text: editor.slotNote || (editor.busyNow.length ? plume.t.availability_busy.replace("%1", editor.busyNow.map(e => editor.guestName(e)).join(", "))
                                                               : plume.t.availability_free)
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium
                color: editor.busyNow.length && !editor.slotNote ? theme.c.saffronInk : theme.c.okInk
            }
            OButton {
                visible: editor.busyNow.length > 0 || editor.slotSearching
                kind: "secondary"
                height_: 28
                enabled: !editor.slotSearching
                text: editor.slotSearching ? plume.t.slot_searching : plume.t.slot_find
                onClicked: editor.findSlot()
            }
        }
    }
    // reminders: one pill each, then « Ajouter un rappel »
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 9; name: "clock"; size: 18; color: theme.c.muted }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: editor.reminders
                Rectangle {
                    id: alarmPill
                    required property var modelData
                    required property int index
                    height: 34; radius: 17
                    width: alarmRow.implicitWidth + 18
                    color: theme.c.hover
                    function put(x) { const at = index; editor.remindersOwn = true; editor.reminders = editor.reminders.map((r, i) => i === at ? Object.assign({}, r, x, { index: -1 }) : r) }
                    Row {
                        id: alarmRow
                        anchors.centerIn: parent
                        spacing: 4
                        AbstractButton {
                            id: alarmText
                            anchors.verticalCenter: parent.verticalCenter
                            leftPadding: 4
                            hoverEnabled: true
                            Accessible.name: W.alarmText(alarmPill.modelData, allDaySwitch.checked)
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            onClicked: pillMenu.open()
                            contentItem: Txt { text: W.alarmText(alarmPill.modelData, allDaySwitch.checked); font.pixelSize: 13; font.underline: alarmText.hovered || alarmText.visualFocus; wrapMode: Text.NoWrap }
                            OMenu {
                                id: pillMenu
                                y: alarmPill.height + 2
                                OMenuItem { visible: !agenda.web.settings.alarmType; height: visible ? implicitHeight : 0; text: W.t("byNotif"); iconName: alarmPill.modelData.action === "DISPLAY" ? "check" : "bell"; onTriggered: alarmPill.put({ action: "DISPLAY" }) }
                                OMenuItem { visible: !agenda.web.settings.alarmType; height: visible ? implicitHeight : 0; text: W.t("byEmail"); iconName: alarmPill.modelData.action === "EMAIL" ? "check" : "mail"; onTriggered: alarmPill.put({ action: "EMAIL" }) }
                                OMenuItem { text: W.t("changeIt"); iconName: "edit"; onTriggered: { alarmDialog.at = alarmPill.index; alarmDialog.show(allDaySwitch.checked, editor.startValue, alarmPill.modelData) } }
                            }
                        }
                        OButton {
                            anchors.verticalCenter: parent.verticalCenter
                            kind: "quiet"; iconName: "close"; iconSize: 12; height_: 22; implicitWidth: 22
                            tip: plume.t.alarm_remove
                            onClicked: { const a = editor.reminders.slice(); a.splice(alarmPill.index, 1); editor.remindersOwn = true; editor.reminders = a }
                        }
                    }
                }
            }
            OButton {
                id: addAlarm
                kind: "quiet"
                height_: 34
                iconName: "plus"
                text: editor.reminders.length ? plume.t.alarm_add_more : plume.t.alarm_add
                onClicked: alarmMenu.open()
                function add(reminder) { editor.remindersOwn = true; editor.reminders = editor.reminders.concat([reminder]).sort((a, b) => b.before - a.before) }
                OMenu {
                    id: alarmMenu
                    y: addAlarm.height + 4
                    Repeater {
                        model: (allDaySwitch.checked ? R.ALL_DAY : R.TIMED).filter(m => !editor.reminders.some(r => !r.at && !r.end && r.before === m))
                        OMenuItem {
                            required property int modelData
                            text: W.alarmText(modelData, allDaySwitch.checked)
                            onTriggered: addAlarm.add({ before: modelData, end: false, at: "", action: editor.usualAction, index: -1 })
                        }
                    }
                    OMenuItem { text: W.t("otherReminder"); iconName: "settings"; onTriggered: { alarmDialog.at = -1; alarmDialog.show(allDaySwitch.checked, editor.startValue, null) } }
                }
            }
        }
        AlarmDialog {
            id: alarmDialog
            property int at: -1
            onPicked: (reminder, old) => {
                if (at < 0) { addAlarm.add(reminder); return }
                editor.remindersOwn = true
                editor.reminders = editor.reminders.map((r, i) => i === at ? reminder : r)
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 10
        Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 12; name: "draft"; size: 18; color: theme.c.muted }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            // what it comes from (a mail…): a click opens it, × takes the link away
            Repeater {
                model: editor.linked
                AbstractButton {
                    id: linkChip
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    implicitHeight: 36
                    hoverEnabled: true
                    onClicked: plume.openUrl(modelData.url)
                    Accessible.name: modelData.title
                    background: Rectangle { radius: 8; color: linkChip.hovered ? theme.c.hover : theme.c.bg; border.width: 1; border.color: theme.c.hairline }
                    contentItem: RowLayout {
                        spacing: 8
                        Icon { Layout.leftMargin: 10; name: linkChip.modelData.icon; size: 16; color: theme.c.accent }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: linkChip.modelData.title
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: theme.c.text
                        }
                        OButton {
                            kind: "quiet"; height_: 26; implicitWidth: 26; iconName: "close"; iconSize: 11
                            tip: plume.t.link_remove
                            onClicked: editor.linked = editor.linked.filter((l, i) => i !== linkChip.index)
                        }
                    }
                }
            }
            OTextArea { id: notes; Layout.fillWidth: true; Layout.preferredHeight: 96; placeholderText: plume.t.notes_ph }
        }
    }
    MoreFields {
        id: extra
        Layout.fillWidth: true
        allDay: allDaySwitch.checked
        title: title.text
        guests: editor.guests.length > 0
        onSaid: text => plume.toast(text)
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: plume.t.cancel; onClicked: editor.close() },
        OButton { kind: "primary"; text: plume.t.save; tip: "(Ctrl+Enter)"; enabled: !editor.endInvalid && !editor.savingAfterMeet; onClicked: editor.save() }
    ]
}
