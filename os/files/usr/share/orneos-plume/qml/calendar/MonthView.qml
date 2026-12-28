// Month view: four to six weeks. Each event is a line in its week, one bar across the days it covers, full colour with
// other people; what does not fit becomes "+N" on its day (a click shows them all), unless everything is to be shown
// (Réglages): the weeks then grow and the month scrolls. Its week numbers open the week. A click on an empty part of a day selects it (where
// Ctrl+V pastes), a second click or a double click creates an event there; an event of mine moves to another day
// by dragging it, Ctrl+drag (or Alt) copies it there; Ctrl+click selects; a right click opens the menu.
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../components"
import "../components/dates.js" as D
import "../components/colors.js" as Colors
import "words.js" as W

Rectangle {
    id: month
    property date shown: new Date()
    property var items: []
    signal eventClicked(var occ, Item anchorItem)
    signal dayClicked(date day)
    signal eventToggled(var occ)
    signal slotSelected(date from, date to, bool allDay)
    signal slotActivated(date from, date to, bool allDay, Item anchorItem)
    signal menuRequested(var occ, date when, bool allDay, Item item, real x, real y)
    signal moveRequested(var occ, int days)
    signal copyRequested(var occ, int days)
    signal renameRequested(var occ, Item item)
    property var selected: ({})
    property var slot: null
    property Item pickedCell: null          // the cell of the selected day: the quick creation opens beside it

    readonly property var c: theme.c
    readonly property var loc: Qt.locale(plume.locale)
    property date first: D.startOfWeek(D.startOfMonth(shown))      // the first day drawn
    property bool weekends: true
    property bool numbers: false                                    // the numbers of the weeks, on the left
    property bool everything: false                                 // no "+N": the weeks grow
    property bool dim: true                                         // what is over, paler
    signal weekWanted(date day)
    readonly property int cols: weekends ? 7 : 5
    readonly property int gutter: numbers ? 38 : 0
    readonly property int weeks: {
        const last = new Date(shown.getFullYear(), shown.getMonth() + 1, 0)
        return Math.ceil((dayIndex(last) + 1) / 7)
    }
    readonly property real cellW: (width - gutter) / cols
    readonly property real rowH: Math.max(everything ? 72 : 0, (height - 33) / weeks)
    readonly property int lineH: 22
    readonly property int fits: everything ? 99 : Math.max(0, Math.floor((rowH - 34) / lineH))
    // where each week begins, and where the last one ends
    readonly property var tops: {
        const out = [0]
        for (const w of layout)
            out.push(out[out.length - 1] + Math.max(rowH, everything ? 38 + w.lanes * lineH : 0))
        return out
    }
    function weekAt(y) { let w = 0; while (w < weeks - 1 && y >= tops[w + 1]) ++w; return w }
    function colAt(x) { return Math.max(0, Math.min(cols - 1, Math.floor((x - gutter) / cellW))) }
    function canMove(occ) { return !!occ.movable || !!occ.placeable }
    function openMore(day, item) { more.day = day; more.over = item; more.open() }
    property date now: new Date()
    Timer { interval: 60000; running: true; repeat: true; onTriggered: month.now = new Date() }
    color: c.card

    function dayIndex(d) { return Math.round((D.startOfDay(d) - D.startOfDay(first)) / 86400000) }

    // per week: the bars [{occ, from, to (0-6), lane}] and, per day, how many could not be shown
    readonly property var layout: {
        const out = []
        for (let w = 0; w < weeks; ++w) out.push({ bars: [], hidden: [0, 0, 0, 0, 0, 0, 0], lanes: 0 })
        const spans = items.map(o => {
            const s = new Date(o.start), e = new Date(o.end)
            const last = +e === +s ? s : new Date(e - 1)
            return { occ: o, a: dayIndex(s), b: dayIndex(last), long: (dayIndex(last) > dayIndex(s) || o.allDay) && !o.task }
        })
        for (let w = 0; w < weeks; ++w) {
            const lo = w * 7, hi = lo + cols - 1
            const here = spans.filter(x => x.a <= hi && x.b >= lo)
                              .map(x => ({ occ: x.occ, from: Math.max(0, x.a - lo), to: Math.min(cols - 1, x.b - lo), long: x.long,
                                           cutLeft: x.a < lo, cutRight: x.b > hi }))
            here.sort((p, q) => p.from - q.from || (q.long - p.long) || (q.to - q.from) - (p.to - p.from)
                                || p.occ.startTs - q.occ.startTs)
            const lanes = []           // per lane: the days taken
            for (const bar of here) {
                let lane = 0
                while (lanes[lane] && lanes[lane].some((taken, d) => taken && d >= bar.from && d <= bar.to)) ++lane
                if (!lanes[lane]) lanes[lane] = [false, false, false, false, false, false, false]
                for (let d = bar.from; d <= bar.to; ++d) lanes[lane][d] = true
                bar.lane = lane
            }
            out[w].lanes = lanes.length
            // a day with more than fits keeps its last line for "+N"; a bar that does not fit is counted on each of its days
            const counts = [0, 1, 2, 3, 4, 5, 6].map(d => lanes.filter(l => l[d]).length)
            const shown = bar => {
                for (let d = bar.from; d <= bar.to; ++d)
                    if (counts[d] > fits ? bar.lane >= fits - 1 : bar.lane >= fits) return false
                return true
            }
            for (const bar of here) {
                if (shown(bar)) out[w].bars.push(bar)
                else for (let d = bar.from; d <= bar.to; ++d) out[w].hidden[d] += 1
            }
        }
        return out
    }

    // dragging an event: which day it would land on
    property var drag: null              // {occ, days, week, col}

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Row {
            Layout.fillWidth: true
            Layout.preferredHeight: 32
            leftPadding: month.gutter
            Repeater {
                model: month.cols
                Text {
                    textFormat: Text.PlainText
                    required property int index
                    width: month.cellW; height: 32
                    leftPadding: 10; verticalAlignment: Text.AlignVCenter
                    text: D.capitalize(month.loc.dayName((month.first.getDay() + index) % 7, month.cellW < 104 ? Locale.ShortFormat : Locale.LongFormat))
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: month.c.muted
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: month.c.cellLine }
        Flickable {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: body.height
            clip: true
            interactive: contentHeight > height + 1
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: scroll.interactive ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        Item {
            id: body
            width: scroll.width
            height: month.tops[month.weeks] || scroll.height

            Repeater {
                model: month.weeks
                Item {
                    id: week
                    required property int index
                    readonly property var info: month.layout[index] || { bars: [], hidden: [] }
                    readonly property date monday: D.addDays(month.first, index * 7)
                    y: month.tops[index] || 0
                    width: body.width; height: (month.tops[index + 1] || 0) - y
                    AbstractButton {
                        id: wn
                        visible: month.numbers
                        width: month.gutter; height: parent.height
                        hoverEnabled: true
                        ToolTip.visible: hovered; ToolTip.delay: 600; ToolTip.text: W.t("openWeek")
                        Accessible.name: W.t("openWeek") + ", " + number_.text
                        onClicked: month.weekWanted(week.monday)
                        background: Rectangle {
                            color: wn.hovered ? month.c.hover : "transparent"
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: month.c.cellLine }
                            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: month.c.cellLine }
                        }
                        contentItem: Text {
                            id: number_
                            textFormat: Text.PlainText
                            text: D.weekNumber(D.addDays(week.monday, 3))
                            horizontalAlignment: Text.AlignHCenter; topPadding: 9
                            font.family: "JetBrains Mono"; font.pixelSize: 12
                            color: wn.hovered ? month.c.accent : month.c.muted
                        }
                    }

                    // the days: background, number, empty part to create
                    Repeater {
                        model: month.cols
                        Rectangle {
                            id: cell
                            required property int index
                            readonly property date day: D.addDays(month.first, week.index * 7 + index)
                            readonly property bool inMonth: day.getMonth() === month.shown.getMonth()
                            readonly property bool today: D.sameDay(day, month.now)
                            readonly property bool target: month.drag !== null && month.drag.week === week.index && month.drag.col === index
                            readonly property bool picked: month.slot !== null && D.sameDay(month.slot.from, day)
                            x: month.gutter + index * month.cellW
                            width: month.cellW; height: week.height
                            color: target || picked ? Colors.tint(month.c.action, picked && !target ? (theme.dark ? 0.14 : 0.07) : 0.10)
                                   : inMonth ? "transparent" : month.c.bg
                            Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: month.c.cellLine }
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: month.c.cellLine }
                            Rectangle {
                                visible: cell.picked
                                anchors.fill: parent; anchors.margins: 1
                                color: "transparent"; border.width: 1.5; border.color: month.c.action
                            }
                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                cursorShape: Qt.PointingHandCursor
                                Accessible.role: Accessible.Button
                                Accessible.name: plume.t.new_all_day + ", " + month.loc.toString(cell.day, Locale.LongFormat)
                                onPressed: month.forceActiveFocus()
                                onClicked: mouse => {
                                    month.pickedCell = cell
                                    const to = D.addDays(cell.day, 1)
                                    if (mouse.button === Qt.RightButton) {
                                        month.slotSelected(cell.day, to, true)
                                        month.menuRequested(null, cell.day, true, this, mouse.x, mouse.y)
                                    } else if (cell.picked)
                                        month.slotActivated(cell.day, to, true, cell)
                                    else
                                        month.slotSelected(cell.day, to, true)
                                }
                                onDoubleClicked: mouse => {
                                    if (mouse.button !== Qt.LeftButton)
                                        return
                                    month.pickedCell = cell
                                    const to = D.addDays(cell.day, 1)
                                    month.slotSelected(cell.day, to, true)
                                    month.slotActivated(cell.day, to, true, cell)
                                }
                            }
                            AbstractButton {
                                id: number
                                x: 6; y: 5
                                implicitWidth: Math.max(26, label.implicitWidth + 10); implicitHeight: 24
                                hoverEnabled: true
                                Accessible.name: month.loc.toString(cell.day, Locale.LongFormat)
                                onClicked: month.dayClicked(cell.day)
                                background: Rectangle {
                                    radius: 6
                                    color: cell.today ? month.c.saffron : number.hovered ? month.c.hover : "transparent"
                                }
                                contentItem: Text {
                                    id: label
                                    textFormat: Text.PlainText
                                    text: cell.day.getDate() === 1 ? cell.day.getDate() + " " + month.loc.monthName(cell.day.getMonth(), Locale.ShortFormat) : cell.day.getDate()
                                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                    font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.DemiBold
                                    color: cell.today ? "#1C1400" : cell.inMonth ? month.c.text : month.c.faint
                                }
                            }
                            Text {
                                textFormat: Text.PlainText
                                visible: (week.info.hidden[cell.index] || 0) > 0 && month.fits > 0
                                x: 10
                                y: 32 + (month.fits - 1) * month.lineH
                                height: month.lineH - 2
                                verticalAlignment: Text.AlignVCenter
                                text: plume.t.more_events.replace("%1", week.info.hidden[cell.index] || 0)
                                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                                color: month.c.accent
                                MouseArea { anchors.fill: parent; anchors.margins: -3; cursorShape: Qt.PointingHandCursor; onClicked: month.openMore(cell.day, cell) }
                            }
                        }
                    }

                    // the events
                    Repeater {
                        model: week.info.bars
                        AbstractButton {
                            id: chip
                            required property var modelData
                            readonly property var occ: modelData.occ
                            x: month.gutter + modelData.from * month.cellW + (modelData.cutLeft ? 0 : 4)
                            y: 32 + modelData.lane * month.lineH
                            width: (modelData.to - modelData.from + 1) * month.cellW - (modelData.cutLeft ? 0 : 4) - (modelData.cutRight ? 0 : 5)
                            height: month.lineH - 2
                            hoverEnabled: true
                            opacity: month.drag && !month.drag.copy && month.drag.occ.key === occ.key ? 0.4 : line.pale
                            Accessible.name: line.name + (line.time ? ", " + line.time : "")
                            onClicked: month.eventClicked(occ, chip)
                            Rectangle {
                                visible: !!month.selected[chip.occ.key]
                                anchors.fill: parent; anchors.margins: -1; radius: 5
                                color: "transparent"; border.width: 2; border.color: month.c.action
                            }
                            contentItem: DayLine {
                                id: line
                                occ: chip.occ; lit: chip.hovered; bar: chip.modelData.long
                                cutLeft: chip.modelData.cutLeft; cutRight: chip.modelData.cutRight
                                dim: month.dim; now: month.now
                            }
                            // drag to another day (mine only), Ctrl+drag copies (anyone's: the copy is mine)
                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.LeftButton | Qt.RightButton
                                cursorShape: moved ? (copying ? Qt.DragCopyCursor : Qt.ClosedHandCursor) : Qt.PointingHandCursor
                                preventStealing: true
                                property point origin
                                property bool moved: false
                                property bool copying: false
                                property int grab: 0            // the day of the bar under the mouse when it was taken
                                onPressed: mouse => {
                                    month.forceActiveFocus()
                                    origin = mapToItem(body, mouse.x, mouse.y)
                                    grab = month.colAt(origin.x) - chip.modelData.from
                                    moved = false
                                    copying = !!(mouse.modifiers & (Qt.ControlModifier | Qt.AltModifier))
                                }
                                onPositionChanged: mouse => {
                                    if (!(pressedButtons & Qt.LeftButton) || (!month.canMove(chip.occ) && !copying) || (copying && chip.occ.task))
                                        return
                                    const p = mapToItem(body, mouse.x, mouse.y)
                                    if (!moved && Math.abs(p.x - origin.x) < 6 && Math.abs(p.y - origin.y) < 6)
                                        return
                                    moved = true
                                    const w = month.weekAt(p.y)
                                    const col = month.colAt(p.x)
                                    const from0 = week.index * 7 + month.colAt(origin.x)
                                    month.drag = { occ: chip.occ, week: w, col: col, days: w * 7 + col - from0, copy: copying }
                                }
                                onReleased: {
                                    const d = month.drag
                                    month.drag = null
                                    if (moved && d && d.days !== 0)
                                        (d.copy ? month.copyRequested : month.moveRequested)(d.occ, d.days)
                                }
                                onCanceled: month.drag = null
                                onDoubleClicked: mouse => { if (mouse.button === Qt.LeftButton && !chip.occ.task) month.renameRequested(chip.occ, chip) }
                                onClicked: mouse => {
                                    if (moved)
                                        return
                                    if (mouse.button === Qt.RightButton)
                                        month.menuRequested(chip.occ, new Date(chip.occ.start), !!chip.occ.allDay, chip, mouse.x, mouse.y)
                                    else if (mouse.modifiers & (Qt.ControlModifier | Qt.ShiftModifier | Qt.MetaModifier))
                                        month.eventToggled(chip.occ)
                                    else
                                        month.eventClicked(chip.occ, chip)
                                }
                            }
                        }
                    }
                }
            }
        }
        }
    }

    // everything of a day, from its "+N"
    Popup {
        id: more
        property date day: new Date()
        property Item over: null
        readonly property var list: month.items.filter(o => {
            const s = month.dayIndex(new Date(o.start)), e = new Date(o.end), i = month.dayIndex(day)
            return s <= i && month.dayIndex(+e === +new Date(o.start) ? e : new Date(e - 1)) >= i
        }).sort((a, b) => (b.allDay - a.allDay) || a.startTs - b.startTs)
        parent: Overlay.overlay
        width: 290; padding: 12
        focus: true
        onAboutToShow: {
            const p = over.mapToItem(parent, 0, 0)
            x = Math.max(8, Math.min(parent.width - width - 8, p.x - 10))
            y = Math.max(8, Math.min(parent.height - implicitHeight - 8, p.y - 10))
        }
        background: Surface { radius: 12 }
        contentItem: Column {
            spacing: 4
            Txt { width: parent.width; bottomPadding: 4; text: D.capitalize(W.dl(D.iso(more.day))); font.weight: Font.Bold }
            Repeater {
                model: more.visible ? more.list.slice(0, 24) : []
                AbstractButton {
                    id: row
                    required property var modelData
                    width: 266; height: 24
                    hoverEnabled: true
                    Accessible.name: one.name + (one.time ? ", " + one.time : "")
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: { const o = modelData, at = more.over; more.close(); month.eventClicked(o, at) }
                    contentItem: DayLine { id: one; occ: row.modelData; lit: row.hovered || row.visualFocus; bar: !!row.modelData.allDay && !row.modelData.task; dim: month.dim; now: month.now }
                }
            }
            OButton { kind: "quiet"; iconName: "calendar"; height_: 32; text: W.t("openThisDay"); onClicked: { more.close(); month.dayClicked(more.day) } }
        }
    }
}
