// Agenda module: the capture line, the calendars and the month on the side, the account and settings at its
// foot; on the right the hero (the ring of the day, the title, what comes next, the views), then the day,
// week, month or schedule on a card.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/keys.js" as KeyNames
import "../components/colors.js" as Colors
import "../components/dates.js" as D

Rectangle {
    id: view
    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)
    property date anchor: new Date()
    property string mode: plume.prefs.cal_view || "week"     // the view it opens on: not a binding once changed
    property string sideTab: "calendars"
    property alias editor: editor
    property alias quick: quick
    property alias renamer: renamer
    property alias weekDialog: weekDialog
    property alias timeGrid: timeGrid
    property alias invitationKind: invitations.kind
    color: c.bg

    readonly property date rangeStart: mode === "week" ? D.startOfWeek(anchor)
                                     : mode === "month" ? D.startOfWeek(D.startOfMonth(anchor))
                                     : D.startOfDay(anchor)
    readonly property int rangeDays: mode === "week" ? 7 : mode === "month" ? 42 : mode === "agenda" ? agendaDays : 1
    property int agendaDays: 60                 // the schedule grows as one scrolls down it
    onAnchorChanged: agendaDays = 60
    onModeChanged: { agendaDays = 60; selection = []; slot = null }
    // the tasks of Tâches due in the range, beside the events (Réglages); read again when the window comes back
    property int tasksRevision: 0
    Connections { target: Qt.application; function onStateChanged() { if (Qt.application.state === Qt.ApplicationActive) view.tasksRevision++ } }
    readonly property var items: {
        agenda.revision; tasksRevision
        const events = agenda.occurrences(D.iso(rangeStart), rangeDays)
        return plume.prefs.cal_tasks === false ? events : events.concat(agenda.tasks(D.iso(rangeStart), rangeDays))
    }
    // the search: events of a year back to two years ahead, the next ones first
    property string query: ""
    readonly property var found: { agenda.revision; return query.trim().length >= 2 ? agenda.search(query) : [] }

    function title() {
        if (mode === "day")
            return D.capitalize(loc.toString(anchor, hero.narrow ? "ddd d MMM" : "dddd d MMMM yyyy"))
        if (mode === "week") {
            const s = rangeStart, e = D.addDays(rangeStart, shownDays - 1)
            const head = s.getMonth() === e.getMonth()
                ? D.capitalize(loc.standaloneMonthName(s.getMonth(), hero.narrow ? Locale.ShortFormat : Locale.LongFormat)) + " " + s.getFullYear()
                : D.capitalize(loc.monthName(s.getMonth(), Locale.ShortFormat)) + " – " + loc.monthName(e.getMonth(), Locale.ShortFormat) + " " + e.getFullYear()
            return head
        }
        return D.capitalize(loc.standaloneMonthName(anchor.getMonth(), hero.narrow ? Locale.ShortFormat : Locale.LongFormat)) + " " + anchor.getFullYear()
    }
    function step(n) {
        anchor = mode === "month" ? D.addMonths(anchor, n) : D.addDays(anchor, n * (mode === "week" ? 7 : mode === "agenda" ? 30 : 1))
    }
    // Day view of today: the ring of the day (docs/ROADMAP.md › Anneau), 8 h to 20 h, events in the action colour,
    // the elapsed part in saffron, a dot at the current time; beside it, what comes next.
    property date now: new Date()
    Timer { interval: 30000; running: view.visible; triggeredOnStart: true; repeat: true; onTriggered: view.now = new Date() }
    readonly property bool dayIsToday: mode === "day" && D.iso(anchor) === D.iso(now)
    readonly property var timedToday: dayIsToday ? items.filter(i => !i.allDay) : []
    function dayFrac(ts) {
        const d = new Date(ts * 1000)
        if (D.iso(d) !== D.iso(now)) return d < now ? 0 : 1
        return Math.max(0, Math.min(1, (d.getHours() + d.getMinutes() / 60 - 8) / 12))
    }
    function dayLine() {
        const t = now.getTime() / 1000, hm = ts => loc.toString(new Date(ts * 1000), "HH:mm")
        const cur = timedToday.find(i => i.startTs <= t && i.endTs > t)
        if (cur) return plume.t.day_now.replace("%1", hm(cur.endTs))
        const next = timedToday.find(i => i.startTs > t)
        if (!next) return plume.t.day_free
        const title = next.title || plume.t.untitled
        return next.startTs - t < 3600 ? plume.t.day_next_soon.replace("%1", title).replace("%2", Math.max(1, Math.round((next.startTs - t) / 60)))
                                      : plume.t.day_next.replace("%1", title).replace("%2", hm(next.startTs))
    }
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
        const n = agenda.eventCount(cal.id)
        const own = !cal.shared && !cal.followed
        choice.ask(own ? plume.t.cal_delete_title.replace("%1", cal.name) : plume.t.cal_remove_title.replace("%1", cal.name),
                   own ? plume.t.cal_delete_text.replace("%1", n) : cal.followed ? plume.t.cal_unfollow_text : plume.t.cal_unshare_text, [
            { id: "cancel", text: plume.t.cancel },
            { id: "delete", text: own ? plume.t.delete : plume.t.cal_remove, kind: "danger" }
        ], () => agenda.deleteCalendar(cal.id))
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
                renameField.forceActiveFocus()
                return
            }
            view.takeKeys()
        }
    }
    function takeKeys() {
        if (plume.module === "calendar" && !editor.visible && !renamer.visible && !quick.visible && !card.visible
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
    readonly property int shownDays: mode === "week" && plume.prefs.cal_workweek === true ? 5 : rangeDays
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
            agenda.openTask(occ.uid)
        else
            card.show(occ, item || view)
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
                                 && !renamer.opened && !weekDialog.opened && !namePrompt.opened
    // copy, paste, duplicate: also with the card of the selected event open
    readonly property bool clipKeys: plume.module === "calendar" && !editor.opened && !scope.opened && !quick.opened
                                     && !renamer.opened && !weekDialog.opened && !namePrompt.opened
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
    Shortcut { enabled: view.keys; sequence: "T"; onActivated: view.anchor = new Date() }
    Shortcut { enabled: view.keys; sequences: ["J", "Right"]; onActivated: view.step(1) }
    Shortcut { enabled: view.keys; sequences: ["K", "Left"]; onActivated: view.step(-1) }
    Shortcut { enabled: view.keys; sequence: "D"; onActivated: view.mode = "day" }
    Shortcut { enabled: view.keys; sequence: "W"; onActivated: view.mode = "week" }
    Shortcut { enabled: view.keys; sequence: "M"; onActivated: view.mode = "month" }
    Shortcut { enabled: view.keys; sequence: "A"; onActivated: view.mode = "agenda" }
    Shortcut { enabled: view.keys; sequences: [StandardKey.Find, "/"]; onActivated: { searchField.forceActiveFocus(); searchField.selectAll() } }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // ---- side: new event, the month, the calendars ----
        Rectangle {
            Layout.preferredWidth: 256
            Layout.fillHeight: true
            color: view.c.chrome
            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: view.c.hairline }

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 12; anchors.topMargin: 14
                spacing: 12

                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 4; Layout.bottomMargin: -2
                    spacing: 8
                    Text {
                        textFormat: Text.PlainText
                        text: plume.t.calendar
                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.9
                        color: view.c.famOrganize
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: D.capitalize(view.loc.standaloneMonthName(view.now.getMonth())) + " " + view.now.getFullYear()
                        font.family: "JetBrains Mono"; font.pixelSize: 11
                        color: view.c.muted
                        elide: Text.ElideRight
                    }
                }
                // the new-item line: opens the event editor
                Capture {
                    Layout.fillWidth: true
                    enabled: agenda.defaultCalendar > 0
                    tint: view.c.famOrganize
                    text: plume.t.new_event_hint
                    shortcut: plume.k("Ctrl N")
                    onClicked: view.newEvent(null, false)
                }

                // Calendars / Invitations / Tasks (Time-Blocking)
                RowLayout {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    spacing: 4
                    Repeater {
                        model: [["calendars", "calendar", plume.t.tab_calendars], ["invitations", "inbox", plume.t.tab_invitations], ["tasks", "checklist", plume.t.tasks]]
                        AbstractButton {
                            id: tab
                            required property var modelData
                            readonly property bool active: view.sideTab === modelData[0]
                            Layout.fillWidth: true         // the room left shared: a tab with a count is wider than the others
                            implicitWidth: tabLine.implicitWidth + 16
                            implicitHeight: 34
                            hoverEnabled: true
                            Accessible.role: Accessible.PageTab
                            Accessible.name: modelData[2]
                            onClicked: view.sideTab = modelData[0]
                            background: Rectangle {
                                radius: 7
                                border.width: tab.visualFocus ? 2 : 0; border.color: view.c.saffron
                                color: tab.active ? view.c.card : tab.hovered ? view.c.hover : "transparent"
                                Rectangle {
                                    visible: tab.active
                                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 10; rightMargin: 10 }
                                    height: 2; radius: 1; color: view.c.famOrganize
                                }
                            }
                            contentItem: Item {
                                Row {
                                    id: tabLine
                                    spacing: 5
                                    anchors.centerIn: parent
                                    Text {
                                        textFormat: Text.PlainText
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: tab.modelData[2]
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: tab.active ? Font.DemiBold : Font.Medium
                                        color: view.c.text
                                    }
                                    Rectangle {
                                        visible: tab.modelData[0] === "invitations" && agenda.pending > 0
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: Math.max(18, badge.implicitWidth + 8); height: 18; radius: 9
                                        color: view.c.saffron
                                        Text { id: badge; textFormat: Text.PlainText; anchors.centerIn: parent; text: agenda.pending; font.family: "JetBrains Mono"; font.pixelSize: 11; color: view.c.saffronText }
                                    }
                                }
                            }
                        }
                    }
                }

                Flickable {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    contentHeight: view.sideTab === "calendars" ? side.implicitHeight : view.sideTab === "invitations" ? invitations.implicitHeight : tasksSide.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}

                    ColumnLayout {
                        id: tasksSide
                        visible: view.sideTab === "tasks"
                        width: parent.width
                        spacing: 6
                        readonly property var items: { view.tasksRevision; agenda.revision; return view.sideTab === "tasks" ? agenda.openTasks() : [] }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            Layout.leftMargin: 4; Layout.rightMargin: 4; Layout.bottomMargin: 2
                            text: plume.t.cal_tasks_hint
                            wrapMode: Text.WordWrap
                            font.family: "Schibsted Grotesk"; font.pixelSize: 12
                            color: view.c.muted
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: tasksSide.items.length === 0
                            Layout.fillWidth: true
                            Layout.leftMargin: 4; Layout.topMargin: 12
                            text: plume.t.cal_tasks_empty
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.italic: true
                            color: view.c.faint
                        }
                        Repeater {
                            model: tasksSide.items
                            delegate: Rectangle {
                                id: taskCard
                                required property var modelData
                                Layout.fillWidth: true
                                implicitHeight: taskCol.implicitHeight + 14
                                radius: 8
                                color: taskDrag.containsMouse ? view.c.hover : view.c.card
                                border.width: 1; border.color: view.c.hairline
                                opacity: taskDrag.drag.active ? 0.55 : 1
                                Item {
                                    id: taskDragProxy
                                    width: taskCard.width; height: taskCard.height
                                    Drag.active: taskDrag.drag.active
                                    Drag.dragType: Drag.Automatic
                                    Drag.hotSpot.x: width / 2; Drag.hotSpot.y: height / 2
                                    Drag.mimeData: ({
                                        "application/x-orneos-link": JSON.stringify([{ url: modelData.url, title: modelData.title, kind: "task" }]),
                                        "text/plain": modelData.url
                                    })
                                }
                                MouseArea {
                                    id: taskDrag
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    drag.target: taskDragProxy
                                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                    onClicked: agenda.openTask(taskCard.modelData.uid)
                                }
                                RowLayout {
                                    id: taskCol
                                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; margins: 10 }
                                    spacing: 8
                                    Rectangle {
                                        width: 8; height: 8; radius: 4
                                        color: Colors.display(taskCard.modelData.color, theme.dark)
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 1
                                        Text {
                                            textFormat: Text.PlainText
                                            Layout.fillWidth: true
                                            text: (taskCard.modelData.marks ? taskCard.modelData.marks + " " : "") + taskCard.modelData.title
                                            elide: Text.ElideRight
                                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                                            color: view.c.text
                                        }
                                        Text {
                                            textFormat: Text.PlainText
                                            visible: taskCard.modelData.due !== "" || taskCard.modelData.listName !== ""
                                            Layout.fillWidth: true
                                            text: [taskCard.modelData.listName, taskCard.modelData.due].filter(x => x).join(" · ")
                                            elide: Text.ElideRight
                                            font.family: "JetBrains Mono"; font.pixelSize: 11
                                            color: view.c.muted
                                        }
                                    }
                                }
                            }
                        }
                    }

                    InvitationsPanel {
                        id: invitations
                        visible: view.sideTab === "invitations"
                        width: parent.width
                        onOpenRequested: invite => {
                            view.anchor = new Date(invite.start)
                            if (view.mode === "agenda" || view.mode === "month")
                                view.mode = "week"
                            Qt.callLater(() => view.openCard({ eventId: invite.eventId, rid: invite.rid }))
                        }
                    }

                    ColumnLayout {
                        id: side
                        visible: view.sideTab === "calendars"
                        width: parent.width
                        spacing: 4
                        Repeater {
                            model: [
                                { label: plume.t.my_calendars, shared: false },
                                { label: plume.t.shared_calendars, shared: true }
                            ]
                            ColumnLayout {
                                id: group
                                required property var modelData
                                readonly property var list: agenda.calendars.filter(c => c.shared === modelData.shared)
                                visible: list.length > 0
                                Layout.fillWidth: true
                                Layout.topMargin: modelData.shared ? 14 : 4
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    Layout.leftMargin: 4; Layout.bottomMargin: 2
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: group.modelData.label
                                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium; font.letterSpacing: 0.8
                                        font.capitalization: Font.AllUppercase
                                        color: view.c.muted
                                    }
                                    // new calendar, or one followed from a link
                                    OButton {
                                        id: addCalendar
                                        visible: !group.modelData.shared
                                        kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 24; implicitWidth: 24
                                        tip: plume.t.cal_add
                                        onClicked: addMenu.open()
                                        OMenu {
                                            id: addMenu
                                            y: addCalendar.height + 4
                                            OMenuItem { text: plume.t.cal_new; iconName: "calendar"; onTriggered: calDialog.openNew() }
                                            OMenuItem { text: plume.t.cal_subscribe_menu; iconName: "link"; onTriggered: calDialog.openSubscribe("") }
                                            OMenuItem { text: plume.t.cal_share_cloud; iconName: "people"; onTriggered: plume.openCloud("/apps/calendar/") }
                                        }
                                    }
                                }
                                Repeater {
                                    model: group.list
                                    AbstractButton {
                                        id: cal
                                        required property var modelData
                                        Layout.fillWidth: true
                                        implicitHeight: 34
                                        hoverEnabled: true
                                        Accessible.name: modelData.name
                                        Accessible.role: Accessible.CheckBox
                                        Accessible.checked: modelData.enabled
                                        onClicked: agenda.setEnabled(modelData.id, !modelData.enabled)
                                        TapHandler {
                                            acceptedButtons: Qt.RightButton
                                            onTapped: view.calendarMenu(cal.modelData, cal)
                                        }
                                        background: Rectangle { radius: 6; color: cal.hovered ? view.c.hover : "transparent" }
                                        contentItem: RowLayout {
                                            spacing: 10
                                            Rectangle {
                                                Layout.leftMargin: 6
                                                implicitWidth: 16; implicitHeight: 16; radius: 4
                                                color: cal.modelData.enabled ? Colors.display(cal.modelData.color, theme.dark) : "transparent"
                                                border.width: 1.5; border.color: Colors.display(cal.modelData.color, theme.dark)
                                                Icon { anchors.centerIn: parent; visible: cal.modelData.enabled; name: "check"; size: 12; color: theme.dark ? "#0A1424" : "white" }
                                            }
                                            Text {
                                                textFormat: Text.PlainText
                                                Layout.fillWidth: true
                                                text: cal.modelData.name
                                                elide: Text.ElideRight
                                                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                                color: view.c.text
                                            }
                                            Text {
                                                textFormat: Text.PlainText
                                                visible: cal.modelData.ownerName !== "" && !cal.hovered
                                                Layout.rightMargin: 4
                                                Layout.maximumWidth: 80
                                                text: cal.modelData.ownerName
                                                elide: Text.ElideRight
                                                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                                                color: view.c.muted
                                            }
                                            Icon {
                                                visible: cal.modelData.followed && !cal.hovered
                                                Layout.rightMargin: 6
                                                name: "link"; size: 13; color: view.c.faint
                                            }
                                            OButton {
                                                visible: cal.hovered || cal.visualFocus
                                                kind: "quiet"; iconName: "more"; iconSize: 14; height_: 24; implicitWidth: 24
                                                tip: plume.t.cal_options
                                                onClicked: view.calendarMenu(cal.modelData, this)
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: view.c.hairline }
                MiniMonth {
                    Layout.fillWidth: true
                    selected: view.anchor
                    weekBand: view.mode === "week"
                    onPicked: day => view.anchor = day
                }
                AccountBar {
                    Layout.fillWidth: true
                    Layout.leftMargin: -4; Layout.rightMargin: -4; Layout.bottomMargin: -6
                    name: plume.profile.name || ""
                    email: plume.profile.email || ""
                    initials: plume.profile.initials || ""
                    onSettingsRequested: plume.openSettings("")
                    OMenuItem { text: plume.t.account_manage; iconName: "user"; onTriggered: plume.openAccount() }
                    OMenuItem { visible: !signin.canSignOut; height: visible ? implicitHeight : 0; text: plume.t.reconnect; iconName: "refresh"; onTriggered: plume.openConnect() }
                    OMenuItem { visible: signin.canSignOut; height: visible ? implicitHeight : 0; text: plume.t.sign_out; iconName: "lock"; onTriggered: plume.openSettings("") }
                }
            }
        }

        // ---- main: toolbar, then the current view ----
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0
            Hero {
                id: hero
                Layout.fillWidth: true
                Layout.leftMargin: 16; Layout.rightMargin: 16; Layout.topMargin: 14; Layout.bottomMargin: 10
                tint: view.c.famOrganize
                // a window on half a screen: the title first, the views in a menu
                readonly property bool tight: width < 860
                readonly property bool narrow: width < 760
                titleSize: narrow ? 20 : 26
                kicker: view.dayIsToday ? plume.t.today
                      : view.mode === "week" ? plume.t.week_short.replace("%1", D.weekNumber(view.rangeStart)) : ""
                title: view.title()
                meta: view.dayIsToday ? view.dayLine() : ""
                // the only state of the sync ever shown: offline, with when the cloud last answered
                offline: !plume.connection.dav.online
                offlineText: plume.connection.dav.online ? "" : plume.offlineLine("dav")
                // Day view of today: the ring of the day (docs/ROADMAP.md › Anneau)
                leading: Ring {
                    visible: view.dayIsToday
                    width: visible ? 60 : 0; height: 60
                    lineWidth: 6
                    trackColor: view.c.accentLine
                    markerColor: view.c.saffron
                    markerOutline: view.c.card
                    marker: view.dayFrac(view.now.getTime() / 1000)
                    segments: [{ from: 0, to: view.dayFrac(view.now.getTime() / 1000), color: view.c.saffron }]
                        .concat(view.timedToday.map(i => ({ from: view.dayFrac(i.startTs) + 0.012, to: view.dayFrac(i.endTs) - 0.012, color: view.c.famOrganize })))
                    Accessible.role: Accessible.StaticText
                    Accessible.name: view.dayLine()
                }
                OTextField {
                    id: searchField
                    // a magnifier until it is used (the title of the day keeps its room), then a field
                    readonly property bool open_: activeFocus || text !== ""
                    Layout.preferredWidth: open_ ? 240 : 38
                    Behavior on Layout.preferredWidth { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                    iconName: "search"
                    placeholderText: open_ ? plume.t.cal_search_ph : ""
                    Accessible.name: plume.t.cal_search_ph
                    ToolTip.visible: !open_ && hovered
                    ToolTip.delay: 450
                    ToolTip.text: KeyNames.tip(plume.t.cal_search_ph + " (Ctrl+F)")
                    onTextChanged: searchTimer.restart()
                    onCleared: view.query = ""
                    Keys.onEscapePressed: { text = ""; view.query = ""; focus = false }
                    Timer { id: searchTimer; interval: 220; onTriggered: view.query = searchField.text }
                }
                OButton {
                    id: weeksButton
                    kind: "quiet"
                    visible: view.mode === "week" && agenda.defaultCalendar > 0 && !(hero.narrow && searchField.open_)
                    iconName: "repeat"
                    text: hero.tight ? "" : plume.t.cal_weeks
                    Accessible.name: plume.t.cal_weeks
                    tip: hero.tight ? plume.t.cal_weeks + " · " + plume.t.cal_weeks_tip : plume.t.cal_weeks_tip
                    onClicked: {
                        agenda.loadWeeks()
                        const p = weeksButton.mapToItem(view, 0, weeksButton.height + 4)
                        weeksMenu.x = Math.min(p.x, view.width - weeksMenu.implicitWidth - 8)
                        weeksMenu.y = p.y
                        weeksMenu.open()
                    }
                }
                OButton { visible: !(hero.narrow && searchField.open_); kind: "quiet"; text: plume.t.today; onClicked: { searchField.clear(); view.anchor = new Date() } }
                OButton { kind: "quiet"; iconName: "chevronLeft"; tip: plume.t.previous; implicitWidth: 34; onClicked: view.step(-1) }
                OButton { kind: "quiet"; iconName: "chevronRight"; tip: plume.t.next; implicitWidth: 34; onClicked: view.step(1) }
                OButton {
                    id: viewButton
                    readonly property var names: ({ day: plume.t.view_day, week: plume.t.view_week, month: plume.t.view_month, agenda: plume.t.view_agenda })
                    visible: hero.narrow
                    kind: "secondary"
                    text: names[view.mode] || ""
                    iconName: "chevronDown"; iconSize: 14
                    onClicked: viewMenu.open()
                    OMenu {
                        id: viewMenu
                        x: viewButton.width - width; y: viewButton.height + 4
                        Repeater {
                            model: [["day", "D"], ["week", "W"], ["month", "M"], ["agenda", "A"]]
                            OMenuItem {
                                required property var modelData
                                text: viewButton.names[modelData[0]]
                                hint: modelData[1]
                                iconName: view.mode === modelData[0] ? "check" : "calendar"
                                onTriggered: view.mode = modelData[0]
                            }
                        }
                    }
                }
                Rectangle {
                    visible: !hero.narrow
                    Layout.leftMargin: 6
                    implicitWidth: segments.implicitWidth + 6
                    implicitHeight: 34
                    radius: 9
                    color: view.c.bg
                    border.width: 1; border.color: view.c.line
                    Row {
                        id: segments
                        anchors.centerIn: parent
                        spacing: 0
                        Repeater {
                            model: [["day", plume.t.view_day], ["week", plume.t.view_week], ["month", plume.t.view_month], ["agenda", plume.t.view_agenda]]
                            AbstractButton {
                                id: seg
                                required property var modelData
                                readonly property bool active: view.mode === modelData[0]
                                height: 28
                                width: segLabel.implicitWidth + 22
                                hoverEnabled: true
                                onClicked: view.mode = modelData[0]
                                Accessible.role: Accessible.RadioButton
                                Accessible.checked: active
                                background: Rectangle {
                                    radius: 7
                                    color: seg.active ? view.c.card : "transparent"
                                    border.width: seg.active && theme.dark ? 1 : 0; border.color: view.c.line
                                }
                                contentItem: Text {
                                    id: segLabel
                                    textFormat: Text.PlainText
                                    text: seg.modelData[1]
                                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    font.weight: seg.active ? Font.DemiBold : Font.Medium
                                    color: seg.active || seg.hovered ? view.c.text : view.c.muted
                                }
                            }
                        }
                    }
                }
            }

            Surface {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.leftMargin: 16; Layout.rightMargin: 16; Layout.bottomMargin: 16
            StackLayout {
                anchors.fill: parent
                anchors.margins: 1
                clip: true
                currentIndex: view.query.trim().length >= 2 ? 3 : view.mode === "month" ? 1 : view.mode === "agenda" ? 2 : 0
                TimeGrid {
                    id: timeGrid
                    start: view.rangeStart
                    days: view.mode === "day" ? 1 : plume.prefs.cal_workweek === true ? 5 : 7
                    items: view.mode === "day" || view.mode === "week" ? view.items : []
                    selected: view.selectedKeys
                    slot: view.slot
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
                        if (it.kind === "task") {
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
                AgendaList {
                    start: view.rangeStart
                    items: view.mode === "agenda" ? view.items : []
                    onEventClicked: (occ, item) => view.openCard(occ, item)
                    onMoreWanted: if (view.agendaDays < 730) view.agendaDays += 60
                }
                AgendaList {
                    searching: true
                    start: new Date(2000, 0, 1)
                    items: view.found
                    emptyText: plume.t.cal_search_none.replace("%1", view.query.trim())
                    onEventClicked: (occ, item) => {
                        view.anchor = new Date(occ.start)
                        view.openCard(occ, item)
                    }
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
        }
    }

    EventCard {
        id: card
        onAboutToHide: view.dismissedAt = Date.now()
        onClosed: view.regainKeys()
        onEditRequested: info => view.editEvent(info)
        onDeleteRequested: info => view.deleteEvent(info)
        onDuplicateRequested: info => editor.openDuplicate(info)
        onPrepareRequested: event => mailView.prep.show(event, null)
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
    CalendarDialog { id: calDialog }
    OMenu {
        id: calMenu
        heading: view.menuCalendar.name || ""
        OMenuItem {
            visible: !view.menuCalendar.shared; height: visible ? implicitHeight : 0
            text: plume.t.cal_edit; iconName: "draft"
            onTriggered: calDialog.openEdit(view.menuCalendar)
        }
        OMenuItem {
            text: view.menuCalendar.enabled ? plume.t.cal_hide : plume.t.cal_show; iconName: "eye"
            onTriggered: agenda.setEnabled(view.menuCalendar.id, !view.menuCalendar.enabled)
        }
        OMenuItem {
            text: plume.t.cal_only; iconName: "check"
            onTriggered: {
                for (const c of agenda.calendars)
                    agenda.setEnabled(c.id, c.id === view.menuCalendar.id)
            }
        }
        OMenuItem {
            visible: !view.menuCalendar.readonly && agenda.calendars.filter(c => !c.readonly).length > 1; height: visible ? implicitHeight : 0
            text: plume.t.cal_make_default; iconName: "star"
            onTriggered: plume.setPref("cal_default", view.menuCalendar.id)
        }
        OMenuItem {
            visible: !view.menuCalendar.shared && !view.menuCalendar.followed; height: visible ? implicitHeight : 0
            text: plume.t.cal_share_cloud; iconName: "people"
            onTriggered: plume.openCloud("/apps/calendar/")
        }
        OMenuItem {
            visible: !(view.menuCalendar.personal && !view.menuCalendar.shared)
            height: visible ? implicitHeight : 0
            danger: true
            text: !view.menuCalendar.shared && !view.menuCalendar.followed ? plume.t.cal_delete : plume.t.cal_remove
            iconName: "trash"
            onTriggered: view.removeCalendar(view.menuCalendar)
        }
    }
    Toast { id: calToast; undoKeys: false }

    Connections {
        target: plume
        function onPlanRequested(address) {
            editor.openNew(null, false)
            editor.guests = [address.toLowerCase()]
        }
        function onCalendarRequested(what, value) {
            if (what === "invitations") {
                view.sideTab = "invitations"
                view.invitationKind = "new"
            } else if (what === "subscribe") {
                calDialog.openSubscribe(value)
            } else if (what === "date" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
                view.anchor = new Date(value + "T00:00")
            } else if (what === "event") {
                const [id, start, rid] = value.split("|")
                view.anchor = new Date(start)
                if (view.mode === "agenda" || view.mode === "month")
                    view.mode = "week"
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
            const n = agenda.importFile(path)
            plume.toast(plume.t.imported_events.replace("%1", n))
        }
    }
}
