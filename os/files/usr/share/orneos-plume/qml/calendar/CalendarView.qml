// Agenda module, the same app as in the browser (nextcloud/apps/orneos_agenda): on the side the search, the month, the pages
// and the calendars, the account at its foot; on the right the header (what is shown, how full it is, the sentence that
// writes an event, the horizon), then the day, week, month, year, schedule or team.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "../components/keys.js" as KeyNames
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: view
    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)
    property date anchor: new Date()
    property string mode: "week"                // day, week, month, year, planning or team
    property bool tray: false                   // « À placer » beside the grid
    property real covered: 0                    // what Ornis hides at the right, laid over a small window
    property alias editor: editor
    property alias card: card
    property alias replies: replyDialog
    property alias ornisAdd: ornisAdd
    property alias sharing: shareDialog
    property alias calSet: calSettings
    property alias following: followDialog
    property alias newCal: calDialog
    property alias importing: importDialog
    property alias quick: quick
    property alias renamer: renamer
    property alias weekDialog: weekDialog
    property alias timeGrid: timeGrid
    color: c.bg

    readonly property bool weekends: agenda.web.settings.showWeekends !== false
    readonly property int firstDay: agenda.web.prefs.first          // 0: Sunday, 1: Monday, 6: Saturday
    function weekOf(d) { const a = D.startOfDay(d); return D.addDays(a, -((a.getDay() - (weekends ? firstDay : 1) + 7) % 7)) }
    readonly property date rangeStart: mode === "week" ? weekOf(anchor)
                                     : mode === "month" ? weekOf(D.startOfMonth(anchor))
                                     : mode === "planning" ? D.startOfDay(now) : D.startOfDay(anchor)
    readonly property int rangeDays: mode === "week" ? 7 : mode === "month" ? 42 : mode === "planning" ? agendaDays : 1
    // the days of the grid, one by one
    readonly property var gridDays: {
        const n = mode === "day" ? 1 : weekends ? 7 : 5, out = []
        for (let i = 0; i < n; ++i) out.push(D.iso(D.addDays(rangeStart, i)))
        return out
    }
    property int agendaDays: 60                 // the schedule grows as one scrolls down it
    onAnchorChanged: agendaDays = 60
    onModeChanged: {
        agendaDays = 60; selection = []; slot = null; moves = []
        if (agenda.web.prefs.start === "last") plume.setPref("cal_view", mode)
    }
    onVisibleChanged: if (visible) agenda.web.wake(); else card.close()
    Component.onCompleted: {
        // the view it opens on: the one chosen in the settings, else the last one
        const wanted = agenda.web.prefs.start, last = plume.prefs.cal_view || "week"
        mode = wanted && wanted !== "last" ? wanted : last === "agenda" ? "planning" : last
        if (visible) agenda.web.wake()
    }
    function go(where, day) {
        if (day) anchor = typeof day === "string" ? W.date(day) : day
        page = ""
        if (where !== "week" && where !== "day") { picks = null; tray = false }
        proposeFrom = ""
        query = ""; side.search.text = ""
        mode = where
    }
    property string proposeFrom: ""             // the page the panel was opened from: closing it goes back there
    property string page: ""                    // a page instead of the days: invites, polls, booking, offers, time, trash
    // ---- Ornis lightens the week: what it would move is shown on the grid, nothing moves before a yes ----
    property var moves: []
    property string movesSay: ""
    property int lightenJob: -1
    Connections {
        target: agenda.web
        function onOrnisSaid(number, answer) {
            if (number !== view.lightenJob) return
            view.lightenJob = -1
            view.moves = answer.moves || []
            view.movesSay = answer.say || (view.moves.length ? "" : W.t("lightenFine"))
        }
        function onOrnisFailed(number, phrase) { if (number === view.lightenJob) { view.lightenJob = -1; calToast.show(phrase) } }
        function onSaid(text) { calToast.show(text) }
    }
    function lighten() {
        if (mode !== "week") mode = "week"
        moves = []; movesSay = ""
        lightenJob = agenda.web.lighten(D.iso(rangeStart))
    }
    // offered once, in the week it is about
    readonly property int fullDays: {
        agenda.web.rev
        const said = plume.prefs.cal_calm || []
        if (!mailornis.ready || agenda.web.prefs.suggest === false || (mode !== "week" && mode !== "day")) return 0
        const a = D.iso(D.startOfWeek(anchor)), today = D.iso(now)
        if (W.plus(a, 6) < today || said.includes(a)) return 0
        return agenda.web.loads(a, 7).filter(x => x.load >= 390 && x.day >= today).length
    }
    function hush() { plume.setPref("cal_calm", (plume.prefs.cal_calm || []).concat(D.iso(D.startOfWeek(anchor))).slice(-12)) }
    function applyMoves(list) {
        const label = W.t(list.some(m => m.occ.others > 0) ? "adoptedTold" : "adopted")
        track(label, list.map(m => m.occ.eventId), () => {
            for (const m of list)
                agenda.save({ eventId: m.occ.eventId, calendarId: m.occ.calendarId, rid: m.occ.rid || "", scope: m.occ.recurring && m.occ.rid ? "this" : "all",
                              allDay: false, start: m.start, end: m.end })
        })
        moves = []; movesSay = ""
        calToast.show(label, plume.t.undo, () => view.undo(), 8)
    }
    // ---- proposing times: a page to send, chosen on the grid ----
    property var picks: null                    // [seconds], null: not proposing
    property int pickLength: 60
    function propose(form) {
        const f = form || {}, from = page
        pickLength = f.minutes || pickLength
        if (mode !== "week" && mode !== "day" || page !== "") go("week", f.day)
        else if (f.day) anchor = W.date(f.day)
        picks = f.picks || []
        proposeFrom = from
        proposePanel.open(f)
    }
    function openPage(name) { picks = null; tray = false; proposeFrom = ""; query = ""; side.search.text = ""; page = name }
    // « Trouver un moment » kept: the editor opens with everyone in it, only its title is missing
    function createMeeting(day, min, length, guests) {
        const from = new Date(W.date(day).getTime() + min * 60000)
        go("week", day)
        editor.openNew(from, false, new Date(from.getTime() + length * 60000))
        editor.guests = guests.slice()
    }
    /** « Trouver un moment »: the week of its guests side by side, and it moves where one clicks */
    function findTime(info, occ) {
        const me = (plume.profile.email || "").toLowerCase(), who = (info.attendees || []).filter(p => p.email !== me), names = {}
        who.forEach(p => names[p.email] = p.name || "")
        teamView.names = Object.assign({}, teamView.names, names)
        agenda.web.setPref("team", who.map(p => p.email).slice(0, 20))
        teamView.minutes = Math.max(15, Math.round((new Date(info.end) - new Date(info.start)) / 60000))
        teamView.moving = { eventId: info.eventId, rid: info.rid || "", key: occ.key || "", title: info.title || "", occ: occ }
        const from = new Date(info.start)
        go("team", from.getTime() > Date.now() ? from : new Date())
    }
    function togglePick(at) {
        const i = picks.indexOf(at)
        picks = i >= 0 ? picks.filter(x => x !== at) : picks.concat([at]).sort((a, b) => a - b)
    }
    // the tasks of Tâches due in the range, beside the events (Réglages); read again when the window comes back
    property int tasksRevision: 0
    Connections { target: Qt.application; function onStateChanged() { if (Qt.application.state === Qt.ApplicationActive) view.tasksRevision++ } }
    readonly property var items: {
        agenda.revision; tasksRevision
        const all = agenda.occurrences(D.iso(rangeStart), rangeDays)
        const events = agenda.web.settings.showDeclined ? all : all.filter(o => o.myStatus !== "DECLINED")
        return agenda.web.settings.showTasks === false ? events : events.concat(agenda.tasks(D.iso(rangeStart), rangeDays))
    }
    readonly property var toPlace: { tasksRevision; agenda.revision; return agenda.openTasks() }
    // an event brought to the screen and opened, from a page, the side, a notification
    function showEvent(occ) {
        if (occ.task) { taskMenu.show(occ, null); return }
        go(mode === "day" ? "day" : "week", occ.start ? new Date(occ.start) : null)
        shown.what = occ
        Qt.callLater(() => { if (occ.start && !occ.allDay) timeGrid.show(new Date(occ.start)); shown.restart() })
    }
    // its card beside it, once the week is drawn and scrolled
    Timer {
        id: shown
        property var what: null
        interval: 60
        onTriggered: openCard({ eventId: what.eventId, rid: what.rid || "", key: what.key || "", title: what.title || "", start: what.start, allDay: !!what.allDay, startTs: what.startTs, endTs: what.endTs },
                              view.blockOf(timeGrid, what.eventId, what.rid || ""))
    }
    function blockOf(item, id, rid) {
        for (const kid of Array.from(item.children || [])) {
            if (!kid.visible) continue
            if (kid.occ && kid.occ.eventId === id && (!rid || kid.occ.rid === rid)) return kid
            const found = blockOf(kid, id, rid)
            if (found) return found
        }
        return null
    }
    // an answer, at once: for one date or the series when it repeats and was answered before
    function answer(occ, status, note, counter) {
        const info = agenda.details(occ.eventId, occ.rid || ""), who = info.organizerName || info.organizer || ""
        const label = W.t({ ACCEPTED: "saidYes", TENTATIVE: "saidMaybe", DECLINED: "saidNo" }[status], { n: who })
        const write = rid => {
            track(label, [occ.eventId], () => agenda.answer(occ.eventId, rid, status, note || "", counter || ""))
            if (note && info.organizer)
                plume.compose(W.mailto([info.organizer], W.t("reSubject", { t: info.title || plume.t.untitled }), note))
            calToast.show(label, plume.t.undo, () => view.undo(), 6)
        }
        if (info.recurring && occ.rid && info.myStatus !== "NEEDS-ACTION")
            scope.ask(label, info.title || plume.t.untitled, which => write(which === "all" ? "" : occ.rid))
        else
            write("")
    }
    // tasks given their hour (Tâches writes it), « Annuler » a few seconds
    function placeTasks(list) {
        const mark = agenda.placeTasks(list)
        if (!mark) {                                // no Tâches here: the time is kept as an event
            if (list.some(x => x.minute < 0)) { calToast.show(plume.t.app_missing); return }      // another day, or no hour any more: only Tâches can
            const made = []
            for (const x of list) {
                const from = new Date(W.date(x.day).getTime() + x.minute * 60000)
                made.push(agenda.scheduleTask(x.title || "", D.isoLocal(from), D.isoLocal(new Date(from.getTime() + (x.minutes || 30) * 60000)), x.url || ""))
            }
            return
        }
        const label = list.length === 1 ? (list[0].minute === -2 ? W.t("taskFree") : list[0].minute < 0 ? W.t("dueNow", { d: W.dayName(list[0].day, true) }) : W.t("placedAt", { t: list[0].title, w: W.when(W.date(list[0].day).getTime() / 1000 + list[0].minute * 60, true) })) : W.n("placedN", list.length)
        let last = mark
        remember(label, () => agenda.unplaceTasks(last), () => { last = agenda.placeTasks(list) })
        calToast.show(label, plume.t.undo, () => view.undo(), 8)
        if (list.length === 1 && (mode === "week" || mode === "day") && gridDays.indexOf(list[0].day) < 0) anchor = W.date(list[0].day)
    }
    function confirm(title, text, action, danger, fn) {
        choice.ask(title, text, [{ id: "cancel", text: W.t("cancel") }, { id: "yes", text: action, kind: danger ? "danger" : "primary" }], fn)
    }
    // a vote closed: its event is written, shown where it falls
    Connections {
        target: agenda.web
        function onDone(what, value) {
            if (what !== "closePoll") return
            const at = new Date(value.ts * 1000)
            calToast.show(W.t("pollKept", { w: W.when(value.ts, true) }))
            view.go("week", at)
            Qt.callLater(() => timeGrid.show(at))
        }
    }
    function addWithOrnis(text) { ornisAdd.show(text) }
    // the search: events of a year back to two years ahead, the next ones first
    property string query: ""
    readonly property var found: { agenda.revision; return query.trim().length >= 2 ? agenda.search(query) : [] }

    function step(n) {
        anchor = mode === "month" ? D.addMonths(anchor, n) : mode === "year" ? new Date(anchor.getFullYear() + n, anchor.getMonth(), 1) : D.addDays(anchor, n * (mode === "week" ? 7 : 1))
    }
    property date now: new Date()
    Timer { interval: 30000; running: view.visible; triggeredOnStart: true; repeat: true; onTriggered: view.now = new Date() }
    // the menu of a calendar: rename and colour (mine, or followed), remove it
    property var menuCalendar: ({})
    function calendarMenu(cal, item) {
        menuCalendar = cal
        const p = item.mapToItem(view, 0, item.height + 2)
        calMenu.x = Math.min(p.x, view.width - calMenu.implicitWidth - 8)
        calMenu.y = p.y
        calMenu.open()
    }
    function removeCalendar(cal) {
        const own = !cal.shared && !cal.followed, gone = () => { agenda.deleteCalendar(cal.id); calToast.show(W.t(own ? "calDeleted" : cal.followed ? "unfollowed" : "calLeft", { n: cal.name })) }
        if (!own) { gone(); return }
        const shares = agenda.web.calendar(cal.id).shares
        view.confirm(W.t("delCal", { n: cal.name }), [W.n("delCalText", agenda.eventCount(cal.id)), shares.length ? W.t("delCalShared") : "", W.t("delCalKept", { n: 30 })].filter(x => x).join(" "), W.t("delete"), true, gone)
    }
    // the sentence added: on the grid at once, brought to the screen, « Annuler » for a few seconds
    function addNow(fields, open) {
        const label = plume.t.cal_pasted.replace("%1", fields.title || plume.t.untitled).replace("%2", whenOf({ start: fields.start, allDay: fields.allDay }))
        track(fields.title || plume.t.untitled, [], () => agenda.save(fields))
        calToast.show(label, plume.t.undo, () => view.undo(), 8)
        if (!fields.allDay && (mode === "week" || mode === "day"))
            timeGrid.show(new Date(fields.start))
        if (open) {
            const made = items.find(o => o.title === fields.title && o.start.slice(0, 16) === fields.start.slice(0, 16))
            if (made) openCard(made, null)
        }
    }
    function newEvent(when, allDay, until) { editor.openNew(when, allDay, until) }

    // ---- the selection, the clipboard and the quick creation ---------------------------------------------
    // A click on an empty slot selects it (where Ctrl+V pastes), a second one opens the quick creation; a click on
    // an event selects it (and opens its card), Ctrl+click adds one, Ctrl+A takes the whole range. Ctrl+C copies,
    // Ctrl+V pastes at the selected slot (else the same days in the range shown, else a week later), Ctrl+D
    // duplicates to the next day, Suppr deletes; each with « Annuler » (and Ctrl+Z).
    property var slot: null                    // {from, to, allDay, title, color}
    property var selection: []                 // occurrences
    readonly property var selectedKeys: { const o = {}; for (const e of selection) o[e.key] = true; return o }
    property var clip: null                    // {items, rangeStart}
    property double dismissedAt: 0             // a popup closed by this click: the click only closes it
    property var menuOcc: null
    property date menuWhen: new Date()
    property bool menuAllDay: false
    property Item menuItem: null
    onRangeStartChanged: { selection = []; slot = null }
    // the selected events as they are now (moved, renamed): the same keys in the new items
    onItemsChanged: if (selection.length) {
        const now = selection.map(e => items.find(i => i.key === e.key)).filter(e => !!e)
        if (now.length !== selection.length || now.some((e, i) => e !== selection[i]))
            selection = now
    }

    // a shortcut as this computer writes it: ⌘ on a Mac, Strg in German
    function k(text) { return Qt.platform.os === "osx" ? text.replace(/Ctrl\+/g, "⌘") : plume.lang === "de" ? text.replace(/Ctrl\+/g, "Strg+") : text }
    // the keyboard back to the view (a closed popup leaves it in its text field, which would keep Ctrl+Z)
    // (a moment later: a popup closing gives the keyboard back to what had it before it opened)
    function regainKeys() { takeKeys(); keysBack.restart() }
    Timer {
        id: keysBack
        interval: 160
        onTriggered: {
            if (renamer.visible) {
                if (renameField.activeFocus) return
                renameField.forceActiveFocus()
                if (renamer.occ && renameField.text === renamer.occ.title) renameField.selectAll()      // lost with the keyboard: what is typed replaces it
                return
            }
            view.takeKeys()
        }
    }
    // (nor from what opened meanwhile: « Nouvel agenda », then « Suivre par son lien », then « Importer »; a menu)
    function inPopup() {
        for (let it = view.Window.activeFocusItem; it; it = it.parent)
            if (it === view.Overlay.overlay) return true
        return false
    }
    function takeKeys() {
        if (plume.module === "calendar" && !inPopup() && !editor.visible && !renamer.visible && !quick.visible && !card.visible
                && !weekDialog.visible && !namePrompt.visible && !scope.visible)
            (mode === "month" ? monthView : timeGrid).forceActiveFocus()
    }
    function justDismissed() { return Date.now() - dismissedAt < 600 }
    function pickSlot(from, to, allDay) {
        if (justDismissed())
            return false
        selection = []
        slot = { from: from, to: to, allDay: allDay, title: "", color: "" }
        return true
    }
    function quickAt(from, to, allDay, anchorItem) {
        // the slot of the quick creation just closed by this click (a double click on it): opened again
        const same = slot !== null && slot.allDay === allDay && +slot.from === +from
        if ((justDismissed() && !same) || !anchorItem)
            return
        selection = []
        slot = { from: from, to: to, allDay: allDay, title: "", color: "" }
        quick.show(from, to, allDay, anchorItem, editor.newCalendar())
    }
    function slotAnchor() {
        return mode === "month" ? monthView.pickedCell : timeGrid.slotItem()
    }
    function select(occ) { selection = occ ? [occ] : []; slot = null }
    function toggle(occ) {
        if (occ.task)
            return
        card.close()
        slot = null
        selection = selectedKeys[occ.key] ? selection.filter(e => e.key !== occ.key) : selection.concat([occ])
    }
    // the days the grid shows (the Week view may hide the weekend)
    readonly property int shownDays: mode === "week" && !weekends ? 5 : rangeDays
    function selectAll() {
        slot = null
        const last = D.addDays(rangeStart, shownDays)
        selection = items.filter(e => !e.task && new Date(e.start) < last)
    }
    function copyables() { return selection.filter(e => !e.task) }
    function dayDiff(a, b) { return Math.round((D.startOfDay(b) - D.startOfDay(a)) / 86400000) }
    function whenOf(e) {
        const s = new Date(e.start)
        return D.capitalize(loc.toString(s, "ddd d MMM")) + (e.allDay ? "" : " " + D.hm(s))
    }
    // where an event lands: whole days later, then minutes later (the times of the day kept across a time change)
    function shifted(e, days, minutes) {
        const s = new Date(e.start), end = new Date(e.end)
        if (e.allDay) {
            const ns = D.addDays(D.startOfDay(s), days)
            return { start: D.iso(ns), end: D.iso(D.addDays(ns, Math.max(1, dayDiff(s, end)))) }
        }
        const ns = new Date(D.addDays(s, days).getTime() + minutes * 60000)
        return { start: D.isoLocal(ns), end: D.isoLocal(new Date(ns.getTime() + (end - s))) }
    }
    // ---- undo and redo: each change made here, back as it was (Ctrl+Z), then again (Ctrl+Maj+Z) ----------
    // An entry keeps the events as they were and as they became (agenda.snapshot: their whole text, by address),
    // so undoing puts the old text back and deletes what the change made; redoing does the reverse. 50 steps.
    property var history: []
    property var redoable: []
    function remember(label, undoFn, redoFn) {
        history = history.slice(-49).concat([{ label: label, undo: undoFn, redo: redoFn }])
        redoable = []
    }
    // run fn (which writes these events or makes new ones) and remember it
    function track(label, ids, fn) {
        const before = agenda.snapshot(ids)
        agenda.takeCreated()
        const result = fn()
        const after = agenda.snapshot(ids.concat(agenda.takeCreated()))
        remember(label, () => agenda.restore(before, after), () => agenda.restore(after, before))
        return result
    }
    function undo() {
        if (!history.length)
            return
        const h = history[history.length - 1]
        history = history.slice(0, -1)
        h.undo()
        redoable = redoable.concat([h])
        calToast.show(plume.t.cal_undone.replace("%1", h.label), plume.t.redo, () => view.redo(), 6)
    }
    function redo() {
        if (!redoable.length)
            return
        const h = redoable[redoable.length - 1]
        redoable = redoable.slice(0, -1)
        h.redo()
        history = history.concat([h])
        calToast.show(plume.t.cal_redone.replace("%1", h.label), plume.t.undo, () => view.undo(), 6)
    }
    // deletions wait a few seconds before reaching the cloud: undone in time, nothing is written at all
    function rememberRemoval(label, list) {
        const ids = list.map(e => e.eventId)
        const before = agenda.snapshot(ids)
        const scopeOf = e => e.recurring && e.rid ? (e.scope || "this") : "all"
        const run = () => list.map(e => {
            const id = agenda.currentId(before, e.eventId)
            return id ? agenda.removeLater(id, e.rid || "", scopeOf(e), e.start || "") : ""
        })
        let tokens = run()
        remember(label, () => { for (const t of tokens) agenda.undoRemove(t); agenda.restore(before, "") },
                        () => { tokens = run() })
    }

    function copySelection() {
        const list = copyables()
        if (!list.length)
            return
        clip = { items: list.map(e => ({ eventId: e.eventId, rid: e.rid || "", start: e.start, end: e.end, allDay: !!e.allDay,
                                         title: e.title || plume.t.untitled })),
                 rangeStart: rangeStart }
        // the other apps get it as text (a mail, a message)
        plume.copyText(list.map(e => e.title + " · " + whenOf(e) + (e.allDay ? "" : " – " + D.hm(new Date(e.end)))).join("\n"))
        calToast.show(k(list.length === 1 ? plume.t.cal_copied.replace("%1", clip.items[0].title)
                                          : plume.t.cal_copied_n.replace("%1", list.length)))
    }
    // the copies of these events, days and minutes later, made at once with « Annuler »
    function copyBy(list, days, minutes) {
        const wanted = list.map(e => Object.assign({ eventId: e.eventId, rid: e.rid || "" }, shifted(e, days, minutes)))
        const first = list[0]
        const label = list.length === 1 ? plume.t.cal_pasted.replace("%1", first.title || plume.t.untitled)
                                                            .replace("%2", whenOf({ start: wanted[0].start, allDay: first.allDay }))
                                        : plume.t.cal_pasted_n.replace("%1", list.length)
        const made = track(label, [], () => agenda.copyEvents(wanted))
        if (!made.length) {
            history = history.slice(0, -1)
            return
        }
        selection = []
        calToast.show(label, plume.t.undo, () => view.undo(), 8)
    }
    function paste() {
        if (!clip) {
            calToast.show(k(plume.t.cal_paste_none))
            return
        }
        const list = clip.items
        const first = list.reduce((m, e) => new Date(e.start) < new Date(m.start) ? e : m, list[0])
        const timed = list.filter(e => !e.allDay).reduce((m, e) => !m || new Date(e.start) < new Date(m.start) ? e : m, null)
        let days, minutes = 0
        if (slot) {
            days = dayDiff(new Date(first.start), slot.from)
            if (!slot.allDay && timed)
                minutes = D.minutes(slot.from) - D.minutes(new Date(timed.start))
        } else {
            days = dayDiff(clip.rangeStart, rangeStart)
            if (days === 0)
                days = mode === "day" ? 1 : 7
        }
        copyBy(list, days, minutes)
        slot = null
    }
    function duplicate(days) {
        const list = copyables()
        if (list.length)
            copyBy(list, days, 0)
    }
    function removeSelection() {
        const list = selection.filter(e => e.movable)
        if (!list.length)
            return
        if (list.length === 1) {
            deleteEvent(agenda.details(list[0].eventId, list[0].rid || ""))
            selection = []
            return
        }
        const label = plume.t.cal_deleted_n.replace("%1", list.length)
        rememberRemoval(label, list)
        selection = []
        calToast.show(label, plume.t.undo, () => view.undo(), 6)
    }
    function eventMenu(occ, when, allDay, item, x, y) {
        if (justDismissed() && !occ)
            return
        card.close()
        if (occ && !selectedKeys[occ.key])
            selection = [occ]
        if (!occ)
            selection = []
        menuOcc = occ
        menuWhen = when
        menuAllDay = allDay
        menuItem = item
        const p = item.mapToItem(view, x, y)
        const m = occ ? evMenu : slotMenu
        m.x = Math.min(p.x, view.width - m.implicitWidth - 8)
        m.y = Math.min(p.y, view.height - m.implicitHeight - 8)
        m.open()
    }
    // a drag in the grid: shown there at once, the cloud follows; a recurring one first asks which occurrences.
    // allDay: where it was dropped (the band or the hours), which may change it. One of several selected events:
    // they all move by as much (their own occurrence each).
    function moveEvent(occ, from, to, allDay) {
        if (allDay === undefined)
            allDay = !!occ.allDay
        if (occ.task) {
            placeTasks([{ uid: occ.uid, title: occ.title, day: D.iso(from), minute: allDay ? -1 : D.minutes(from), minutes: allDay ? 0 : Math.round((to - from) / 60000) }])
            return
        }
        const group = selectedKeys[occ.key] ? selection.filter(e => e.movable && !e.task && e.key !== occ.key) : []
        if (group.length && allDay === !!occ.allDay) {
            const s = new Date(occ.start)
            moveMany(selection.filter(e => e.movable && !e.task), dayDiff(s, from), allDay ? 0 : D.minutes(from) - D.minutes(s))
            return
        }
        const stamp = d => allDay ? D.iso(d) : D.isoLocal(d)
        const fields = { eventId: occ.eventId, calendarId: occ.calendarId, rid: occ.rid || "", allDay: allDay,
                         start: stamp(from), end: stamp(to) }
        const title = occ.title || plume.t.untitled
        const when = allDay || !D.sameDay(from, new Date(occ.start))
            ? D.capitalize(loc.toString(from, "ddd d MMM")) + (allDay ? "" : " " + D.hm(from)) : D.hm(from)
        const label = plume.t.moved_event.replace("%1", title).replace("%2", when)
        const go = which => {
            fields.scope = which
            track(label, [occ.eventId], () => agenda.save(fields))
            calToast.show(label, plume.t.undo, () => view.undo(), 6)
        }
        if (occ.recurring && occ.rid)
            scope.ask(plume.t.scope_edit, title, go)
        else
            go("all")
    }
    // several events at once, days and minutes later (a recurring one: only its occurrence)
    function moveMany(list, days, minutes) {
        // the times as written now (a second Alt+→ may come before the views have the first one)
        list = list.filter(e => e.movable && !e.task).map(e => {
            if (e.rid)
                return items.find(i => i.key === e.key) || e
            const d = agenda.details(e.eventId, "")
            return d.start ? Object.assign({}, e, { start: d.start, end: d.end, allDay: !!d.allDay }) : e
        })
        if (!list.length || (days === 0 && minutes === 0))
            return
        const one = list.length === 1
            ? plume.t.moved_event.replace("%1", list[0].title || plume.t.untitled)
                                 .replace("%2", whenOf(Object.assign({ allDay: !!list[0].allDay }, shifted(list[0], days, minutes))))
            : plume.t.cal_moved_n.replace("%1", list.length)
        track(one, list.map(e => e.eventId), () => {
            for (const e of list)
                agenda.save(Object.assign({ eventId: e.eventId, calendarId: e.calendarId, rid: e.rid || "", allDay: !!e.allDay,
                                            scope: e.recurring && e.rid ? "this" : "all" }, shifted(e, days, minutes)))
        })
        calToast.show(one, plume.t.undo, () => view.undo(), 6)
    }
    // the title, typed over the event (a double click on it)
    function rename(occ, title) {
        title = title.trim()
        if (!title || title === occ.title)
            return
        const label = plume.t.cal_renamed.replace("%1", title)
        const go = which => {
            track(label, [occ.eventId], () => agenda.save({ eventId: occ.eventId, calendarId: occ.calendarId, rid: occ.rid || "", scope: which, title: title }))
            calToast.show(label, plume.t.undo, () => view.undo(), 6)
        }
        if (occ.recurring && occ.rid)
            scope.ask(plume.t.scope_edit, occ.title || plume.t.untitled, go)
        else
            go("all")
    }
    function startRename(occ, item) {
        if (!occ || !occ.movable || occ.task)
            return
        card.close()
        select(occ)
        renamer.show(occ, item)
    }
    function lassoed(list) {
        slot = null
        selection = list.filter(e => !e.task)
        if (selection.length > 1)
            calToast.show(plume.t.cal_selected_n.replace("%1", selection.length))
    }
    function openCard(occ, item) {
        if (occ.task)
            taskMenu.show(occ, item || null)
        else
            card.show(occ, item || null)
    }
    function editEvent(info) { editor.openEdit(info) }
    // Deleted at once, « Annuler » for a few seconds (the cloud only hears of it after): a recurring one first
    // asks which occurrences
    function deleteEvent(info) {
        const title = info.title || plume.t.untitled
        const go = scope => {
            const label = plume.t["deleted_" + scope].replace("%1", title)
            rememberRemoval(label, [{ eventId: info.eventId, rid: info.rid || "", recurring: !!info.recurring, scope: scope, start: info.start || "" }])
            calToast.show(label, plume.t.undo, () => view.undo(), 6)
        }
        if (info.recurring && info.rid)
            scope.ask(plume.t.scope_delete, title, go)
        else
            go("all")
    }

    // the letters of the views: not while a card or the editor has the keyboard
    readonly property bool keys: plume.module === "calendar" && !card.opened && !editor.opened && !scope.opened && !quick.opened
                                 && !renamer.opened && !weekDialog.opened && !namePrompt.opened && !head.sentence.typing && !side.search.activeFocus
    // copy, paste, duplicate: also with the card of the selected event open
    readonly property bool clipKeys: plume.module === "calendar" && !editor.opened && !scope.opened && !quick.opened
                                     && !renamer.opened && !weekDialog.opened && !namePrompt.opened && !head.sentence.typing && !side.search.activeFocus
    Shortcut { enabled: view.clipKeys; sequences: [StandardKey.Copy]; onActivated: view.copySelection() }
    Shortcut { enabled: view.clipKeys; sequences: [StandardKey.Paste]; onActivated: { card.close(); view.paste() } }
    Shortcut { enabled: view.clipKeys; sequence: "Ctrl+D"; onActivated: { card.close(); view.duplicate(1) } }
    Shortcut { enabled: view.keys; sequences: [StandardKey.SelectAll]; onActivated: view.selectAll() }
    Shortcut { enabled: view.keys && view.selection.length > 0; sequences: [StandardKey.Delete, "Backspace"]; onActivated: view.removeSelection() }
    Shortcut { enabled: view.keys && (view.selection.length > 0 || view.slot !== null); sequence: "Escape"; onActivated: { view.selection = []; view.slot = null } }
    Shortcut {
        enabled: view.keys && view.slot !== null
        sequences: ["Return", "Enter"]
        onActivated: view.quickAt(view.slot.from, view.slot.to, view.slot.allDay, view.slotAnchor())
    }
    Shortcut {
        enabled: view.clipKeys && !renamer.opened && view.history.length > 0
        sequences: [StandardKey.Undo]
        onActivated: { card.close(); view.undo() }
    }
    Shortcut {
        enabled: view.clipKeys && !renamer.opened && view.redoable.length > 0
        sequences: ["Ctrl+Shift+Z", "Ctrl+Y"]
        onActivated: { card.close(); view.redo() }
    }
    // Alt + arrows: the selected events a quarter of an hour (a week in the month) or a day further
    Shortcut { enabled: view.keys && view.selection.length > 0; sequence: "Alt+Up"; onActivated: view.moveMany(view.selection, view.mode === "month" ? -7 : 0, view.mode === "month" ? 0 : -15) }
    Shortcut { enabled: view.keys && view.selection.length > 0; sequence: "Alt+Down"; onActivated: view.moveMany(view.selection, view.mode === "month" ? 7 : 0, view.mode === "month" ? 0 : 15) }
    Shortcut { enabled: view.keys && view.selection.length > 0; sequence: "Alt+Left"; onActivated: view.moveMany(view.selection, -1, 0) }
    Shortcut { enabled: view.keys && view.selection.length > 0; sequence: "Alt+Right"; onActivated: view.moveMany(view.selection, 1, 0) }
    Shortcut { enabled: view.keys && view.selection.length === 1; sequence: "F2"; onActivated: view.startRename(view.selection[0], null) }
    Shortcut { enabled: view.keys; sequence: "Ctrl+N"; onActivated: view.newEvent(null, false) }
    Shortcut { enabled: view.keys; sequence: "N"; onActivated: head.sentence.focusIn() }
    Shortcut { enabled: view.keys; sequence: "T"; onActivated: view.anchor = new Date() }
    Shortcut { enabled: view.keys; sequences: ["J", "Right"]; onActivated: view.step(1) }
    Shortcut { enabled: view.keys; sequences: ["K", "Left"]; onActivated: view.step(-1) }
    Shortcut { enabled: view.keys; sequence: "D"; onActivated: view.go("day") }
    Shortcut { enabled: view.keys; sequence: "W"; onActivated: view.go("week") }
    Shortcut { enabled: view.keys; sequence: "M"; onActivated: view.go("month") }
    Shortcut { enabled: view.keys; sequences: ["L", "A"]; onActivated: view.go("planning") }
    Shortcut { enabled: view.keys; sequence: "P"; onActivated: view.propose() }
    Shortcut { enabled: view.keys; sequence: "Y"; onActivated: view.go("year") }
    Shortcut { enabled: view.keys; sequence: "E"; onActivated: view.go("team") }
    Shortcut { enabled: view.keys; sequences: [StandardKey.Find, "/"]; onActivated: { side.search.forceActiveFocus(); side.search.selectAll() } }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Side {
            id: side
            // a narrow window with a panel open on the right: the days keep the room
            visible: view.width > 940 || view.page !== "" || (view.picks === null && !tray)
            Layout.preferredWidth: 256
            Layout.fillHeight: true
            anchor: view.anchor
            weekBand: view.mode === "week" && view.page === ""
            now: view.now
            page: view.page || (view.picks !== null ? view.proposeFrom : "")
            tray: view.tray && view.page === "" && view.picks === null && (view.mode === "week" || view.mode === "day")
            toPlace: view.toPlace.length
            onSearched: text => { view.query = text; if (text.trim().length >= 2) view.page = "" }
            onDayPicked: day => { view.anchor = day; if (view.page) view.go("week", day) }
            onPageWanted: name => view.openPage(name)
            onCalendarWanted: { view.picks = null; view.tray = false; view.go(view.mode) }
            onTrayWanted: { const on = !(view.tray && tray); if (view.page || (view.mode !== "week" && view.mode !== "day")) view.go("week"); view.picks = null; view.proposeFrom = ""; view.tray = on }
            onNewWanted: calDialog.openNew()
            onFollowWanted: followDialog.show("")
            onTasksMenu: item => { const p = item.mapToItem(view, 0, item.height + 2); tasksMenu.x = p.x; tasksMenu.y = p.y; tasksMenu.lists = agenda.taskLists(); tasksMenu.open() }
            onCalendarMenu: (cal, item) => view.calendarMenu(cal, item)
            onOpened: occ => view.showEvent(occ)
            onPrepareWanted: occ => { card.toPrepare = true; view.showEvent(occ) }
            onOrnisWanted: view.addWithOrnis("")
        }

        // ---- main: toolbar, then the current view ----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Head {
                id: head
                visible: view.page === ""
                Layout.fillWidth: true
                mode: view.mode
                anchor: view.anchor
                days: view.mode === "week" || view.mode === "day" ? view.gridDays : []
                newCalendar: () => editor.newCalendar()
                lightening: view.lightenJob >= 0
                onStepped: n => view.step(n)
                onTodayWanted: view.anchor = new Date()
                onModeWanted: mode => view.go(mode)
                onDayWanted: day => view.anchor = day
                onLightenWanted: view.lighten()
                onMoreWanted: button => {
                    const p = button.mapToItem(view, 0, button.height + 6)
                    moreMenu.x = p.x + button.width - moreMenu.implicitWidth
                    moreMenu.y = p.y
                    moreMenu.open()
                }
                onSaid: text => calToast.show(text)
                onSubmitted: (fields, open) => view.addNow(fields, open)
            }
            // Ornis and the week: it looks at it, what it would move (seen on the grid, nothing moves before a yes), or its offer
            // when little air is left in what is to come
            Rectangle {
                id: calm
                readonly property bool busy: view.lightenJob >= 0
                readonly property bool told: view.moves.length > 0 || view.movesSay !== ""
                readonly property bool offered: !busy && !told && view.fullDays >= 3
                visible: view.page === "" && view.picks === null && (busy || told || offered)
                Layout.fillWidth: true
                implicitHeight: movesLine.implicitHeight + 20
                color: view.c.saffronTint
                RowLayout {
                    id: movesLine
                    x: 20; width: parent.width - 32; anchors.verticalCenter: parent.verticalCenter
                    spacing: 12
                    Icon { name: "ornis-mascot"; size: 34 }
                    Column {
                        Layout.fillWidth: true
                        Txt { width: parent.width; font.weight: Font.DemiBold; text: calm.busy ? W.t("lightenBusy") : calm.offered ? W.n("fullDays", view.fullDays) : view.movesSay || W.n("movesN", view.moves.length) }
                        Txt { width: parent.width; visible: text !== ""; font.pixelSize: 13; color: view.c.muted; text: calm.busy ? W.t("lightenBusySub") : calm.offered ? W.t("fullDaysSub") : view.moves.length ? W.t("nothingMoved") : "" }
                    }
                    OButton {
                        text: W.t(calm.busy ? "stop" : calm.offered ? "noThanks" : view.moves.length ? "leaveIt" : "thanks")
                        onClicked: {
                            if (calm.busy) { agenda.web.stop(view.lightenJob); view.lightenJob = -1 }
                            else if (calm.offered) view.hush()
                            else { view.moves = []; view.movesSay = "" }
                        }
                    }
                    OButton { visible: calm.offered; kind: "primary"; text: W.t("lighten"); onClicked: { view.hush(); view.lighten() } }
                    OButton { visible: view.moves.length > 0; kind: "primary"; text: W.t("adopt"); onClicked: view.applyMoves(view.moves) }
                }
            }
            RowLayout {
                visible: view.page === ""
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
            StackLayout {
                anchors.fill: parent
                clip: true
                currentIndex: view.query.trim().length >= 2 ? 3 : ({ month: 1, planning: 2, year: 4, team: 5 })[view.mode] || 0
                TimeGrid {
                    id: timeGrid
                    start: view.rangeStart
                    days: view.gridDays.length
                    items: view.mode === "day" || view.mode === "week" ? view.items : []
                    selected: view.selectedKeys
                    slot: head.sentence.draft || view.slot
                    moves: view.moves
                    picks: view.picks
                    pickLength: view.pickLength
                    pickGuests: view.picks !== null ? proposePanel.needed : []
                    onPickToggled: at => view.togglePick(at)
                    onEventClicked: (occ, item) => { view.select(occ); view.openCard(occ, item) }
                    onEventToggled: occ => view.toggle(occ)
                    onSlotSelected: (from, to, allDay) => view.pickSlot(from, to, allDay)
                    onSlotActivated: (from, to, allDay, item) => view.quickAt(from, to, allDay, item)
                    onMenuRequested: (occ, when, allDay, item, x, y) => view.eventMenu(occ, when, allDay, item, x, y)
                    onCopyRequested: (occ, from, to) => view.copyBy(view.selectedKeys[occ.key] && view.selection.length > 1 ? view.copyables() : [occ],
                                                                    view.dayDiff(new Date(occ.start), from), D.minutes(from) - D.minutes(new Date(occ.start)))
                    onMoveRequested: (occ, from, to, allDay) => view.moveEvent(occ, from, to, allDay)
                    onRenameRequested: (occ, item) => view.startRename(occ, item)
                    onLassoSelected: list => view.lassoed(list)
                    onExternalDropped: (links, from, to) => {
                        const it = links[0] || {}
                        if (it.kind === "task" && it.uid) {
                            view.placeTasks([{ uid: it.uid, title: it.title || plume.t.untitled, url: it.url || "", day: D.iso(from), minute: D.minutes(from), minutes: it.minutes || Math.round((to - from) / 60000) }])
                        } else if (it.kind === "task") {
                            const eid = agenda.scheduleTask(it.title || "", D.isoLocal(from), D.isoLocal(to), it.url || "")
                            if (eid > 0)
                                calToast.show(plume.t.task_scheduled.replace("%1", it.title || plume.t.untitled), plume.t.undo, () => agenda.removeLater(eid, "", "all", D.isoLocal(from)), 6)
                        } else {
                            editor.openProposed({ title: it.title || "", start: D.isoLocal(from), end: D.isoLocal(to), allDay: false, location: "", notes: it.url || "" })
                        }
                    }
                    onDayClicked: day => { view.anchor = day; view.mode = "day" }
                }
                MonthView {
                    id: monthView
                    shown: view.anchor
                    first: view.weekOf(D.startOfMonth(view.anchor))
                    weekends: view.weekends
                    numbers: agenda.web.settings.showWeekNr !== false
                    everything: agenda.web.settings.eventLimit === false
                    dim: agenda.web.prefs.dim !== false
                    onWeekWanted: day => view.go("week", day)
                    items: view.mode === "month" ? view.items : []
                    selected: view.selectedKeys
                    slot: view.slot
                    onEventClicked: (occ, item) => { view.select(occ); view.openCard(occ, item) }
                    onEventToggled: occ => view.toggle(occ)
                    onDayClicked: day => { view.anchor = day; view.mode = "day" }
                    onSlotSelected: (from, to, allDay) => view.pickSlot(from, to, allDay)
                    onSlotActivated: (from, to, allDay, item) => view.quickAt(from, to, allDay, item)
                    onMenuRequested: (occ, when, allDay, item, x, y) => view.eventMenu(occ, when, allDay, item, x, y)
                    onCopyRequested: (occ, days) => view.copyBy(view.selectedKeys[occ.key] && view.selection.length > 1 ? view.copyables() : [occ], days, 0)
                    onMoveRequested: (occ, days) => view.moveEvent(occ, D.addDays(new Date(occ.start), days), D.addDays(new Date(occ.end), days))
                    onRenameRequested: (occ, item) => view.startRename(occ, item)
                }
                PlanningView {
                    id: planningView
                    shown: view.mode === "planning" && view.visible
                    selected: view.selectedKeys
                    tasksRevision: view.tasksRevision
                    onEventClicked: (occ, item) => { view.select(occ); view.openCard(occ, item) }
                    onEventToggled: occ => view.toggle(occ)
                    onMenuRequested: (occ, when, item, x, y) => view.eventMenu(occ, when, !!occ.allDay, item, x, y)
                    onFreeClicked: (from, to, item) => view.quickAt(from, to, false, item)
                    onDayWanted: day => view.go("day", day)
                    onAnswered: occ => view.answer(occ, "ACCEPTED")
                    onTicked: occ => agenda.tickTask(occ.uid)
                }
                ColumnLayout {
                    spacing: 0
                    AskBand {
                        id: askBand
                        Layout.fillWidth: true
                        question: view.query
                        onOpened: (occ, item) => { view.anchor = new Date(occ.start); view.openCard(occ, item) }
                    }
                    AgendaList {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        searching: true
                        start: new Date(2000, 0, 1)
                        items: view.found
                        emptyText: askBand.asks ? "" : plume.t.cal_search_none.replace("%1", view.query.trim())
                        onEventClicked: (occ, item) => {
                            view.anchor = new Date(occ.start)
                            view.openCard(occ, item)
                        }
                    }
                }
                YearView {
                    shown: view.mode === "year" && view.visible
                    year: view.anchor.getFullYear()
                    onDayWanted: day => view.go("day", day)
                    onMonthWanted: day => view.go("month", day)
                }
                TeamView {
                    id: teamView
                    shown: view.mode === "team" && view.visible
                    day: D.iso(view.anchor)
                    onStepped: n => view.anchor = D.addDays(view.anchor, n)
                    onStopped: moving = null
                    onCreateWanted: (day, min, length, guests) => view.createMeeting(day, min, length, guests)
                    onMoveWanted: (what, day, min, length) => {
                        moving = null
                        const from = new Date(W.date(day).getTime() + min * 60000)
                        view.go("week", day)
                        view.moveEvent(what.occ, from, new Date(from.getTime() + length * 60000), false)
                    }
                    onProposeWanted: people => view.propose({ way: "vote", guests: people })
                }
            }
            // several events selected: what can be done with them, without hunting for the keys
            Rectangle {
                visible: view.selection.length > 1
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom; anchors.bottomMargin: 14
                width: selRow.implicitWidth + 16; height: 42
                radius: 21
                color: view.c.overlay
                border.width: 1; border.color: view.c.overlayLine
                RowLayout {
                    id: selRow
                    anchors.centerIn: parent
                    spacing: 4
                    Text {
                        textFormat: Text.PlainText
                        Layout.leftMargin: 10; Layout.rightMargin: 6
                        text: plume.t.cal_selected_n.replace("%1", view.selection.length)
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                        color: view.c.text
                    }
                    OButton { kind: "quiet"; height_: 30; text: plume.t.cal_copy; iconName: "copy"; iconSize: 15; tip: view.k("Ctrl+C"); onClicked: view.copySelection() }
                    OButton { kind: "quiet"; height_: 30; text: plume.t.cal_dup_next_week; iconSize: 15; visible: agenda.defaultCalendar > 0; onClicked: view.duplicate(7) }
                    OButton { kind: "quiet"; height_: 30; iconName: "trash"; iconSize: 15; tip: plume.t.delete; visible: view.selection.some(e => e.movable); onClicked: view.removeSelection() }
                    OButton { kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "close"; iconSize: 12; tip: plume.t.cancel; onClicked: view.selection = [] }
                }
            }
            }
            ProposePanel {
                id: proposePanel
                visible: view.picks !== null
                Layout.preferredWidth: Math.min(360, view.width * 0.34)
                Layout.fillHeight: true
                picks: view.picks || []
                minutes: view.pickLength
                shownFrom: view.gridDays[0]
                onPicksWanted: picks => view.picks = picks
                onMinutesWanted: minutes => view.pickLength = minutes
                onClosed: { const to = view.proposeFrom; view.picks = null; view.proposeFrom = ""; if (to) view.openPage(to) }
                onPageWanted: page => view.openPage(page)
                onSaid: text => calToast.show(text)
            }
            DaySide {
                visible: view.mode === "day" && view.query.trim().length < 2 && view.picks === null && !side.tray && view.width > 760
                Layout.preferredWidth: Math.min(330, view.width * 0.32)
                Layout.fillHeight: true
                day: view.mode === "day" ? D.iso(view.anchor) : ""
                now: view.now
                tasks: view.items.filter(o => o.task)
                onOpened: (occ, item) => { view.select(occ); view.openCard(occ, item) }
                onTicked: uid => agenda.tickTask(uid)
                onFreeClicked: (from, to, item) => view.quickAt(from, to, false, item)
                onSaid: text => calToast.show(text)
            }
            Tray {
                visible: side.tray && view.picks === null
                Layout.preferredWidth: Math.min(300, view.width * 0.28)
                Layout.fillHeight: true
                tasks: view.toPlace
                onClosed: view.tray = false
                onPlaced: list => view.placeTasks(list)
                onSaid: text => calToast.show(text)
            }
            }
            // the pages: made the first time they are opened, kept after
            Item {
                visible: view.page !== ""
                Layout.fillWidth: true
                Layout.fillHeight: true
                component Slot: Loader {
                    property string name
                    readonly property bool wanted: view.page === name
                    property bool once: false
                    onWantedChanged: if (wanted) once = true
                    anchors.fill: parent
                    active: once
                    visible: wanted
                }
                Slot { name: "invites"; sourceComponent: InvitesPage { onBack: view.page = ""; onOpened: occ => view.showEvent(occ); onAnswered: (occ, status) => view.answer(occ, status); onReplyWanted: (occ, status) => replyDialog.show(occ, status) } }
                Slot { name: "polls"; sourceComponent: PollsPage { onBack: view.page = ""; onSaid: text => calToast.show(text); onProposeWanted: form => view.propose(form); onAsk: (t, x, a, d, fn) => view.confirm(t, x, a, d, fn) } }
                Slot { name: "booking"; sourceComponent: BookingPage { onBack: view.page = ""; onSaid: text => calToast.show(text); onAsk: (t, x, a, d, fn) => view.confirm(t, x, a, d, fn) } }
                Slot { name: "offers"; sourceComponent: OffersPage { onBack: view.page = ""; onSaid: text => calToast.show(text); onProposeWanted: form => view.propose(form); onAsk: (t, x, a, d, fn) => view.confirm(t, x, a, d, fn) } }
                Slot { name: "time"; sourceComponent: TimePage { onBack: view.page = ""; onOpened: occ => view.showEvent(occ) } }
                Slot { name: "trash"; sourceComponent: TrashPage { onBack: view.page = ""; onAsk: (t, x, a, d, fn) => view.confirm(t, x, a, d, fn) } }
            }
        }
    }
    Connections { target: side.search; function onAccepted() { if (askBand.asks && !askBand.said && !askBand.job) askBand.ask() } }
    ReplyDialog { id: replyDialog; onAnswered: (occ, status, note, counter) => view.answer(occ, status, note, counter); onClosed: view.regainKeys() }
    OrnisAdd {
        id: ornisAdd
        onSaid: text => calToast.show(text)
        onClosed: view.regainKeys()
        onAdded: (list, calendar) => {
            const label = W.n("addedN", list.length)
            view.track(label, [], () => { for (const f of list) agenda.save(f) })
            const cal = agenda.calendars.find(x => x.id === calendar)
            if (cal && !cal.enabled) agenda.setEnabled(calendar, true)
            view.go(["week", "day", "month", "planning"].indexOf(view.mode) >= 0 ? view.mode : "week", new Date(list[0].start.length === 10 ? list[0].start + "T00:00" : list[0].start))
            calToast.show(label, plume.t.undo, () => view.undo(), 8)
        }
    }

    EventCard {
        id: card
        onAboutToHide: view.dismissedAt = Date.now()
        onClosed: view.regainKeys()
        onEditRequested: info => view.editEvent(info)
        onDeleteRequested: info => view.deleteEvent(info)
        onDuplicateRequested: info => editor.openDuplicate(info)
        onAnswered: (occ, status) => view.answer(occ, status)
        onWordRequested: (occ, status) => replyDialog.show(occ, status)
        onFindTimeRequested: info => view.findTime(info, card.occ)
        onOpenRequested: occ => view.showEvent(occ)
        onAgendaWritten: (info, text) => {
            view.track(W.t("agendaWritten"), [info.eventId], () => agenda.save({ eventId: info.eventId, calendarId: info.calendarId, rid: info.rid || "", scope: info.recurring && info.rid ? "this" : "all", description: text }))
            calToast.show(W.t("agendaWritten"), plume.t.undo, () => view.undo(), 8)
        }
    }
    EventEditor {
        id: editor
        // an edit or a new event from the editor: undone by Ctrl+Z as well
        onSaveRequested: (fields, askScope) => {
            const go = () => view.track(fields.title || plume.t.untitled, fields.eventId ? [fields.eventId] : [], () => agenda.save(fields))
            if (!askScope) {
                go()
                return
            }
            scope.ask(plume.t.scope_edit, fields.title, which => { fields.scope = which; go() })
        }
        onClosed: view.regainKeys()
    }
    QuickEvent {
        id: quick
        onAboutToHide: { view.dismissedAt = Date.now(); if (view.slot) view.slot = Object.assign({}, view.slot, { title: "", color: "" }) }
        onChangedRange: (from, to, allDay) => { if (view.slot) view.slot = Object.assign({}, view.slot, { from: from, to: to, allDay: allDay }) }
        onTitleTyped: (title, color) => { if (view.slot && quick.visible) view.slot = Object.assign({}, view.slot, { title: title, color: color }) }
        onSaveRequested: f => view.track(f.title, [], () => agenda.save(f))
        onCreated: view.slot = null
        onClosed: view.regainKeys()
        onMoreRequested: fields => { view.slot = null; editor.openQuick(fields) }
    }
    // the menu of an event (right click): what can be done with it, with its keys
    OMenu {
        id: evMenu
        heading: view.menuOcc ? (view.menuOcc.title || plume.t.untitled) : ""
        subheading: view.selection.length > 1 ? plume.t.cal_selected_n.replace("%1", view.selection.length) : ""
        OMenuItem {
            text: plume.t.cal_open; iconName: "eye"
            visible: view.selection.length <= 1; height: visible ? implicitHeight : 0
            onTriggered: view.openCard(view.menuOcc, view.menuItem)
        }
        OMenuItem {
            text: plume.t.edit; iconName: "draft"
            visible: !!view.menuOcc && view.menuOcc.movable && !view.menuOcc.task && view.selection.length <= 1; height: visible ? implicitHeight : 0
            onTriggered: view.editEvent(agenda.details(view.menuOcc.eventId, view.menuOcc.rid || ""))
        }
        OMenuItem {
            text: plume.t.cal_copy; iconName: "copy"; hint: view.k("Ctrl+C")
            visible: !!view.menuOcc && !view.menuOcc.task; height: visible ? implicitHeight : 0
            onTriggered: view.copySelection()
        }
        OMenuItem {
            text: plume.t.cal_dup_next_day; iconName: "copy"; hint: view.k("Ctrl+D")
            visible: !!view.menuOcc && !view.menuOcc.task && agenda.defaultCalendar > 0; height: visible ? implicitHeight : 0
            onTriggered: view.duplicate(1)
        }
        OMenuItem {
            text: plume.t.cal_dup_next_week; iconName: "copy"
            visible: !!view.menuOcc && !view.menuOcc.task && agenda.defaultCalendar > 0; height: visible ? implicitHeight : 0
            onTriggered: view.duplicate(7)
        }
        OMenuItem {
            text: plume.t.cal_dup_edit; iconName: "draft"
            visible: !!view.menuOcc && !view.menuOcc.task && view.selection.length <= 1 && agenda.defaultCalendar > 0; height: visible ? implicitHeight : 0
            onTriggered: editor.openDuplicate(agenda.details(view.menuOcc.eventId, view.menuOcc.rid || ""))
        }
        OMenuItem {
            danger: true
            text: plume.t.delete; iconName: "trash"; hint: plume.t.key_delete
            visible: view.selection.some(e => e.movable); height: visible ? implicitHeight : 0
            onTriggered: view.removeSelection()
        }
    }
    // a task or a card: what it says of itself, and what can be done with it from here
    property alias taskMenu: taskMenu
    TaskMenu { id: taskMenu; onPlaced: list => view.placeTasks(list) }
    // the menu of an empty slot: create there, paste there
    OMenu {
        id: slotMenu
        heading: view.menuAllDay ? D.capitalize(view.loc.toString(view.menuWhen, "dddd d MMMM"))
                                 : D.capitalize(view.loc.toString(view.menuWhen, "dddd d MMMM")) + " · " + D.hm(view.menuWhen)
        OMenuItem {
            text: view.menuAllDay ? plume.t.new_all_day : plume.t.cal_new_here_menu; iconName: "plus"; hint: plume.t.key_enter
            visible: agenda.defaultCalendar > 0; height: visible ? implicitHeight : 0
            onTriggered: if (view.slot) view.quickAt(view.slot.from, view.slot.to, view.slot.allDay,
                                                    view.mode === "month" ? view.menuItem : view.slotAnchor())
        }
        OMenuItem {
            text: plume.t.cal_paste_here; iconName: "copy"; hint: view.k("Ctrl+V")
            enabled: view.clip !== null
            opacity: enabled ? 1 : 0.45
            onTriggered: view.paste()
        }
        OMenuItem {
            text: plume.t.cal_select_all; iconName: "check"; hint: view.k("Ctrl+A")
            onTriggered: view.selectAll()
        }
    }
    // the rest of what Agenda does, from the header
    OMenu {
        id: moreMenu
        OMenuItem { text: W.t("offerTitle"); hint: "P"; iconName: "link"; onTriggered: view.propose() }
        OMenuItem { text: W.t("findTime"); hint: "E"; iconName: "people"; onTriggered: view.go("team") }
        OMenuItem { text: W.t("typicalWeek"); iconName: "repeat"; visible: agenda.defaultCalendar > 0; height: visible ? implicitHeight : 0
                    onTriggered: { agenda.loadWeeks(); if (view.mode !== "week") view.go("week"); weeksMenu.x = moreMenu.x; weeksMenu.y = moreMenu.y; weeksMenu.open() } }
        OMenuItem { visible: mailornis.ready; height: visible ? implicitHeight : 0; text: W.t("addOrnis"); iconName: "ornis"; onTriggered: view.addWithOrnis("") }
        OMenuItem { text: W.t("offersTitle"); iconName: "send"; visible: agenda.web.open; height: visible ? implicitHeight : 0; onTriggered: view.openPage("offers") }
        OMenuItem { text: W.t("whereTime"); iconName: "history"; onTriggered: view.openPage("time") }
        OMenuItem { text: W.t("otherZone"); iconName: "globe"; onTriggered: { zones.x = moreMenu.x; zones.y = moreMenu.y; zones.open() } }
        OMenuItem { text: W.t("weekends"); iconName: view.weekends ? "check" : ""; onTriggered: agenda.web.setSetting("showWeekends", !view.weekends) }
        OMenuItem { text: W.t("horizonShown"); iconName: agenda.web.prefs.horizon !== false ? "check" : ""; onTriggered: agenda.web.setPref("horizon", agenda.web.prefs.horizon === false) }
        OMenuItem { text: W.t("undo"); hint: view.k("Ctrl+Z"); iconName: "restore"; enabled: view.history.length > 0; opacity: enabled ? 1 : 0.45; onTriggered: view.undo() }
        OMenuItem { text: W.t("settings"); iconName: "settings"; onTriggered: plume.openSettings("calendar") }
    }
    ZonePick { id: zones; none: true; value: agenda.web.prefs.zone2 || ""; onPicked: zone => agenda.web.setPref("zone2", zone) }
    // the title typed over the event (double click, F2): Entrée keeps it, Échap leaves it
    Popup {
        id: renamer
        property var occ: null
        parent: Overlay.overlay
        padding: 3
        focus: true
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        function show(o, item) {
            occ = o
            renameField.text = o.title || ""
            const over = Overlay.overlay
            width = Math.max(240, item ? item.width + 6 : 300)
            const p = item ? item.mapToItem(over, -3, -3) : Qt.point((over.width - width) / 2, over.height / 3)
            x = Math.max(8, Math.min(p.x, over.width - width - 8))
            y = Math.max(8, Math.min(p.y, over.height - 60))
            open()
            renameField.forceActiveFocus()
            renameField.selectAll()
            keysBack.restart()          // the card closing at the same time would take the keyboard back
        }
        onAboutToHide: view.dismissedAt = Date.now()
        onClosed: view.regainKeys()
        background: Rectangle { radius: 9; color: view.c.overlay; border.width: 1.5; border.color: view.c.action }
        contentItem: OTextField {
            id: renameField
            plain: true
            leftPadding: 10; rightPadding: 10
            implicitHeight: 38
            font.pixelSize: 14; font.weight: Font.DemiBold
            objectName: "renameField"
            Accessible.name: plume.t.title
            onAccepted: { const o = renamer.occ; renamer.close(); view.rename(o, text) }
        }
    }
    // the typical weeks (« Semaine type »): kept with the account, applied to the week shown after a preview
    OMenu {
        id: weeksMenu
        heading: plume.t.cal_weeks
        subheading: agenda.weeks.length ? "" : plume.t.cal_weeks_none
        Repeater {
            model: agenda.weeks
            OMenuItem {
                required property var modelData
                text: modelData.name
                hint: String(modelData.count)
                iconName: "calendar"
                onTriggered: weekDialog.preview(modelData)
            }
        }
        OMenuItem {
            text: plume.t.cal_week_save; iconName: "plus"
            onTriggered: {
                if (!agenda.occurrences(D.iso(view.rangeStart), 7).some(o => o.movable && !o.task)) {
                    calToast.show(plume.t.cal_week_empty)
                    return
                }
                namePrompt.ask(plume.t.cal_week_save, plume.t.cal_week_save_hint, plume.t.cal_week_default,
                               agenda.weeks.length ? "" : plume.t.cal_week_default, plume.t.save, name => {
                    const n = agenda.saveWeek(name, D.iso(view.rangeStart))
                    calToast.show(plume.t.cal_week_saved.replace("%1", name).replace("%2", n))
                })
            }
        }
    }
    PromptDialog { id: namePrompt; tint: view.c.famOrganize }
    WeekDialog {
        id: weekDialog
        onClosed: view.regainKeys()
        weekStart: view.rangeStart
        onApplied: (week, skip) => {
            const made = view.track(plume.t.cal_week_applied.replace("%1", week.name), [],
                                    () => agenda.applyWeek(week.id, D.iso(view.rangeStart), skip))
            if (!made.length) {
                view.history = view.history.slice(0, -1)
                return
            }
            calToast.show(plume.t.cal_week_applied_n.replace("%1", week.name).replace("%2", made.length), plume.t.undo, () => view.undo(), 10)
        }
        onRenamed: (week, name) => agenda.renameWeek(week.id, name)
        onDeleted: week => {
            agenda.deleteWeek(week.id)
            calToast.show(plume.t.cal_week_deleted.replace("%1", week.name))
        }
    }
    ChoiceDialog { id: choice }
    ScopeDialog { id: scope }
    CalendarDialog { id: calDialog; onMade: (id, name) => calToast.show(W.t("calMade", { n: name }), W.t("share"), () => view.shareCalendar(id), 8); onFollowWanted: followDialog.show(""); onClosed: view.regainKeys() }
    ShareDialog { id: shareDialog; onSaid: text => calToast.show(text); onClosed: view.regainKeys() }
    CalSettings { id: calSettings; onClosed: view.regainKeys() }
    FollowDialog {
        id: followDialog
        onSaid: text => calToast.show(text)
        onImportWanted: importDialog.show([], 0)
        onDropWanted: id => { const cal = agenda.calendars.find(c => c.id === id); if (cal) { agenda.deleteCalendar(id); calToast.show(W.t("unfollowed", { n: cal.name })) } }
        onClosed: view.regainKeys()
    }
    ImportDialog {
        id: importDialog
        onFinished: (n, k, day) => {
            view.remember(W.n("importedN", n), () => agenda.web.undoImport(), () => agenda.web.redoImport())
            calToast.show(W.n("importedN", n), plume.t.undo, () => view.undo(), 10)
            if (day) view.go(["day", "week", "month", "planning"].indexOf(view.mode) >= 0 ? view.mode : "week", day)
        }
        onClosed: view.regainKeys()
    }
    FileDialog { id: exportTo; property int calendarId: 0; fileMode: FileDialog.SaveFile; defaultSuffix: "ics"; nameFilters: ["iCalendar (*.ics)"]; onAccepted: agenda.web.exportCalendars([calendarId], String(selectedFile)) }
    Connections { target: agenda.web; function onDone(what, data) { if (what === "export" && view.visible) calToast.show(W.n("exportedN", 1)) } }
    function shareCalendar(id) { const cal = agenda.calendars.find(c => c.id === id); if (cal) shareDialog.show(cal) }
    // only this one, and back as they were
    function showOnly(cal) {
        const was = agenda.calendars.filter(c => !c.behalf).map(c => [c.id, c.enabled])
        was.forEach(x => { if (x[1] !== (x[0] === cal.id)) agenda.setEnabled(x[0], x[0] === cal.id) })
        calToast.show(W.t("onlyThis", { n: cal.name }), W.t("putAllBack"), () => was.forEach(x => agenda.setEnabled(x[0], x[1])), 8)
    }
    OMenu {
        id: tasksMenu
        property var lists: []
        heading: W.t("tasksLists")
        Repeater {
            model: tasksMenu.lists.filter(l => !l.board)
            OMenuItem { required property var modelData; text: modelData.name; dot: Colors.display(modelData.color, theme.dark); switchable: true; on: modelData.shown; onTriggered: { agenda.showTaskList(modelData.href, !modelData.shown); tasksMenu.lists = agenda.taskLists() } }
        }
        OMenuItem { text: W.t("kanbanCards"); iconName: "kanban"; switchable: true; on: agenda.web.prefs.cards !== false; onTriggered: agenda.web.setPref("cards", agenda.web.prefs.cards === false) }
        OMenuItem { text: W.t("openTasks"); iconName: "done"; onTriggered: agenda.openTask("") }
    }
    OMenu {
        id: calMenu
        readonly property var cal: view.menuCalendar
        readonly property bool own: !cal.shared && !cal.followed
        readonly property var group: agenda.calendars.filter(c => !c.behalf && c.shared === cal.shared && c.followed === cal.followed)
        readonly property int place: group.findIndex(c => c.id === cal.id)
        heading: cal.name || ""
        OMenuItem { text: W.t("showOnly"); iconName: "eye"; visible: !calMenu.cal.behalf; height: visible ? implicitHeight : 0; onTriggered: view.showOnly(calMenu.cal) }
        OMenuItem {
            visible: !calMenu.cal.readonly && !calMenu.cal.behalf; height: visible ? implicitHeight : 0
            text: W.t("defaultCal"); iconName: { agenda.web.rev; return agenda.web.newCalendar === calMenu.cal.id ? "check" : "star" }
            onTriggered: { const uri = agenda.web.uriOf(calMenu.cal.id); agenda.web.setPref("defCal", uri); agenda.web.setPref("lastCal", uri) }
        }
        OMenuItem { visible: calMenu.own; height: visible ? implicitHeight : 0; text: W.t("share"); iconName: "people"; onTriggered: shareDialog.show(calMenu.cal) }
        OMenuItem { text: W.t("calSettings"); iconName: "settings"; onTriggered: calSettings.show(calMenu.cal) }
        OMenuItem { text: W.t("copyDav"); iconName: "link"; onTriggered: { plume.copyText(agenda.web.davOf(calMenu.cal.id)); calToast.show(W.t("davCopied")) } }
        OMenuItem {
            readonly property string source: { agenda.web.rev; return calMenu.cal.followed && calMenu.cal.id ? agenda.web.calendar(calMenu.cal.id).source : "" }
            visible: source !== ""; height: visible ? implicitHeight : 0
            text: W.t("copySource"); iconName: "copy"; onTriggered: { plume.copyText(source); calToast.show(W.t("linkCopied")) }
        }
        OMenuItem { text: W.t("exportIcs"); iconName: "download"; onTriggered: { exportTo.calendarId = calMenu.cal.id; exportTo.currentFile = exportTo.currentFolder + "/" + encodeURIComponent(calMenu.cal.name.replace(/[\\/:*?"<>|]+/g, " ").trim()) + ".ics"; exportTo.open() } }
        OMenuItem { visible: !calMenu.cal.readonly; height: visible ? implicitHeight : 0; text: W.t("importIn"); iconName: "upload"; onTriggered: importDialog.show([], calMenu.cal.id) }
        OMenuItem { visible: calMenu.place > 0; height: visible ? implicitHeight : 0; text: W.t("moveUp"); iconName: "chevronUp"; onTriggered: agenda.moveCalendar(calMenu.cal.id, -1) }
        OMenuItem { visible: calMenu.place >= 0 && calMenu.place < calMenu.group.length - 1; height: visible ? implicitHeight : 0; text: W.t("moveDown"); iconName: "chevronDown"; onTriggered: agenda.moveCalendar(calMenu.cal.id, 1) }
        OMenuItem {
            visible: !calMenu.cal.behalf && !(calMenu.own && agenda.calendars.filter(c => !c.readonly && !c.shared).length < 2); height: visible ? implicitHeight : 0
            danger: true; iconName: calMenu.own ? "trash" : "close"
            text: calMenu.own ? W.t("delete") : W.t(calMenu.cal.followed ? "unfollow" : "leaveCal")
            onTriggered: view.removeCalendar(calMenu.cal)
        }
    }
    Item { anchors.fill: parent; anchors.rightMargin: view.covered; z: 50; Toast { id: calToast; undoKeys: false } }

    Connections {
        target: plume
        function onPlanRequested(address) {
            editor.openNew(null, false)
            editor.guests = [address.toLowerCase()]
        }
        function onCalendarRequested(what, value) {
            if (what === "invitations") {
                view.openPage("invites")
            } else if (["polls", "booking", "offers", "time", "trash"].indexOf(what) >= 0) {
                view.openPage(what)
            } else if (what === "import") {
                importDialog.show([], 0)
            } else if (what === "weeks") {
                agenda.loadWeeks()
                if (view.mode !== "week" || view.page) view.go("week")
                weeksMenu.x = (view.width - weeksMenu.width) / 2; weeksMenu.y = 72; weeksMenu.open()
            } else if (what === "subscribe") {
                followDialog.show(value)
            } else if (what === "date" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
                if (view.page) view.go(view.mode)          // invitations, polls…: back to the days
                view.anchor = new Date(value + "T00:00")
            } else if (what === "event") {
                const [id, start, rid] = value.split("|")
                view.anchor = new Date(start)
                if (view.mode !== "week" && view.mode !== "day")
                    view.go("week")
                Qt.callLater(() => view.openCard({ eventId: parseInt(id), rid: rid || "" }))
            }
        }
        function onEventProposed(e) {
            editor.openNew(null, false)
            if (e.mail)
                editor.fromMail(e)
            else
                editor.fill(e)
        }
        function onImportRequested(path) {
            importDialog.show([path], 0)
        }
    }
}
