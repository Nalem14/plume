// Day and week views: day headers, the band of all-day and multi-day events (one bar across the days they
// cover), then 24 hours that scroll. Overlapping events sit side by side. The saffron line is now.
// With the mouse: a click on an empty slot selects it (where Ctrl+V pastes, what Entrée creates), a second click
// or a double click there opens the quick creation, and so does a drag over the slots (one that long); an event
// of mine moves by dragging it (to another time or day, or up into the band: a whole day; a bar of the band down
// into the hours: timed), its upper and lower edges change its times; Ctrl+drag copies it there instead, Alt+drag goes by 5 minutes;
// with several selected, they all move together; Maj+drag over empty slots selects the events there (a lasso);
// Ctrl+click adds one to the selection; a double click renames it; a right click opens the menu of the event or
// the slot. The change shows at once; a recurring event first asks which occurrences (moveRequested).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "../components/colors.js" as Colors
import "words.js" as W

Rectangle {
    id: grid
    property date start: D.startOfWeek(new Date())
    property int days: 7
    property var items: []
    signal eventClicked(var occ, Item anchorItem)
    signal eventToggled(var occ)                     // Ctrl or Maj + click: in or out of the selection
    signal slotSelected(date from, date to, bool allDay)
    signal slotActivated(date from, date to, bool allDay, Item anchorItem)
    signal menuRequested(var occ, date when, bool allDay, Item item, real x, real y)
    signal dayClicked(date day)
    signal moveRequested(var occ, date from, date to, bool allDay)
    signal renameRequested(var occ, Item item)
    signal lassoSelected(var list)
    signal copyRequested(var occ, date from, date to)
    property var selected: ({})                      // key → true: the selected events (a ring around them)
    property var slot: null                          // {from, to, allDay}: the selected empty slot
    property var moves: []                           // what Ornis proposes to move: [{occ, start, end}]: where it was, dashed, and where it would go
    property var pickGuests: []                      // those the times must suit too
    property var picks: null                         // proposing times: [seconds], painted by a click (null: not proposing)
    property int pickLength: 60
    signal pickToggled(real seconds)
    readonly property int slotLength: agenda.web.prefs.minutes || 60
    // ---- the hours shown: mine, the night folded in one line above and below ----
    property bool full: false
    readonly property bool folded: agenda.web.prefs.fold !== false && !full
    readonly property int first: folded ? agenda.web.prefs.from * 60 : 0
    readonly property int last: folded ? agenda.web.prefs.to * 60 : 1440
    onFoldedChanged: Qt.callLater(scrollToMorning)
    readonly property real minY: first * hourH / 60
    readonly property real maxY: Math.max(minY, last * hourH / 60 - flick.height)
    // an event out of the hours shown opens them (a search, a notification, the tests)
    function reveal(minutes) { if (minutes < first || minutes > last) full = true }
    // a point of the hours in the window (the tests click there)
    function pointAt(col, minutes) { return hours.mapToItem(null, gutter + (col + 0.5) * colW, minutes * hourH / 60 + 6) }
    // a moment brought to the screen, with some room above it
    function show(d) { const m = D.minutes(d); reveal(m); Qt.callLater(() => { const y = m * hourH / 60; if (y < flick.contentY || y > flick.contentY + flick.height - hourH) scrollTo(Math.max(0, m - 60)) }) }
    function scrollTo(minutes) { reveal(minutes); flick.contentY = Math.max(minY, Math.min(minutes * hourH / 60, maxY)) }
    function bandPoint(col) { return band.mapToItem(null, gutter + (col + 0.5) * colW, band.height / 2) }
    function slotItem() { return slot && slot.allDay ? bandMark : slotMark }
    // a click on an empty slot: selected, then created on the second click
    function pick(from, allDay, mouse) {
        if (picks !== null) {
            if (!allDay && mouse.button === Qt.LeftButton)
                pickToggled(from.getTime() / 1000)
            return false
        }
        const to = allDay ? D.addDays(from, 1) : new Date(from.getTime() + slotLength * 60000)
        if (mouse.button === Qt.RightButton) {
            slotSelected(from, to, allDay)
            return true
        }
        if (slot && slot.allDay === allDay && +slot.from === +from)
            slotActivated(slot.from, slot.to, allDay, slotItem())
        else
            slotSelected(from, to, allDay)
        return false
    }
    function activate(from, allDay) {
        if (picks !== null)
            return
        const to = allDay ? D.addDays(from, 1) : new Date(from.getTime() + slotLength * 60000)
        slotSelected(from, to, allDay)
        Qt.callLater(() => slotActivated(from, to, allDay, slotItem()))
    }
    signal externalDropped(var links, date from, date to)

    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)
    readonly property string zone2: agenda.web.prefs.zone2 || ""
    readonly property int shift2: zone2 ? agenda.web.zoneShift(zone2, D.iso(start)) : 0      // minutes ahead of here
    readonly property real gutter: zone2 ? 84 : 56
    // Réglages › Hauteur des heures: « fit » shares the room, never too tight to read
    readonly property real hourH: ({ compact: 40, normal: 56, large: 76 })[agenda.web.prefs.height] || Math.max(44, flick.height / Math.max(1, (last - first) / 60))
    readonly property var loads: { agenda.web.rev; return agenda.web.loads(D.iso(start), days) }
    readonly property real colW: (width - gutter) / days
    // minutes: what a drag moves by, « Précision de la grille » of the settings; Alt held: 5
    readonly property int step: { const x = String(agenda.web.settings.slotDuration || "").split(":"); return Math.max(5, (parseInt(x[0]) || 0) * 60 + (parseInt(x[1]) || 0) || 15) }
    property bool fine: false
    readonly property int snap: fine ? 5 : step
    property date now: new Date()

    color: c.card

    Timer { interval: 60000; running: true; repeat: true; onTriggered: grid.now = new Date() }

    readonly property bool holdsNow: dayIndex(now) >= 0 && dayIndex(now) < days
    function dayStart(i) { return D.addDays(grid.start, i) }
    function dayIndex(d) { return Math.round((D.startOfDay(d) - D.startOfDay(grid.start)) / 86400000) }
    function long_(occ) { return occ.allDay || (new Date(occ.end) - new Date(occ.start)) >= 86400000 }

    // the band: all-day events and those of 24 hours or more, one bar each, in lanes
    readonly property var bars: {
        const list = items.filter(o => long_(o)).map(o => {
            const s = new Date(o.start), e = new Date(o.end)
            const last = new Date(+e === +s ? +e : e - 1)
            return { occ: o, from: Math.max(0, dayIndex(s)), to: Math.min(days - 1, dayIndex(last)),
                     cutLeft: dayIndex(s) < 0, cutRight: dayIndex(last) > days - 1 }
        }).filter(b => b.from <= days - 1 && b.to >= 0 && b.to >= b.from)
        list.sort((a, b) => a.from - b.from || (b.to - b.from) - (a.to - a.from))
        const lanes = []
        for (const b of list) {
            let lane = lanes.findIndex(end => end < b.from)
            if (lane < 0) { lane = lanes.length; lanes.push(-1) }
            lanes[lane] = b.to
            b.lane = lane
        }
        return list
    }
    readonly property int bandRows: Math.max(1, bars.reduce((m, b) => Math.max(m, b.lane + 1), 0))

    function timed(i) {
        const ds = dayStart(i), de = D.addDays(ds, 1)
        const out = []
        for (const occ of items) {
            if (long_(occ))
                continue
            const s = new Date(occ.start), e = new Date(occ.end)
            if (!(s < de && (e > ds || (+e === +s && s >= ds))))
                continue
            const top = D.onDay(s, ds) * hourH / 60
            const bottom = Math.max(D.onDay(s, ds) + (e - s > 0 ? 15 : 0), D.onDay(e, ds)) * hourH / 60
            out.push({ occ: occ, top: top, height: Math.max(22, bottom - top), cutTop: s < ds, cutBottom: e > de })
        }
        return D.layoutDay(out)
    }

    function scrollToMorning() {
        let target = Math.max(first, agenda.web.prefs.from * 60 - 30) * hourH / 60
        for (let i = 0; i < days; ++i)
            if (D.sameDay(dayStart(i), now))
                if (now.getHours() * 60 < last)
                    target = (now.getHours() - 1.5) * hourH
        flick.contentY = Math.max(minY, Math.min(target, maxY))
    }
    onStartChanged: Qt.callLater(scrollToMorning)
    onHourHChanged: Qt.callLater(scrollToMorning)
    Component.onCompleted: Qt.callLater(scrollToMorning)

    // ---- dragging: one ghost for creating, moving or lengthening ------------------------------------------
    // ghost: {kind: "create"|"move"|"copy"|"resize"|"lasso"|"band", col, from, to (minutes of that day), occ}
    // "band": an event dropped on the band (col, span days); "lasso": col0..col, from..to
    property var ghost: null
    function minutesAt(y) { return Math.max(0, Math.min(24 * 60, Math.round(y / hourH * 60 / snap) * snap)) }
    function colAt(x) { return Math.max(0, Math.min(days - 1, Math.floor((x - gutter) / colW))) }
    function at(col, minutes) {
        const d = dayStart(col)
        return new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, minutes)
    }
    // near the top or the bottom of the hours, a drag scrolls them (an event of the morning dragged to the evening):
    // the MouseArea that drags says where the pointer is, and is asked again once the hours have moved under it
    property var dragging: null          // {area, x, y}: x, y in the view of the hours
    function watch(area, mouse) {
        if (!ghost) { dragging = null; return }
        const p = area.mapToItem(flick, mouse.x, mouse.y)
        dragging = { area: area, x: p.x, y: p.y }
    }
    readonly property int edge: {
        if (!dragging || !ghost || ghost.kind === "band" || dragging.y < -6)
            return 0
        const zone = 34, up = zone - dragging.y, down = dragging.y - (flick.height - zone)
        return up > 0 ? -Math.min(zone, up) : down > 0 ? Math.min(zone, down) : 0
    }
    Timer {
        // a pause before it starts: on its way to the band of the whole days, a drag passes there
        property int ticks: 0
        interval: 16; repeat: true
        running: grid.edge !== 0
        onRunningChanged: ticks = 0
        onTriggered: {
            if (++ticks < 14)
                return
            const before = flick.contentY
            flick.contentY = Math.max(grid.minY, Math.min(grid.maxY, before + grid.edge / 3))
            const d = grid.dragging
            if (flick.contentY === before || !d || !d.area)
                return
            const p = d.area.mapFromItem(flick, d.x, d.y)
            d.area.follow({ x: p.x, y: p.y })
        }
    }
    function finish() {
        const g = ghost
        ghost = null
        dragging = null
        fine = false
        if (!g)
            return
        if (g.kind === "lasso") {
            const c0 = Math.min(g.col0, g.col), c1 = Math.max(g.col0, g.col)
            const lo = Math.min(g.from, g.to), hi = Math.max(g.from, g.to)
            const found = []
            for (let i = c0; i <= c1; ++i)
                for (const t of timed(i)) {
                    const s = new Date(t.occ.start), e = new Date(t.occ.end), ds = dayStart(i)
                    if (D.onDay(s, ds) < hi && D.onDay(e, ds) > lo && !found.some(f => f.key === t.occ.key))
                        found.push(t.occ)
                }
            lassoSelected(found)
        } else if (g.kind === "band") {
            const from = dayStart(g.col)
            if (g.copy && !g.occ.allDay)           // a copy keeps its hours, on that day
                copyRequested(g.occ, at(g.col, D.minutes(new Date(g.occ.start))), at(g.col, D.minutes(new Date(g.occ.start))))
            else if (g.copy)
                copyRequested(g.occ, from, D.addDays(from, g.span))
            else if (!g.occ.allDay || g.col !== g.startCol)
                moveRequested(g.occ, from, D.addDays(from, g.span), true)
        } else if (g.kind === "create") {
            const from = at(g.col, Math.min(g.from, g.to)), to = at(g.col, Math.max(g.from, g.to))
            slotSelected(from, to, false)
            Qt.callLater(() => slotActivated(from, to, false, slotMark))
        } else if (g.kind === "copy") {
            if (g.from !== g.startFrom || g.col !== g.startCol || g.occ.allDay)
                copyRequested(g.occ, at(g.col, g.from), at(g.col, g.to))
        } else if (g.from !== g.startFrom || g.to !== g.startTo || g.col !== g.startCol || long_(g.occ))
            moveRequested(g.occ, at(g.col, g.from), at(g.col, g.to), false)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // day headers
        Row {
            Layout.fillWidth: true
            Layout.preferredHeight: 56
            // the time zones shown: a second one beside mine
            Item {
                width: grid.gutter; height: 56
                Row {
                    visible: grid.zone2 !== ""
                    anchors { right: parent.right; rightMargin: 6; bottom: parent.bottom; bottomMargin: 6 }
                    spacing: 5
                    Repeater {
                        model: [grid.zone2, agenda.web.homeZone]
                        Text {
                            required property string modelData
                            required property int index
                            textFormat: Text.PlainText
                            width: 36
                            elide: Text.ElideRight
                            horizontalAlignment: Text.AlignRight
                            text: modelData.split("/").pop().replace(/_/g, " ")
                            font.family: "JetBrains Mono"; font.pixelSize: 9
                            color: index ? grid.c.muted : grid.c.faint
                        }
                    }
                }
            }
            Repeater {
                model: grid.days
                AbstractButton {
                    id: head
                    required property int index
                    readonly property date day: grid.dayStart(index)
                    readonly property bool today: D.sameDay(day, grid.now)
                    width: grid.colW; height: 56
                    hoverEnabled: true
                    Accessible.name: grid.loc.toString(day, Locale.LongFormat)
                    onClicked: grid.dayClicked(day)
                    background: Rectangle {
                        color: head.today && grid.days > 1 ? (head.hovered ? grid.c.saffronTint : Qt.alpha(grid.c.saffronTint, 0.8))
                             : head.hovered ? grid.c.hover : head.day.getDay() % 6 === 0 ? grid.c.bg : "transparent"
                        topLeftRadius: 0
                        Rectangle { width: 1; height: parent.height; color: grid.c.cellLine }
                        Rectangle { visible: head.today; anchors.bottom: parent.bottom; width: parent.width; height: 3; color: grid.c.saffron }
                    }
                    contentItem: Item {
                        Row {
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 7
                            Text {
                                id: headDay
                                textFormat: Text.PlainText
                                text: head.day.getDate()
                                font.family: "Schibsted Grotesk"; font.pixelSize: head.width < 62 ? 17 : 24; font.weight: Font.Bold; font.letterSpacing: -0.6
                                color: head.today ? (theme.dark ? grid.c.saffronInk : grid.c.text) : grid.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                anchors.baseline: headDay.baseline
                                text: grid.loc.dayName(head.day.getDay(), head.width < 70 ? Locale.NarrowFormat : Locale.ShortFormat).replace(".", "")
                                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                                color: head.today ? grid.c.saffronInk : grid.c.muted
                            }
                        }
                        // the hours taken that day
                        Text {
                            readonly property int load: (grid.loads[head.index] || { load: 0 }).load
                            textFormat: Text.PlainText
                            visible: load > 0 && head.width > 104
                            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                            text: W.durShort(load)
                            font.family: "JetBrains Mono"; font.pixelSize: 11
                            color: head.today ? grid.c.saffronInk : grid.c.muted
                        }
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: grid.c.cellLine }

        // the band: a click on an empty day creates an all-day event there
        Item {
            id: band
            Layout.fillWidth: true
            Layout.preferredHeight: grid.bandRows * 26 + 6
            Text {
                textFormat: Text.PlainText
                width: grid.gutter - 8; height: parent.height
                horizontalAlignment: Text.AlignRight; verticalAlignment: Text.AlignVCenter
                text: plume.t.all_day_short
                font.family: "JetBrains Mono"; font.pixelSize: 11
                color: grid.c.muted
            }
            Repeater {
                model: grid.days
                MouseArea {
                    required property int index
                    x: grid.gutter + index * grid.colW
                    width: grid.colW; height: band.height
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                    cursorShape: Qt.PointingHandCursor
                    Accessible.role: Accessible.Button
                    Accessible.name: plume.t.new_all_day
                    onPressed: grid.forceActiveFocus()
                    onClicked: mouse => {
                        if (grid.pick(grid.dayStart(index), true, mouse))
                            grid.menuRequested(null, grid.dayStart(index), true, this, mouse.x, mouse.y)
                    }
                    onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton) grid.activate(grid.dayStart(index), true) }
                    Rectangle { width: 1; height: parent.height; color: grid.c.cellLine }
                }
            }
            // the selected day of the band
            Rectangle {
                id: bandMark
                readonly property int col: grid.slot && grid.slot.allDay ? grid.dayIndex(grid.slot.from) : -1
                visible: col >= 0 && col < grid.days
                x: grid.gutter + col * grid.colW + 2; y: 2
                width: grid.colW - 4; height: band.height - 4
                radius: 5
                color: Colors.tint(grid.c.action, theme.dark ? 0.16 : 0.08)
                border.width: 1.5; border.color: grid.c.action
                Text {
                    textFormat: Text.PlainText
                    anchors.fill: parent; anchors.leftMargin: 8
                    visible: grid.bars.every(b => b.from > bandMark.col || b.to < bandMark.col)
                    verticalAlignment: Text.AlignVCenter
                    text: "+ " + plume.t.new_all_day
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    color: grid.c.action
                }
            }
            // where a dragged event lands in the band (a whole day, or its days)
            Rectangle {
                visible: !!grid.ghost && grid.ghost.kind === "band"
                readonly property var g: grid.ghost && grid.ghost.kind === "band" ? grid.ghost : { col: 0, span: 1, occ: null }
                readonly property color tone: g.occ ? Colors.display(g.occ.color, theme.dark) : grid.c.action
                x: grid.gutter + g.col * grid.colW + 4; y: 3
                width: Math.min(g.span, grid.days - g.col) * grid.colW - 8; height: Math.max(24, band.height - 6)
                z: 2
                radius: 5
                color: Qt.rgba(tone.r, tone.g, tone.b, theme.dark ? 0.38 : 0.22)
                border.width: 1.5; border.color: tone
                Text {
                    textFormat: Text.PlainText
                    anchors.fill: parent; anchors.leftMargin: 8
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: (parent.g.copy ? "+ " : "") + (parent.g.occ ? parent.g.occ.title || plume.t.untitled : "")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    color: grid.c.text
                }
            }
            Repeater {
                model: grid.bars
                AbstractButton {
                    id: chip
                    required property var modelData
                    x: grid.gutter + modelData.from * grid.colW + 4
                    y: 3 + modelData.lane * 26
                    width: (modelData.to - modelData.from + 1) * grid.colW - 8
                    height: 24
                    hoverEnabled: true
                    opacity: grid.ghost && grid.ghost.occ && !grid.ghost.copy && grid.ghost.kind !== "copy" && grid.ghost.occ.key === modelData.occ.key ? 0.35
                           : modelData.occ.myStatus === "DECLINED" ? 0.55 : 1
                    Accessible.name: (modelData.occ.title || plume.t.untitled)
                    onClicked: grid.eventClicked(modelData.occ, chip)
                    MouseArea {
                        id: chipMover
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                        readonly property bool canMove: (chip.modelData.occ.movable || !!chip.modelData.occ.placeable)
                                                        && !chip.modelData.cutLeft && !chip.modelData.cutRight
                        cursorShape: pressed && moved ? (copying ? Qt.DragCopyCursor : Qt.ClosedHandCursor) : Qt.PointingHandCursor
                        preventStealing: true
                        property point origin
                        property bool moved: false
                        property bool copying: false
                        onPressed: mouse => {
                            grid.forceActiveFocus()
                            origin = mapToItem(band, mouse.x, mouse.y)
                            moved = false
                            copying = !chip.modelData.occ.task && !!(mouse.modifiers & Qt.ControlModifier)
                        }
                        onPositionChanged: mouse => { follow(mouse); grid.watch(this, mouse) }
                        function follow(mouse) {
                            if (mouse.modifiers !== undefined) grid.fine = !!(mouse.modifiers & Qt.AltModifier)
                            if (!(pressedButtons & Qt.LeftButton) || !canMove)
                                return
                            const p = mapToItem(band, mouse.x, mouse.y)
                            if (!grid.ghost && Math.abs(p.x - origin.x) < 6 && Math.abs(p.y - origin.y) < 6)
                                return
                            moved = true
                            const b = chip.modelData
                            const grab = grid.colAt(origin.x) - b.from
                            if (p.y < band.height + 4) {
                                const span = b.to - b.from + 1
                                const col = Math.max(0, Math.min(grid.days - 1, grid.colAt(p.x) - grab))
                                grid.ghost = { kind: "band", occ: b.occ, col: col, span: span, startCol: b.from, copy: copying }
                            } else {
                                // into the hours: a timed event of the usual length, where the pointer is
                                const h = mapToItem(hours, mouse.x, mouse.y)
                                const lasting = b.occ.task ? b.occ.minutes || 30 : grid.slotLength
                                const f = Math.max(0, Math.min(24 * 60 - lasting, grid.minutesAt(h.y)))
                                grid.ghost = { kind: copying ? "copy" : "move", occ: b.occ, col: grid.colAt(h.x), from: f,
                                               to: f + lasting, startCol: -1, startFrom: -1, startTo: -1 }
                            }
                        }
                        onReleased: grid.finish()
                        onCanceled: { grid.ghost = null; grid.dragging = null }
                        onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton) grid.renameRequested(chip.modelData.occ, chip) }
                        onClicked: mouse => {
                            if (moved)
                                return
                            if (mouse.button === Qt.RightButton)
                                grid.menuRequested(chip.modelData.occ, new Date(chip.modelData.occ.start), true, chip, mouse.x, mouse.y)
                            else if (mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.MetaModifier))
                                grid.eventToggled(chip.modelData.occ)
                            else
                                grid.eventClicked(chip.modelData.occ, chip)
                        }
                    }
                    Rectangle {
                        visible: !!grid.selected[chip.modelData.occ.key]
                        anchors.fill: parent; anchors.margins: -2; radius: 7
                        color: "transparent"; border.width: 2; border.color: grid.c.action
                    }
                    background: Rectangle {
                        radius: 5
                        // a task of Tâches: outlined, a ring before its title
                        color: chip.modelData.occ.task ? (chip.hovered ? grid.c.hover : "transparent")
                               : Colors.over(Colors.tint(Colors.display(chip.modelData.occ.color, theme.dark), 1), (theme.dark ? 0.32 : 0.16) + (chip.hovered ? 0.06 : 0), grid.c.card)
                        border.width: chip.modelData.occ.myStatus === "NEEDS-ACTION" || chip.modelData.occ.task ? 1.5 : 0
                        border.color: Colors.display(chip.modelData.occ.color, theme.dark)
                    }
                    contentItem: Text {
                        textFormat: Text.PlainText
                        leftPadding: chip.modelData.cutLeft ? 4 : 8; rightPadding: 6
                        text: (chip.modelData.cutLeft ? "‹ " : "") + (chip.modelData.occ.task ? "○ " + (chip.modelData.occ.time ? chip.modelData.occ.time + " " : "") : "")
                              + (chip.modelData.occ.title || plume.t.untitled)
                        elide: Text.ElideRight
                        verticalAlignment: Text.AlignVCenter
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                        font.strikeout: chip.modelData.occ.myStatus === "DECLINED"
                        color: grid.c.text
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: grid.c.cellLine }

        FoldLine { above: true }
        // the hours
        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: grid.last * grid.hourH / 60
            topMargin: -grid.minY
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            interactive: grid.ghost === null
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

            Item {
                id: hours
                width: flick.width; height: 24 * grid.hourH

                Repeater {
                    model: 24
                    Item {
                        required property int index
                        y: index * grid.hourH
                        width: parent.width; height: grid.hourH
                        Rectangle { x: grid.gutter; width: parent.width - grid.gutter; height: 1; color: grid.c.hourLine; visible: index > 0 }
                        Text {
                            textFormat: Text.PlainText
                            visible: index > 0
                            width: grid.gutter - 10; y: -7
                            horizontalAlignment: Text.AlignRight
                            text: index + ":00"
                            font.family: "JetBrains Mono"; font.pixelSize: 11
                            color: grid.c.muted
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: index > 0 && grid.zone2 !== ""
                            width: 38; y: -7
                            horizontalAlignment: Text.AlignRight
                            text: W.hm(((index * 60 + grid.shift2) % 1440 + 1440) % 1440)
                            font.family: "JetBrains Mono"; font.pixelSize: 10
                            color: grid.c.faint
                        }
                    }
                }

                Repeater {
                    model: grid.days
                    Item {
                        id: column
                        required property int index
                        readonly property date day: grid.dayStart(index)
                        x: grid.gutter + index * grid.colW
                        width: grid.colW; height: parent.height
                        Rectangle { anchors.fill: parent; color: grid.c.bg; opacity: 0.55; visible: column.day.getDay() % 6 === 0 }
                        Rectangle {
                            anchors.fill: parent
                            visible: grid.days > 1 && D.sameDay(column.day, grid.now)
                            color: Qt.alpha(grid.c.saffronTint, theme.dark ? 0.35 : 0.45)
                        }
                        // proposing times: what is free, long enough, in green
                        Repeater {
                            model: grid.picks === null ? [] : agenda.web.freeTimes(D.iso(column.day), grid.pickLength, 12, grid.pickGuests)
                            Rectangle {
                                required property var modelData
                                x: 2; width: column.width - 4
                                y: modelData[0] * grid.hourH / 60; height: (modelData[1] - modelData[0]) * grid.hourH / 60
                                radius: 8
                                color: grid.c.okTint
                            }
                        }
                        Rectangle { width: 1; height: parent.height; color: grid.c.cellLine }
                        // a click: an event of the default length; a drag: one that long
                        MouseArea {
                            anchors.fill: parent
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            property real pressY: 0
                            property bool moved: false
                            preventStealing: true
                            property real pressX: 0
                            property bool lasso: false
                            onPressed: mouse => { grid.forceActiveFocus(); pressY = mouse.y; pressX = mouse.x; moved = false; lasso = !!(mouse.modifiers & Qt.ShiftModifier) }
                            onPositionChanged: mouse => { follow(mouse); grid.watch(this, mouse) }
                            function follow(mouse) {
                                if (mouse.modifiers !== undefined) grid.fine = !!(mouse.modifiers & Qt.AltModifier)
                                if (!(pressedButtons & Qt.LeftButton))
                                    return
                                if (!grid.ghost && Math.abs(mouse.y - pressY) < 6 && Math.abs(mouse.x - pressX) < 6)
                                    return
                                moved = true
                                if (lasso) {
                                    const p = mapToItem(hours, mouse.x, mouse.y)
                                    grid.ghost = { kind: "lasso", col0: column.index, col: grid.colAt(p.x),
                                                   from: Math.max(0, Math.min(24 * 60, pressY / grid.hourH * 60)),
                                                   to: Math.max(0, Math.min(24 * 60, p.y / grid.hourH * 60)) }
                                    return
                                }
                                if (!grid.ghost && Math.abs(mouse.y - pressY) < 6)
                                    return
                                const a = Math.floor(pressY / grid.hourH * 60 / grid.snap) * grid.snap
                                grid.ghost = { kind: "create", col: column.index, from: a,
                                               to: Math.max(a + grid.snap, grid.minutesAt(mouse.y)) }
                                if (mouse.y < pressY)
                                    grid.ghost = { kind: "create", col: column.index, from: grid.minutesAt(mouse.y), to: a + grid.snap }
                            }
                            onReleased: grid.finish()
                            onCanceled: { grid.ghost = null; grid.dragging = null }
                            onClicked: mouse => {
                                if (moved) return
                                const when = grid.at(column.index, Math.floor(mouse.y / grid.hourH * 2) * 30)
                                if (grid.pick(when, false, mouse))
                                    grid.menuRequested(null, when, false, this, mouse.x, mouse.y)
                            }
                            onDoubleClicked: mouse => {
                                if (mouse.button === Qt.LeftButton)
                                    grid.activate(grid.at(column.index, Math.floor(mouse.y / grid.hourH * 2) * 30), false)
                            }
                        }
                        // the way there, hatched above its event
                        Repeater {
                            model: grid.timed(column.index).filter(t => t.occ.travel > 0 && !t.cutTop)
                            Hatch {
                                required property var modelData
                                readonly property color tone: Colors.display(modelData.occ.ownColor || modelData.occ.color, theme.dark)
                                x: 3 + modelData.col * (column.width - 6) / modelData.cols
                                width: (column.width - 6) / modelData.cols - 2
                                height: modelData.occ.travel * grid.hourH / 60 - 1
                                y: modelData.top - height
                                radius: 6
                                ink: Qt.alpha(tone, 0.55)
                                border.width: 1; border.color: Qt.alpha(tone, 0.45)
                                Text {
                                    textFormat: Text.PlainText
                                    anchors.centerIn: parent
                                    visible: parent.height >= 15 && parent.width > 60
                                    text: " " + W.t("tripN", { n: W.dur(parent.modelData.occ.travel) }) + " "
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                    color: grid.c.text
                                    Rectangle { z: -1; anchors.fill: parent; radius: 4; color: grid.c.card }
                                }
                            }
                        }
                        Repeater {
                            model: grid.timed(column.index)
                            EventBlock {
                                id: block
                                required property var modelData
                                occ: modelData.occ
                                cutTop: modelData.cutTop
                                cutBottom: modelData.cutBottom
                                selected: !!grid.selected[modelData.occ.key]
                                leaving: grid.moves.some(m => m.occ.key === modelData.occ.key)
                                past: agenda.web.prefs.dim !== false && modelData.occ.endTs * 1000 < grid.now.getTime()
                                x: 3 + modelData.col * (column.width - 6) / modelData.cols
                                y: modelData.top + 1
                                width: (column.width - 6) / modelData.cols - 2
                                height: modelData.height - 2
                                opacity: grid.ghost && grid.ghost.occ && grid.ghost.kind !== "copy" && !grid.ghost.copy && grid.ghost.occ.key === modelData.occ.key ? 0.35 : 1
                                onClicked: grid.eventClicked(modelData.occ, this)
                                ringLit: mover.containsMouse && onRing(mover.mouseX, mover.mouseY)
                                // drag to move, lower edge to lengthen (only mine, and not cut by the day)
                                MouseArea {
                                    id: mover
                                    anchors.fill: parent
                                    readonly property bool canMove: (block.occ.movable || !!block.occ.placeable) && !block.cutTop && !block.cutBottom
                                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                                    cursorShape: pressed && moved ? (copying ? Qt.DragCopyCursor : Qt.ClosedHandCursor)
                                                 : resizing || resizingTop ? Qt.SizeVerCursor : Qt.PointingHandCursor
                                    preventStealing: true
                                    property point origin
                                    property bool resizing: false
                                    property bool resizingTop: false
                                    property bool moved: false
                                    property bool copying: false
                                    hoverEnabled: true
                                    onPositionChanged: mouse => { follow(mouse); grid.watch(this, mouse) }
                                    function follow(mouse) {
                                        if (mouse.modifiers !== undefined) grid.fine = !!(mouse.modifiers & Qt.AltModifier)
                                        if (!pressed) {
                                            resizing = canMove && mouse.y > height - 7 && height > 30
                                            resizingTop = canMove && !resizing && mouse.y < 5 && height > 30
                                            return
                                        }
                                        if (!(pressedButtons & Qt.LeftButton) || (!canMove && !copying) || block.cutTop || block.cutBottom)
                                            return
                                        const p = mapToItem(hours, mouse.x, mouse.y)
                                        if (!grid.ghost && Math.abs(p.x - origin.x) < 6 && Math.abs(p.y - origin.y) < 6)
                                            return
                                        moved = true
                                        const s = new Date(block.occ.start), e = new Date(block.occ.end)
                                        const from = D.minutes(s), length = Math.max(15, D.onDay(e, s) - from)
                                        // up into the band: a whole day
                                        const pb = mapToItem(band, mouse.x, mouse.y)
                                        if (!resizing && !resizingTop && pb.y >= 0 && pb.y < band.height + 2) {
                                            grid.ghost = { kind: "band", occ: block.occ, col: grid.colAt(pb.x), span: 1,
                                                           startCol: -1, copy: copying }
                                            return
                                        }
                                        if (resizingTop && !copying) {
                                            grid.ghost = { kind: "resize", occ: block.occ, col: column.index,
                                                           from: Math.min(from + length - grid.snap, grid.minutesAt(p.y)), to: from + length,
                                                           startCol: column.index, startFrom: from, startTo: from + length }
                                        } else if (resizing && !copying) {
                                            grid.ghost = { kind: "resize", occ: block.occ, col: column.index, from: from,
                                                           to: Math.max(from + grid.snap, grid.minutesAt(p.y)),
                                                           startCol: column.index, startFrom: from, startTo: from + length }
                                        } else {
                                            const delta = Math.round((p.y - origin.y) / grid.hourH * 60 / grid.snap) * grid.snap
                                            const f = Math.max(0, Math.min(24 * 60 - length, from + delta))
                                            grid.ghost = { kind: copying ? "copy" : "move", occ: block.occ, col: grid.colAt(p.x), from: f, to: f + length,
                                                           startCol: column.index, startFrom: from, startTo: from + length }
                                        }
                                    }
                                    onPressed: mouse => {
                                        grid.forceActiveFocus()
                                        origin = mapToItem(hours, mouse.x, mouse.y)
                                        moved = false
                                        copying = !block.occ.task && !!(mouse.modifiers & Qt.ControlModifier)
                                    }
                                    onReleased: grid.finish()
                                    onCanceled: { grid.ghost = null; grid.dragging = null }
                                    onExited: if (!pressed) { resizing = false; resizingTop = false }
                                    onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton && !block.occ.task) grid.renameRequested(block.occ, block) }
                                    onClicked: mouse => {
                                        if (moved)
                                            return
                                        if (mouse.button === Qt.RightButton)
                                            grid.menuRequested(block.occ, new Date(block.occ.start), false, block, mouse.x, mouse.y)
                                        else if (mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.MetaModifier))
                                            grid.eventToggled(block.occ)
                                        else if (block.onRing(mouse.x, mouse.y))
                                            agenda.tickTask(block.occ.uid)
                                        else
                                            grid.eventClicked(block.occ, block)
                                    }
                                }
                            }
                        }
                        // where Ornis would put it: nothing has moved yet
                        Repeater {
                            model: grid.moves.filter(m => m.start.slice(0, 10) === D.iso(column.day))
                            Rectangle {
                                required property var modelData
                                readonly property var from: new Date(modelData.start)
                                readonly property color tone: Colors.display(modelData.occ.ownColor || modelData.occ.color, theme.dark)
                                x: 3; width: column.width - 6
                                y: D.minutes(from) * grid.hourH / 60 + 1
                                height: Math.max(20, (modelData.endTs - modelData.startTs) / 60 * grid.hourH / 60 - 2)
                                radius: 8
                                color: Colors.over(tone, 0.22, grid.c.card)
                                border.width: 2; border.color: grid.c.saffron
                                Text {
                                    textFormat: Text.PlainText
                                    x: 9; y: 5; width: parent.width - 16
                                    elide: Text.ElideRight
                                    text: (parent.modelData.occ.title || plume.t.untitled) + "\n" + D.hm(parent.from) + " – " + D.hm(new Date(parent.modelData.end))
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                                    color: grid.c.text
                                }
                            }
                        }
                        // the times proposed so far
                        Repeater {
                            model: (grid.picks || []).filter(s => D.iso(new Date(s * 1000)) === D.iso(column.day))
                            Rectangle {
                                id: pickMark
                                required property var modelData
                                readonly property date from: new Date(modelData * 1000)
                                x: 3; width: column.width - 6
                                y: D.minutes(from) * grid.hourH / 60 + 1
                                height: Math.max(20, grid.pickLength * grid.hourH / 60 - 2)
                                radius: 8
                                color: grid.c.ok
                                Text {
                                    textFormat: Text.PlainText
                                    x: 9; anchors.verticalCenter: parent.verticalCenter
                                    text: W.hm(D.minutes(pickMark.from))
                                    font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium
                                    color: theme.dark ? "#0A1424" : "white"
                                }
                                Icon { anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter } name: "close"; size: 12; color: theme.dark ? "#0A1424" : "white" }
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: grid.pickToggled(pickMark.modelData) }
                            }
                        }
                        Rectangle {
                            visible: D.iso(column.day) >= D.iso(grid.now) && grid.holdsNow
                            y: D.minutes(grid.now) * grid.hourH / 60 - 1
                            readonly property bool here: D.sameDay(column.day, grid.now)
                            width: parent.width; height: here ? 2 : 1
                            opacity: here ? 1 : 0.35
                            color: grid.c.saffron
                            Rectangle { visible: parent.here; x: -4; y: -3; width: 8; height: 8; radius: 4; color: grid.c.saffron }
                        }
                    }
                }

                // the selected empty slot: where Ctrl+V pastes, what a second click (or Entrée) creates
                Rectangle {
                    id: slotMark
                    readonly property int col: grid.slot && !grid.slot.allDay ? grid.dayIndex(grid.slot.from) : -1
                    readonly property real from: grid.slot ? D.onDay(grid.slot.from, grid.dayStart(Math.max(0, col))) : 0
                    readonly property real to: grid.slot ? D.onDay(grid.slot.to, grid.dayStart(Math.max(0, col))) : 0
                    visible: col >= 0 && col < grid.days && grid.ghost === null
                    x: grid.gutter + col * grid.colW + 3
                    y: from * grid.hourH / 60 + 1
                    width: grid.colW - 6
                    height: Math.max(20, (to - from) * grid.hourH / 60 - 2)
                    radius: 6
                    readonly property color tone: grid.slot && grid.slot.color ? Colors.display(grid.slot.color, theme.dark) : grid.c.action
                    readonly property string title: grid.slot && grid.slot.title ? grid.slot.title : ""
                    color: Qt.rgba(tone.r, tone.g, tone.b, title ? (theme.dark ? 0.30 : 0.16) : (theme.dark ? 0.18 : 0.09))
                    border.width: 1.5; border.color: tone
                    Column {
                        x: 8; y: slotMark.height >= 36 ? 4 : (slotMark.height - height) / 2
                        width: parent.width - 12
                        clip: true
                        Text {
                            textFormat: Text.PlainText
                            width: parent.width
                            elide: Text.ElideRight
                            text: slotMark.title ? slotMark.title : "+ " + plume.t.cal_new_here
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                            color: slotMark.title ? grid.c.text : slotMark.tone
                        }
                        Text {
                            textFormat: Text.PlainText
                            visible: slotMark.height >= 36
                            width: parent.width
                            elide: Text.ElideRight
                            text: grid.slot ? D.hm(grid.slot.from) + " – " + D.hm(grid.slot.to) : ""
                            font.family: "JetBrains Mono"; font.pixelSize: 11
                            color: grid.c.muted
                        }
                    }
                }

                // the time it is, beside the line of now
                Rectangle {
                    visible: grid.holdsNow
                    x: grid.gutter - width - 6; y: D.minutes(grid.now) * grid.hourH / 60 - 9
                    width: nowText.implicitWidth + 10; height: 18; radius: 5
                    color: grid.c.saffron
                    Text { id: nowText; textFormat: Text.PlainText; anchors.centerIn: parent; text: W.hm(D.minutes(grid.now)); font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium; color: grid.c.saffronText }
                }

                // the lasso (Maj + drag): the events it touches are selected
                Rectangle {
                    visible: !!grid.ghost && grid.ghost.kind === "lasso"
                    readonly property var g: grid.ghost && grid.ghost.kind === "lasso" ? grid.ghost : { col0: 0, col: 0, from: 0, to: 0 }
                    x: grid.gutter + Math.min(g.col0, g.col) * grid.colW + 1
                    y: Math.min(g.from, g.to) * grid.hourH / 60
                    width: (Math.abs(g.col - g.col0) + 1) * grid.colW - 2
                    height: Math.abs(g.to - g.from) * grid.hourH / 60
                    z: 3
                    radius: 4
                    color: Qt.rgba(grid.c.action.r, grid.c.action.g, grid.c.action.b, 0.08)
                    border.width: 1; border.color: grid.c.action
                }
                // the ghost of what the drag will make: where, and the hours
                Rectangle {
                    visible: grid.ghost !== null && grid.ghost.kind !== "band" && grid.ghost.kind !== "lasso"
                    readonly property var g: grid.ghost && grid.ghost.kind !== "band" && grid.ghost.kind !== "lasso" ? grid.ghost : { col: 0, from: 0, to: 0 }
                    readonly property color tone: g.occ ? Colors.display(g.occ.color, theme.dark) : grid.c.action
                    x: grid.gutter + g.col * grid.colW + 3
                    y: Math.min(g.from, g.to) * grid.hourH / 60 + 1
                    width: grid.colW - 6
                    height: Math.max(20, Math.abs(g.to - g.from) * grid.hourH / 60 - 2)
                    radius: 6
                    color: Qt.rgba(tone.r, tone.g, tone.b, theme.dark ? 0.38 : 0.22)
                    border.width: 1.5; border.color: tone
                    Text {
                        textFormat: Text.PlainText
                        x: 8; y: 4
                        width: parent.width - 12
                        elide: Text.ElideRight
                        text: (parent.g.kind === "copy" ? "+ " : "") + ((parent.g.occ ? parent.g.occ.title : parent.g.title) || (parent.g.occ || parent.g.title ? plume.t.untitled : ""))
                              + ((parent.g.occ || parent.g.title) ? "\n" : "")
                              + D.clock(Math.min(parent.g.from, parent.g.to)) + " – " + D.clock(Math.max(parent.g.from, parent.g.to))
                        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                        color: grid.c.text
                    }
                }

                // External drag-and-drop (tasks, mails, notes) for instant Time-Blocking
                DropArea {
                    anchors.fill: parent
                    anchors.leftMargin: grid.gutter
                    keys: ["application/x-orneos-link", "text/plain"]
                    function parseDrop(drop) {
                        if (drop.formats.indexOf("application/x-orneos-link") >= 0) {
                            try {
                                const arr = JSON.parse(drop.getDataAsString("application/x-orneos-link"))
                                if (Array.isArray(arr) && arr.length) return arr
                            } catch (e) {}
                        }
                        if (drop.hasText) {
                            const items = plume.parseLinks(drop.text)
                            if (items && items.length) return items
                        }
                        return []
                    }
                    onPositionChanged: drag => { follow(drag); grid.watch(this, drag) }
                    function follow(drag) {
                        if (!drag.formats) {             // the hours scrolled under it
                            const g = grid.ghost
                            if (!g || g.kind !== "drop") return
                            const at = Math.max(0, Math.min(23 * 60, Math.floor(drag.y / grid.hourH * 60 / grid.snap) * grid.snap))
                            grid.ghost = Object.assign({}, g, { from: at, to: Math.min(24 * 60, at + 60) })
                            return
                        }
                        const items = parseDrop(drag)
                        if (!items.length) return
                        const col = grid.colAt(drag.x + grid.gutter)
                        const f = Math.max(0, Math.min(23 * 60, Math.floor(drag.y / grid.hourH * 60 / grid.snap) * grid.snap))
                        grid.ghost = { kind: "drop", col: col, from: f, to: Math.min(24 * 60, f + 60), title: items[0].title || "" }
                    }
                    onExited: { grid.dragging = null; if (grid.ghost && grid.ghost.kind === "drop") grid.ghost = null }
                    onDropped: drop => {
                        const items = parseDrop(drop)
                        grid.dragging = null
                        if (grid.ghost && grid.ghost.kind === "drop") grid.ghost = null
                        if (!items.length) return
                        const col = grid.colAt(drop.x + grid.gutter)
                        const f = Math.max(0, Math.min(23 * 60, Math.floor(drop.y / grid.hourH * 60 / grid.snap) * grid.snap))
                        drop.acceptProposedAction()
                        grid.externalDropped(items, grid.at(col, f), grid.at(col, Math.min(24 * 60, f + 60)))
                    }
                }
            }
        }
        FoldLine { above: false }
        // how to read the blocks
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            color: grid.c.card
            Rectangle { width: parent.width; height: 1; color: grid.c.hairline }
            Row {
                x: 14; anchors.verticalCenter: parent.verticalCenter
                spacing: 18
                component Key: Row {
                    property alias text: keyWord.text
                    property alias mark: slot.data
                    spacing: 7
                    Item { id: slot; width: 14; height: 14; anchors.verticalCenter: parent.verticalCenter }
                    Text { id: keyWord; textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: grid.c.muted }
                }
                Key { text: W.t("lgOthers"); mark: Rectangle { anchors.fill: parent; radius: 4; color: "#002FA7" } }
                Key { text: W.t("lgAlone"); mark: Rectangle { anchors.fill: parent; radius: 4; color: Colors.over(Qt.color(grid.c.action), theme.dark ? 0.3 : 0.15, grid.c.card); border.width: 1; border.color: Qt.alpha(grid.c.action, 0.35) } }
                Key { text: W.t("lgAsk"); mark: Hatch { anchors.fill: parent; radius: 4; step: 5; ink: Qt.alpha(grid.c.action, 0.35); border.width: 1.5; border.color: grid.c.action } }
                Key { visible: grid.width > 560; text: W.t("task"); mark: Rectangle { anchors.fill: parent; radius: 7; color: "transparent"; border.width: 1.4; border.color: grid.c.muted } }
                Key { visible: grid.width > 640; text: W.t("trip"); mark: Hatch { anchors.fill: parent; radius: 4; step: 4; ink: Qt.alpha(grid.c.ok, 0.7) } }
            }
        }
    }

    // the night, folded in one line: what stands there is still named; a click opens the 24 hours
    component FoldLine: AbstractButton {
        id: fold
        property bool above: true
        readonly property bool open_: grid.full && agenda.web.prefs.fold !== false
        visible: above ? open_ || (grid.folded && grid.first > 0) : grid.folded && grid.last < 1440
        Layout.fillWidth: true
        Layout.preferredHeight: 26
        hoverEnabled: true
        readonly property string label: open_ ? W.t("foldNight") : W.t(above ? "nightTop" : "nightEnd", { h: W.hm((above ? grid.first : grid.last) % 1440) })
        Accessible.name: open_ ? label : W.t("nightOpen", { n: label })
        onClicked: grid.full = !grid.full
        background: Rectangle {
            color: fold.hovered ? grid.c.hover : grid.c.bg
            Rectangle { width: parent.width; height: 1; y: fold.above ? parent.height - 1 : 0; color: grid.c.hairline }
        }
        contentItem: Item {
            Text {
                textFormat: Text.PlainText
                x: fold.open_ ? 12 : 4; anchors.verticalCenter: parent.verticalCenter
                width: fold.open_ ? parent.width - 20 : grid.gutter - 4
                elide: Text.ElideRight
                text: fold.open_ ? fold.label : (fold.above ? "↑ " : "↓ ") + W.hm((fold.above ? grid.first : grid.last) % 1440)
                font.family: "JetBrains Mono"; font.pixelSize: 11
                color: grid.c.muted
            }
            Repeater {
                model: fold.open_ ? 0 : grid.days
                Text {
                    required property int index
                    readonly property var out: grid.outside(index, fold.above)
                    textFormat: Text.PlainText
                    visible: out.length > 0
                    x: grid.gutter + index * grid.colW + 10; width: grid.colW - 14
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    text: out.join(", ")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                    color: grid.c.text
                }
            }
        }
    }
    function outside(col, top) {
        const ds = dayStart(col), out = []
        for (const t of timed(col)) {
            const a = D.onDay(new Date(t.occ.start), ds), z = D.onDay(new Date(t.occ.end), ds)
            if (top ? a < first : z > last)
                out.push(!top && a < last ? W.t("untilH", { h: W.hm(z % 1440) }) : W.hm(a) + " " + (t.occ.title || plume.t.untitled))
        }
        return out.slice(0, 3)
    }
}
