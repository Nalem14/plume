// Beside a day: its clock with what is taken, what is left to do, when to leave, the tasks due, the free moments to fill,
// and the day in a few sentences by Ornis when it is asked.
import QtQuick
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: root
    property string day
    property var tasks: []              // of that day
    property date now: new Date()
    signal opened(var occ, Item item)
    signal ticked(string uid)
    signal freeClicked(date from, date to, Item item)
    signal said(string text)
    readonly property var c: theme.c
    readonly property string today: D.iso(now)
    readonly property bool isToday: day === today
    readonly property var got: { agenda.web.rev; now; return visible && day ? agenda.web.side(day) : { count: 0, left: 0, load: 0, free: [], sum: 0, best: [], trips: [] } }
    readonly property var dues: tasks.filter(x => !x.done)
    property var brief: null            // {day, say}
    property int job: -1
    onDayChanged: if (job >= 0) { agenda.web.stop(job); job = -1 }
    Connections {
        target: agenda.web
        function onOrnisSaid(number, answer) { if (number === root.job) { root.job = -1; root.brief = { day: root.day, say: answer.say } } }
        function onOrnisFailed(number, phrase) { if (number === root.job) { root.job = -1; root.said(phrase) } }
    }
    color: c.bg
    Rectangle { width: 1; height: parent.height; color: root.c.line }
    component Title: Txt { width: parent ? parent.width : 0; topPadding: 16; bottomPadding: 6; font.pixelSize: 13; font.weight: Font.Bold; color: root.c.muted }
    component Line: Rectangle {
        id: line
        property color tone: root.c.action
        property string hour
        property string label
        property string sub
        property string sign
        property bool ring: false
        signal clicked()
        signal ringed()
        width: parent ? parent.width : 0
        height: Math.max(46, texts.implicitHeight + 16)
        radius: 8
        color: area.containsMouse ? root.c.hover : root.c.card
        border.width: 1; border.color: activeFocus ? root.c.saffron : root.c.line
        activeFocusOnTab: true
        Accessible.role: Accessible.Button; Accessible.name: [label, hour, sub].filter(x => x).join(", ")
        Keys.onReturnPressed: clicked()
        Keys.onSpacePressed: ring ? ringed() : clicked()
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: line.clicked() }
        Txt { id: hourText; visible: line.hour !== ""; x: 12; anchors.verticalCenter: parent.verticalCenter; text: line.hour; font.family: "JetBrains Mono"; font.pixelSize: 14; font.weight: Font.DemiBold
              color: Colors.over(line.tone, 0.6, root.c.text) }
        Rectangle {
            id: circle
            visible: line.ring
            x: 12; anchors.verticalCenter: parent.verticalCenter
            width: 18; height: 18; radius: 9
            color: over.containsMouse ? Qt.alpha(line.tone, 0.25) : "transparent"
            border.width: 2; border.color: line.tone
            Icon { visible: over.containsMouse; anchors.centerIn: parent; name: "check"; size: 11; color: line.tone }
            MouseArea { id: over; anchors.fill: parent; anchors.margins: -8; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: line.ringed() }
        }
        Column {
            id: texts
            anchors.verticalCenter: parent.verticalCenter
            x: line.ring ? 40 : line.hour ? hourText.width + 24 : 12
            width: parent.width - x - 12
            spacing: 1
            Txt { width: parent.width; text: line.label; font.weight: Font.DemiBold; maximumLineCount: 2; elide: Text.ElideRight }
            Txt { width: parent.width; visible: text !== ""; text: line.sub; font.pixelSize: 12; color: root.c.muted; wrapMode: Text.NoWrap; elide: Text.ElideRight }
        }
    }
    Flickable {
        id: scroll
        anchors.fill: parent
        contentHeight: col.implicitHeight + 36
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        Column {
            id: col
            x: 18; y: 18; width: scroll.width - 36
            spacing: 6
            Item {
                width: parent.width; height: 112
                Canvas {
                    id: clock
                    width: 112; height: 112
                    readonly property var key: [root.got, root.day, root.now, theme.dark, root.visible, items]
                    readonly property var items: { agenda.web.rev; return root.visible && root.day ? agenda.occurrences(root.day, 1).filter(o => !o.allDay && !o.free && o.look !== "declined" && o.look !== "cancelled") : [] }
                    onKeyChanged: requestPaint()
                    onPaint: {
                        const g = getContext("2d"), r = 46, a0 = agenda.web.prefs.from * 60, z0 = agenda.web.prefs.to * 60, full = 1.56 * Math.PI, from = 0.72 * Math.PI
                        const at = m => Math.max(0, Math.min(1, (m - a0) / Math.max(1, z0 - a0)))
                        const arc = (a, b, ink) => { if (b <= a) return; g.beginPath(); g.strokeStyle = ink; g.arc(56, 56, r, from + a * full, from + b * full); g.stroke() }
                        g.reset(); g.lineWidth = 10
                        arc(0, 1, root.c.line)
                        const start = W.date(root.day)
                        for (const o of items)
                            arc(at((new Date(o.start) - start) / 60000) + 0.004, at((new Date(o.end) - start) / 60000) - 0.004, String(theme.dark ? Colors.display(o.ownColor || o.color, true) : Colors.deep(o.ownColor || o.color)))
                        const m = D.minutes(root.now)
                        if (root.isToday && m >= a0 && m <= z0) {
                            const w = from + at(m) * full
                            g.beginPath(); g.fillStyle = root.c.saffron; g.strokeStyle = root.c.bg; g.lineWidth = 3
                            g.arc(56 + r * Math.cos(w), 56 + r * Math.sin(w), 7, 0, 2 * Math.PI); g.fill(); g.stroke()
                        }
                    }
                    Txt { anchors.centerIn: parent; text: root.isToday ? W.hm(D.minutes(root.now)) : root.day ? +root.day.slice(8) : ""; font.family: "JetBrains Mono"; font.pixelSize: 20; font.weight: Font.Bold }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 128; width: parent.width - x
                    spacing: 4
                    Txt { width: parent.width; font.pixelSize: 17; font.weight: Font.Black
                          text: root.isToday ? (root.got.left ? W.n("stillN", root.got.left) : W.t("dayOver")) : W.n("apptsN", root.got.count) }
                    Txt { width: parent.width; font.pixelSize: 13; color: root.c.muted
                          text: root.day < root.today ? W.dur(root.got.load) + " " + W.t("taken")
                              : root.got.sum ? W.t("freeSum", { n: W.dur(root.got.sum) }) + (root.got.best.length ? ", " + W.t("bestAt", { t: W.hm(root.got.best[0]), n: W.dur(root.got.best[1] - root.got.best[0]) }) : "") : W.t("noFree") }
                }
            }
            Rectangle {
                visible: mailornis.ready && root.day >= root.today && (root.job >= 0 || (root.brief !== null && root.brief.day === root.day))
                width: parent.width; height: words.implicitHeight + 24
                radius: 10; color: Colors.over(root.c.action, theme.dark ? 0.26 : 0.10, root.c.card)
                Column {
                    id: words
                    x: 14; y: 12; width: parent.width - 28
                    spacing: 6
                    Row { spacing: 8; Icon { name: "ornis"; size: 18 } Txt { text: W.t("yourDay"); font.weight: Font.Bold } }
                    OrnisThinking { visible: root.job >= 0; text: W.t("reading") }
                    Txt { visible: root.job < 0; width: parent.width; text: root.brief ? root.brief.say : ""; lineHeight: 1.2 }
                }
            }
            OButton {
                visible: mailornis.ready && root.day >= root.today && root.job < 0 && !(root.brief !== null && root.brief.day === root.day)
                width: parent.width; iconName: "ornis"; text: W.t("dayBrief")
                onClicked: root.job = agenda.web.dayBrief(root.day)
            }
            Title { visible: root.got.trips.length > 0; text: W.t("leaveOnTime") }
            Repeater {
                model: root.got.trips
                Line {
                    required property var modelData
                    tone: Colors.display(modelData.ownColor || modelData.color, theme.dark)
                    hour: W.hm(W.at(modelData.leaveTs).min)
                    label: W.t("leaveFor", { t: modelData.title || plume.t.untitled })
                    sub: [W.dur(modelData.travel), modelData.location].filter(x => x).join(", ")
                    onClicked: root.opened(modelData, this)
                }
            }
            Title { visible: root.dues.length > 0; text: W.t("dueDay") }
            Repeater {
                model: root.dues.slice(0, 14)
                Line {
                    required property var modelData
                    tone: Colors.display(modelData.color, theme.dark)
                    ring: !!modelData.placeable
                    label: modelData.title
                    sub: [modelData.time, modelData.listName].filter(x => x).join(", ")
                    onClicked: root.opened(modelData, this)
                    onRinged: root.ticked(modelData.uid)
                }
            }
            Title { visible: frees.count > 0; text: W.t("freeThen") }
            Flow {
                width: parent.width
                spacing: 6
                Repeater {
                    id: frees
                    model: root.day >= root.today ? root.got.free.filter(f => f[1] - f[0] >= 30).slice(0, 8) : []
                    Chip {
                        required property var modelData
                        iconName: "plus"; text: W.span(modelData[0], modelData[1])
                        ink: root.c.okInk; ground: root.c.okTint
                        onClicked: {
                            const d = W.date(root.day).getTime()
                            root.freeClicked(new Date(d + modelData[0] * 60000), new Date(d + Math.min(modelData[1], modelData[0] + agenda.web.prefs.minutes) * 60000), this)
                        }
                    }
                }
            }
        }
    }
}
