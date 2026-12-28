// What is to come, day after day, with the free time between two things (a click there writes something in it).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: plan
    readonly property var c: theme.c
    property bool shown: false
    property int count: 30                       // days read; more as one scrolls down
    property int before: 0                       // days already past, asked with « Plus tôt »
    property var selected: ({})
    property int tasksRevision: 0
    signal eventClicked(var occ, Item item)
    signal eventToggled(var occ)
    signal menuRequested(var occ, date when, Item item, real x, real y)
    signal freeClicked(date from, date to, Item item)
    signal dayWanted(string day)
    signal answered(var occ)
    signal ticked(var occ)
    readonly property string today: { clock.beat; return D.iso(new Date()) }
    readonly property var days: { agenda.web.rev; tasksRevision; clock.beat; return shown ? agenda.web.planning(W.plus(today, -before), count + before) : [] }
    readonly property bool empty: !days.some(d => d.rows.some(r => r.kind !== "now"))
    color: c.bg
    Timer { id: clock; property int beat: 0; interval: 60000; repeat: true; running: plan.shown; onTriggered: beat++ }

    function stateOf(o) { return o.look === "ask" ? W.t("noAnswerYet") : o.look === "maybe" ? W.t("maybe") : o.look === "cancelled" ? W.t("cancelled")
                               : o.look === "declined" ? W.t(o.myStatus === "DECLINED" ? "youDeclined" : "allDeclined") : "" }

    ListView {
        id: list
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        reuseItems: false
        cacheBuffer: 1200
        // the days, kept by their place: a change of one event draws its day again, not the whole list
        model: plan.days.length
        ScrollBar.vertical: ScrollBar {}
        onAtYEndChanged: if (atYEnd && contentHeight > height && plan.count < 730) plan.count += 45
        header: Item {
            width: list.width; height: 48
            OButton {
                x: page.margin; y: 12
                kind: "quiet"; height_: 28; iconName: "chevronUp"; iconSize: 14
                text: W.t("earlier")
                visible: plan.before < 365
                onClicked: plan.before += 14
            }
        }
        footer: Item {
            width: list.width; height: foot.implicitHeight + 40
            Column {
                id: foot
                x: page.margin; y: 16; width: page.room
                spacing: 10
                Text { visible: plan.empty; textFormat: Text.PlainText; text: W.t("nothingAhead"); font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.Bold; color: plan.c.text }
                Text { visible: plan.empty; textFormat: Text.PlainText; width: parent.width; wrapMode: Text.WordWrap; text: W.t("nothingAheadSub"); font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: plan.c.muted }
                OButton { visible: plan.count < 730; text: W.t("seeFurther"); onClicked: plan.count += 45 }
            }
        }
        QtObject {
            id: page
            readonly property real room: Math.min(860, list.width - 44)
            readonly property real margin: Math.max(22, (list.width - room) / 2)
            readonly property bool tight: room < 620
        }
        delegate: Item {
            id: section
            required property int index
            readonly property var entry: plan.days[index] || ({ day: plan.today, rows: [] })
            readonly property string prior: index > 0 && plan.days[index - 1] ? plan.days[index - 1].day.slice(0, 7) : plan.today.slice(0, 7)
            readonly property bool now: entry.day === plan.today
            width: list.width
            height: inside.height
            Column {
            id: inside
            x: page.margin
            width: page.room
            Text {
                visible: section.entry.day.slice(0, 7) !== section.prior
                textFormat: Text.PlainText
                topPadding: 26; bottomPadding: 8
                text: W.month(section.entry.day) + " " + section.entry.day.slice(0, 4)
                font.family: "Schibsted Grotesk"; font.pixelSize: 20; font.weight: Font.ExtraBold; font.letterSpacing: -0.4
                color: plan.c.text
                Accessible.role: Accessible.Heading
            }
            Rectangle { width: parent.width; height: 1; color: plan.c.line }
            Row {
                width: parent.width
                topPadding: 14; bottomPadding: 14
                AbstractButton {
                    id: dayButton
                    width: page.tight ? 72 : 116; height: 58
                    hoverEnabled: true
                    Accessible.name: W.dl(section.entry.day)
                    onClicked: plan.dayWanted(section.entry.day)
                    background: Rectangle { x: -8; width: parent.width - 8; radius: 8; color: dayButton.hovered ? plan.c.hover : "transparent"; border.width: dayButton.visualFocus ? 2 : 0; border.color: plan.c.saffron }
                    contentItem: Column {
                        Text { textFormat: Text.PlainText; text: +section.entry.day.slice(8); font.family: "Schibsted Grotesk"; font.pixelSize: 30; font.weight: Font.ExtraBold; font.letterSpacing: -1; color: section.now ? plan.c.saffronInk : plan.c.text; lineHeight: 0.95 }
                        Text { textFormat: Text.PlainText; text: W.fmt(section.entry.day, "ddd MMM"); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: section.now ? plan.c.saffronInk : plan.c.muted }
                    }
                }
                Column {
                    width: parent.width - dayButton.width
                    spacing: 2
                    Repeater {
                        model: section.entry.rows
                        Loader {
                            id: slot
                            required property var modelData
                            width: parent.width
                            sourceComponent: modelData.kind === "now" ? nowRow : modelData.kind === "gap" ? gapRow : eventRow
                        }
                    }
                    Text {
                        visible: section.entry.rows.every(r => r.kind === "now")
                        textFormat: Text.PlainText
                        topPadding: 6
                        text: W.t("nothingPlanned")
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: plan.c.muted
                    }
                }
                Component {
                    id: nowRow
                    Item {
                        height: 20
                        Text { id: nowWord; textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: { clock.beat; return W.hm(D.minutes(new Date())) } font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.Bold; color: plan.c.saffronInk }
                        Rectangle { anchors { left: nowWord.right; leftMargin: 8; right: parent.right; verticalCenter: parent.verticalCenter } height: 2; color: plan.c.saffron }
                    }
                }
                Component {
                    id: gapRow
                    AbstractButton {
                        id: free
                        readonly property var row: parent.modelData
                        height: 28
                        hoverEnabled: true
                        text: W.t("freeFor", { n: W.dur(row.len) })
                        Accessible.name: text
                        onClicked: plan.freeClicked(new Date(W.date(section.entry.day).getTime() + row.from * 60000), new Date(W.date(section.entry.day).getTime() + row.to * 60000), free)
                        background: Rectangle { x: 78; width: parent.width - 78; radius: 6; color: free.hovered ? plan.c.okTint : "transparent"; border.width: free.visualFocus ? 2 : 0; border.color: plan.c.saffron }
                        contentItem: Item {
                            Text { id: freeWord; x: 86; textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: (free.hovered ? "+  " : "") + free.text; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: plan.c.okInk }
                            Rectangle { visible: !free.hovered; anchors { left: freeWord.right; leftMargin: 10; right: parent.right; verticalCenter: parent.verticalCenter } height: 1; color: plan.c.line }
                        }
                    }
                }
                Component {
                    id: eventRow
                    AbstractButton {
                        id: line
                        readonly property var row: parent.modelData
                        readonly property var occ: row.item
                        readonly property color tone: Colors.display(occ.ownColor || occ.color, theme.dark)
                        readonly property bool gone: occ.look === "declined" || occ.look === "cancelled" || !!occ.done
                        height: noteText.visible ? 78 : 58
                        hoverEnabled: true
                        opacity: row.past && agenda.web.prefs.dim !== false ? 0.6 : 1
                        Accessible.name: (occ.title || plume.t.untitled) + (row.kind === "event" ? ", " + W.span(row.from, row.to) : "")
                        onClicked: plan.eventClicked(occ, line)
                        TapHandler { acceptedModifiers: Qt.ControlModifier; onTapped: plan.eventToggled(line.occ) }
                        TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => plan.menuRequested(line.occ, new Date(line.occ.start), line, point.position.x, point.position.y) }
                        background: Rectangle {
                            x: -8; width: parent.width + 16; radius: 8
                            color: plan.selected[line.occ.key] ? plan.c.tint : line.hovered ? plan.c.hover : "transparent"
                            border.width: line.visualFocus ? 2 : 0; border.color: plan.c.saffron
                        }
                        contentItem: RowLayout {
                            spacing: 14
                            Column {
                                Layout.preferredWidth: 72
                                spacing: 1
                                Text { textFormat: Text.PlainText; text: line.row.kind === "event" ? W.hm(line.row.from) : line.row.kind === "all" ? W.t("dayWord") : line.row.from >= 0 ? W.hm(line.row.from) : W.t("task"); font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium; color: plan.c.text }
                                Text { visible: line.row.kind === "event"; textFormat: Text.PlainText; text: visible ? W.dur(line.row.len) : ""; font.family: "JetBrains Mono"; font.pixelSize: 12; color: plan.c.muted }
                            }
                            // the bar of an event and the box of a task: one column, so that every title begins at the same place
                            Item {
                                Layout.preferredWidth: 24; Layout.fillHeight: true
                                Rectangle {
                                    visible: line.row.kind !== "task"
                                    anchors.centerIn: parent
                                    width: 5; height: parent.height - 16; radius: 2
                                    color: line.occ.look === "ask" ? "transparent" : line.tone
                                    border.width: line.occ.look === "ask" ? 1.5 : 0; border.color: line.tone
                                }
                                AbstractButton {
                                    id: box
                                    visible: line.row.kind === "task"
                                    anchors.centerIn: parent
                                    width: 30; height: 30
                                    hoverEnabled: true
                                    Accessible.role: Accessible.CheckBox; Accessible.checked: !!line.occ.done
                                    Accessible.name: line.occ.title || plume.t.untitled
                                    onClicked: plan.ticked(line.occ)
                                    background: Rectangle { radius: 8; color: box.hovered ? plan.c.hover : "transparent"; border.width: box.visualFocus ? 2 : 0; border.color: plan.c.saffron }
                                    contentItem: Item {
                                        Rectangle {
                                            anchors.centerIn: parent
                                            width: 18; height: 18; radius: 5
                                            color: line.occ.done ? line.tone : "transparent"
                                            border.width: 1.5; border.color: line.tone
                                            Icon { anchors.centerIn: parent; visible: !!line.occ.done || box.hovered; opacity: line.occ.done ? 1 : 0.5; name: "check"; size: 12; color: !line.occ.done ? line.tone : theme.dark ? "#0A1424" : "#FFFFFF" }
                                        }
                                    }
                                }
                            }
                            Column {
                                Layout.fillWidth: true
                                spacing: 1
                                Text {
                                    textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight
                                    text: line.occ.title || plume.t.untitled
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.DemiBold; font.strikeout: line.gone
                                    color: line.gone ? plan.c.muted : plan.c.text
                                }
                                Text {
                                    textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight
                                    text: {
                                        const o = line.occ, r = line.row
                                        const bits = [plan.stateOf(o), o.location || "", o.meet ? "Meet" : "", r.leave >= 0 ? W.t("leaveAt", { t: W.hm(r.leave) }) : "", r.of > 1 ? W.t("dayOf", { n: r.n, k: r.of }) : ""].filter(x => x)
                                        return bits.join(", ") || o.calendarName || o.listName || ""
                                    }
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    color: plan.c.muted
                                }
                                Text {
                                    id: noteText
                                    visible: line.row.kind === "event" && !!line.occ.note
                                    textFormat: Text.PlainText; width: parent.width; elide: Text.ElideRight
                                    text: line.occ.note || ""
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                    color: plan.c.faint
                                }
                            }
                            OButton {
                                visible: line.occ.look === "ask"
                                height_: 32; text: W.t("accept")
                                onClicked: plan.answered(line.occ)
                            }
                            Row {
                                visible: line.occ.look !== "ask" && !page.tight
                                spacing: -7
                                Repeater {
                                    model: (line.occ.people || []).filter(p => agenda.web.mine.indexOf(p.email) < 0).slice(0, 4)
                                    Face { required property var modelData; name: modelData.name; email: modelData.email; size: 28; border.width: 2; border.color: plan.c.bg }
                                }
                            }
                        }
                    }
                }
            }
            }
        }
    }
}
