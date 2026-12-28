// « Trouver un moment »: the working week of several people side by side, the times when everyone is free, and the best
// one of each day. Of the others, only when they are busy is known, never why.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: team
    readonly property var c: theme.c
    property bool shown: false
    property string day: D.iso(new Date())
    property int minutes: 60
    property var moving: null                    // an event to put elsewhere: {eventId, rid, key, title, occ}
    property var names: ({})                     // address → name, as said by who added them
    property var pick: null                      // {day, min}
    readonly property var emails: agenda.web.prefs.team || []
    readonly property var board: { agenda.web.rev; return shown ? agenda.web.team(day, emails, minutes, moving ? moving.key : "") : ({ from: 540, to: 1080, days: [], rows: [], common: [], best: [], starts: ({}), unknown: 0, now: 0, today: "", waiting: false }) }
    // any time still to come: who is not free then is said, the choice is the person's
    readonly property var chosen: pick && board.days.indexOf(pick.day) >= 0 && ahead(pick.day, pick.min) ? pick : null
    readonly property var notFree: chosen ? board.rows.filter(r => r.days[board.days.indexOf(chosen.day)].busy.some(b => b.a < chosen.min + minutes && b.z > chosen.min))
                                                      .map(r => r.email === "" ? W.t("you") : nameOf(r.email)) : []
    property string wantedDay: ""                // the day whose hours are listed
    readonly property string hoursDay: chosen ? chosen.day : board.days.indexOf(wantedDay) >= 0 && wantedDay >= board.today ? wantedDay
                                     : board.best.length ? board.best[0].day : board.days.find(d => d >= board.today) || ""
    readonly property string allFree: board.unknown ? W.n("freeButN", board.unknown) : W.t("allFree1")
    readonly property var often: { agenda.web.rev; return shown ? agenda.web.often().filter(p => emails.indexOf(p.email) < 0).slice(0, 5) : [] }
    signal stepped(int n)
    signal stopped()
    signal createWanted(string day, int min, int length, var guests)
    signal moveWanted(var moving, string day, int min, int length)
    signal proposeWanted(var people)
    color: c.bg
    function nameOf(email) {
        if (names[email]) return names[email]
        const p = agenda.web.often().find(x => x.email === email)
        if (p && p.name) return p.name
        const hit = people.suggest(email).find(h => h.email.toLowerCase() === email)
        return hit && hit.name ? hit.name : email
    }
    function add(email, name) {
        if (name) names = Object.assign({}, names, { [email]: name })
        if (emails.indexOf(email) < 0) agenda.web.setPref("team", emails.concat([email]).slice(0, 20))
    }
    function ahead(d, m) { return d > board.today || (d === board.today && m >= board.now - 15) }
    /** The moment under the pointer, by quarters of an hour, the length centred on it (kept inside what is free when it is over it) */
    function under(x, cell, span) {
        const col = Math.floor(x / cell), d = board.days[col]
        if (d === undefined) return null
        const free = span ? board.common.find(s => s.day === d && x - col * cell >= 4 + (cell - 8) * share(s.a) && x - col * cell <= 4 + (cell - 8) * share(s.z)) : undefined
        const at = board.from + (x - col * cell - 4) / (cell - 8) * (board.to - board.from) - minutes / 2
        const m = Math.max(free ? free.a : board.from, Math.min((free ? free.z : board.to) - minutes, Math.round(at / 15) * 15))
        return ahead(d, m) ? { day: d, min: m, col: col, free: !!free } : null
    }
    function share(m) { return (Math.max(board.from, Math.min(board.to, m)) - board.from) / (board.to - board.from) }

    // a time above the column it speaks of, kept inside the table
    component HourTag: Rectangle {
        property alias text: tagText.text
        property color tone
        property color ink
        readonly property real wish: (parent.width - width) / 2
        x: Math.max(4 - parent.x, Math.min(table.width - width - 4 - parent.x, wish)); y: -height - 1
        width: tagText.implicitWidth + 14; height: 21; radius: 5
        color: tone
        Text { id: tagText; textFormat: Text.PlainText; anchors.centerIn: parent; font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold; color: parent.ink }
    }
    component Label: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: team.c.text; elide: Text.ElideRight }

    Flickable {
        anchors.fill: parent
        contentHeight: body.implicitHeight + 44
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: body
            x: 22; y: 18
            width: parent.width - 44
            spacing: 14
            Rectangle {
                visible: team.moving !== null
                Layout.fillWidth: true
                implicitHeight: 46; radius: 10
                color: team.c.saffronTint
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 8
                    Label { textFormat: Text.PlainText; Layout.fillWidth: true; font.weight: Font.DemiBold; text: team.moving ? W.t("teamMoving", { t: team.moving.title || plume.t.untitled }) : "" }
                    OButton { height_: 32; text: W.t("leaveIt"); onClicked: team.stopped() }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 8
                OButton {
                    id: addButton
                    kind: "accent"; iconName: "people"; text: W.t("addPeople")
                    onClicked: picker.open()
                    PeoplePick { id: picker; y: parent.height + 6; without: team.emails; onPicked: (email, name) => team.add(email, name) }
                }
                Repeater {
                    model: team.often
                    OButton { required property var modelData; iconName: "plus"; iconSize: 14; text: (modelData.name || modelData.email).split(/[\s@]/)[0]; onClicked: team.add(modelData.email, modelData.name) }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Rectangle {
                    implicitWidth: lens.width + 6; implicitHeight: 34; radius: 8
                    color: team.c.chrome
                    Row {
                        id: lens
                        x: 3; y: 3
                        Repeater {
                            model: [30, 45, 60, 90, 120]
                            AbstractButton {
                                id: len
                                required property int modelData
                                readonly property bool on: team.minutes === modelData
                                width: lenText.implicitWidth + 22; height: 28
                                hoverEnabled: true
                                Accessible.role: Accessible.RadioButton; Accessible.checked: on; Accessible.name: W.dur(modelData)
                                onClicked: team.minutes = modelData
                                background: Rectangle { radius: 6; color: len.on ? team.c.card : "transparent"; border.width: len.visualFocus ? 2 : 0; border.color: team.c.saffron }
                                contentItem: Text { id: lenText; textFormat: Text.PlainText; text: W.durShort(len.modelData); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: len.on || len.hovered ? team.c.text : team.c.muted }
                            }
                        }
                    }
                }
                Item { Layout.fillWidth: true }
                OButton { kind: "quiet"; iconName: "chevronLeft"; implicitWidth: 34; tip: W.t("prevWeek"); onClicked: team.stepped(-7) }
                Label { textFormat: Text.PlainText; text: team.board.days.length ? W.t("weekN", { n: D.weekNumber(W.date(team.board.days[0])) }) : ""; font.weight: Font.Bold }
                OButton { kind: "quiet"; iconName: "chevronRight"; implicitWidth: 34; tip: W.t("nextWeek"); onClicked: team.stepped(7) }
            }
            // the best moment of each day
            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Repeater {
                    model: team.board.best
                    AbstractButton {
                        id: best
                        required property var modelData
                        required property int index
                        readonly property bool on: team.chosen !== null && team.chosen.day === modelData.day && team.chosen.min === modelData.min
                        Layout.fillWidth: true
                        Layout.preferredWidth: 100
                        implicitHeight: 92
                        hoverEnabled: true
                        Accessible.name: W.dl(modelData.day) + ", " + W.span(modelData.min, modelData.min + team.minutes)
                        onClicked: team.pick = { day: modelData.day, min: modelData.min }
                        background: Rectangle {
                            radius: 12
                            color: best.hovered && !best.on ? team.c.hover : team.c.card
                            border.width: best.on || best.visualFocus ? 2 : 1
                            border.color: best.visualFocus ? team.c.saffron : best.on ? team.c.action : team.c.line
                        }
                        contentItem: Column {
                            leftPadding: 14; topPadding: 12
                            spacing: 3
                            Label { textFormat: Text.PlainText; width: best.width - 28; text: D.capitalize(W.dl(best.modelData.day)); font.pixelSize: 16; font.weight: Font.Bold }
                            Label { textFormat: Text.PlainText; width: best.width - 28; text: W.span(best.modelData.min, best.modelData.min + team.minutes); font.family: "JetBrains Mono" }
                            Label { textFormat: Text.PlainText; width: best.width - 28; text: best.modelData.lunch ? W.t("overLunch") : best.index || team.board.unknown ? team.allFree : W.t("soonest"); font.pixelSize: 13; color: team.c.muted }
                        }
                    }
                }
                Rectangle {
                    visible: team.shown && team.board.best.length === 0
                    Layout.fillWidth: true
                    implicitHeight: 72; radius: 12
                    color: team.c.card; border.width: 1; border.color: team.c.line
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 16
                        Label { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: team.board.waiting ? W.t("askingFree") : W.t("noCommon", { n: W.dur(team.minutes) }) }
                        OButton { visible: !team.board.waiting; text: W.t("nextWeek"); onClicked: team.stepped(7) }
                    }
                }
            }
            // everybody, side by side
            Rectangle {
                id: table
                Layout.fillWidth: true
                implicitHeight: rows.height + 2
                radius: 12
                color: team.c.card; border.width: 1; border.color: team.c.line
                readonly property real first: Math.min(200, width * 0.28)
                readonly property real cell: (width - first) / Math.max(1, team.board.days.length)
                readonly property int headH: 62
                // the hours written over each day, and their line down everybody's
                readonly property var marks: {
                    const out = []
                    for (let m = Math.ceil((team.board.from + 30) / 60) * 60; m < team.board.to - 20; m += 60)
                        if (cell < 96 ? m === 720 : m % 180 === 0) out.push(m)
                    return out
                }
                function px(col, m) { return first + col * cell + 4 + (cell - 8) * team.share(m) }
                Column {
                    id: rows
                    x: 1; y: 1; width: parent.width - 2
                    Item {
                        width: parent.width; height: table.headH
                        Repeater {
                            model: team.board.days
                            Item {
                                id: dayHead
                                required property string modelData
                                required property int index
                                readonly property bool on: modelData === team.hoursDay
                                x: table.first + index * table.cell; width: table.cell; height: table.headH
                                AbstractButton {
                                    id: dayName
                                    x: 4; y: 5; width: parent.width - 8; height: 28
                                    enabled: dayHead.modelData >= team.board.today
                                    hoverEnabled: true
                                    Accessible.name: W.dl(dayHead.modelData)
                                    onClicked: { team.wantedDay = dayHead.modelData; if (team.pick && team.pick.day !== dayHead.modelData) team.pick = null }
                                    background: Rectangle { radius: 6; color: dayHead.on ? team.c.tint : dayName.hovered ? team.c.hover : "transparent"; border.width: dayName.visualFocus ? 2 : 0; border.color: team.c.saffron }
                                    contentItem: Label {
                                        textFormat: Text.PlainText
                                        leftPadding: 6; verticalAlignment: Text.AlignVCenter
                                        text: D.capitalize(W.fmt(dayHead.modelData, table.cell < 100 ? "ddd d" : "dddd d"))
                                        font.pixelSize: 13; font.weight: Font.DemiBold
                                        color: dayHead.modelData === team.board.today ? team.c.saffronInk : dayHead.on ? team.c.tintText : dayName.enabled ? team.c.text : team.c.muted
                                    }
                                }
                                Repeater {
                                    model: table.marks
                                    Label {
                                        textFormat: Text.PlainText
                                        required property int modelData
                                        x: 4 + (dayHead.width - 8) * team.share(modelData) - width / 2; y: 40
                                        text: modelData / 60
                                        font.family: "JetBrains Mono"; font.pixelSize: 12; color: team.c.muted
                                    }
                                }
                            }
                        }
                    }
                    Repeater {
                        model: team.board.rows
                        Item {
                            id: person
                            required property var modelData
                            readonly property bool me: modelData.email === ""
                            readonly property string name: me ? W.t("you") : team.nameOf(modelData.email)
                            width: rows.width; height: 58
                            Rectangle { width: parent.width; height: 1; color: team.c.hourLine }
                            HoverHandler { id: over }
                            Face { x: 12; anchors.verticalCenter: parent.verticalCenter; size: 32; name: person.me ? plume.profile.name || "" : person.name; email: person.me ? plume.profile.email || "" : person.modelData.email }
                            Column {
                                x: 54; width: table.first - 60 - (drop.visible ? 28 : 0)
                                anchors.verticalCenter: parent.verticalCenter
                                Label { textFormat: Text.PlainText; width: parent.width; text: person.name }
                                Label { textFormat: Text.PlainText; width: parent.width; font.pixelSize: 12; color: team.c.muted; text: person.me ? W.t("yourCals") : person.name === person.modelData.email ? "" : person.modelData.email; visible: text !== "" }
                            }
                            OButton {
                                id: drop
                                visible: !person.me && (over.hovered || visualFocus)
                                x: table.first - 34; anchors.verticalCenter: parent.verticalCenter
                                kind: "quiet"; iconName: "close"; iconSize: 12; height_: 26; implicitWidth: 26
                                tip: W.t("removeN", { n: person.name })
                                onClicked: agenda.web.setPref("team", team.emails.filter(e => e !== person.modelData.email))
                            }
                            Repeater {
                                model: person.modelData.days
                                Item {
                                    id: cellBox
                                    required property var modelData
                                    required property int index
                                    x: table.first + index * table.cell; width: table.cell; height: 58
                                    Rectangle { width: 1; height: parent.height; color: team.c.cellLine }
                                    Repeater { model: table.marks; Rectangle { required property int modelData; x: 4 + (cellBox.width - 8) * team.share(modelData); width: 1; height: cellBox.height; color: team.c.hourLine } }
                                    // not known to the cloud: said, never guessed
                                    Hatch { visible: cellBox.modelData.state === "unknown"; anchors.fill: parent; anchors.margins: 5; radius: 5; ink: team.c.line; ToolTip.visible: unknownOver.hovered && visible; ToolTip.text: W.t("notShared"); HoverHandler { id: unknownOver } }
                                    Rectangle { visible: cellBox.modelData.state === "reading"; anchors.fill: parent; anchors.margins: 8; radius: 5; color: team.c.hover }
                                    Repeater {
                                        model: cellBox.modelData.busy.filter(b => b.z > team.board.from && b.a < team.board.to)
                                        Rectangle {
                                            required property var modelData
                                            x: 4 + (cellBox.width - 8) * team.share(modelData.a)
                                            width: Math.max(3, (cellBox.width - 8) * (team.share(modelData.z) - team.share(modelData.a)) - 1)
                                            y: 10; height: 38; radius: 4
                                            color: person.me ? Colors.display(modelData.color, theme.dark) : team.c.muted
                                            opacity: person.me ? 0.85 : 0.45
                                            ToolTip.visible: busyOver.hovered; ToolTip.delay: 300
                                            ToolTip.text: (person.me ? modelData.title || plume.t.untitled : W.t("busy")) + ", " + W.span(Math.max(0, modelData.a), modelData.z)
                                            HoverHandler { id: busyOver }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    Item {
                        width: rows.width; height: 58
                        Rectangle { width: parent.width; height: 1; color: team.c.hourLine }
                        Icon { x: 18; anchors.verticalCenter: parent.verticalCenter; name: "check"; size: 18; color: team.c.okInk }
                        Label { textFormat: Text.PlainText; x: 54; width: table.first - 60; anchors.verticalCenter: parent.verticalCenter; wrapMode: Text.WordWrap; maximumLineCount: 2; text: team.board.waiting ? W.t("askingFree") : team.board.unknown ? team.allFree : W.t("allFree2"); font.weight: Font.Bold; color: team.c.okInk }
                        Repeater {
                            model: team.board.common
                            AbstractButton {
                                id: span
                                required property var modelData
                                readonly property int col: team.board.days.indexOf(modelData.day)
                                readonly property bool on: team.chosen !== null && team.chosen.day === modelData.day && team.chosen.min >= modelData.a && team.chosen.min < modelData.z
                                x: table.first + col * table.cell + 4 + (table.cell - 8) * team.share(modelData.a)
                                width: Math.max(6, (table.cell - 8) * (team.share(modelData.z) - team.share(modelData.a)))
                                y: 10; height: 38
                                hoverEnabled: true
                                Accessible.name: W.dl(modelData.day) + ", " + W.span(modelData.a, modelData.z)
                                // from the keyboard, where it begins; the mouse is answered by the layer above, where it is clicked
                                onClicked: team.pick = { day: modelData.day, min: modelData.a }
                                background: Rectangle { radius: 5; color: span.on || span.hovered ? team.c.ok : team.c.okTint; opacity: span.hovered && !span.on ? 0.55 : 1; border.width: span.visualFocus ? 2 : 1.5; border.color: span.visualFocus ? team.c.saffron : team.c.ok }
                            }
                        }
                    }
                }
                // what is chosen, down everybody's line; its hour above
                Rectangle {
                    visible: team.chosen !== null
                    readonly property int col: team.chosen ? team.board.days.indexOf(team.chosen.day) : 0
                    x: table.px(col, team.chosen ? team.chosen.min : 0)
                    width: Math.max(4, table.px(col, team.chosen ? team.chosen.min + team.minutes : 0) - x)
                    y: table.headH + 1; height: rows.height - table.headH
                    color: Qt.alpha(team.c.action, 0.16)
                    Rectangle { width: 2; height: parent.height; color: team.c.action }
                    Rectangle { anchors.right: parent.right; width: 2; height: parent.height; color: team.c.action }
                    HourTag { visible: !pointer.at; tone: team.c.action; ink: team.c.actionText; text: team.chosen ? W.hm(team.chosen.min) : "" }
                }
                // the hour follows the mouse, over everybody's line
                Item {
                    id: pointer
                    property var at: null
                    x: table.first; y: table.headH; width: table.width - table.first; height: rows.height - table.headH
                    HoverHandler {
                        id: mouse
                        function follow() { pointer.at = hovered ? team.under(point.position.x, table.cell, point.position.y > pointer.height - 58) : null }
                        onPointChanged: follow()
                        onHoveredChanged: follow()
                    }
                    // this layer takes every click: the free moments below it, on the last line, are answered here too
                    TapHandler {
                        onTapped: point => {
                            const last = point.position.y > pointer.height - 58, u = team.under(point.position.x, table.cell, last)
                            if (u && (u.free || !last)) team.pick = { day: u.day, min: u.min }
                        }
                    }
                }
                Rectangle {
                    visible: pointer.at !== null
                    x: pointer.at ? table.px(pointer.at.col, pointer.at.min) : 0
                    width: pointer.at ? Math.max(4, table.px(pointer.at.col, pointer.at.min + team.minutes) - x) : 0
                    y: table.headH + 1; height: rows.height - table.headH
                    radius: 4
                    color: Qt.alpha(pointer.at && pointer.at.free ? team.c.ok : team.c.text, pointer.at && pointer.at.free ? 0.2 : 0.09)
                    border.width: 1.5; border.color: pointer.at && pointer.at.free ? team.c.ok : team.c.muted
                    HourTag { tone: team.c.text; ink: team.c.card; text: pointer.at ? W.span(pointer.at.min, pointer.at.min + team.minutes) : "" }
                }
            }
            // the hours of a day, one touch each, or any other one typed
            Rectangle {
                id: hours
                readonly property var starts: team.board.starts[team.hoursDay] || []
                visible: team.hoursDay !== ""
                Layout.fillWidth: true
                implicitHeight: hoursIn.height + 28
                radius: 12
                color: team.c.card; border.width: 1; border.color: team.c.line
                Column {
                    id: hoursIn
                    x: 16; y: 14; width: parent.width - 32
                    spacing: 12
                    RowLayout {
                        width: parent.width
                        spacing: 10
                        Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: team.hoursDay ? D.capitalize(W.dl(team.hoursDay)) : ""; font.pixelSize: 16; font.weight: Font.Bold }
                        Label { textFormat: Text.PlainText; text: W.t("startsAt"); color: team.c.muted }
                        TimeField {
                            id: startField
                            readonly property string told: team.chosen ? String(Math.floor(team.chosen.min / 60)).padStart(2, "0") + ":" + String(team.chosen.min % 60).padStart(2, "0") : ""
                            width: 96
                            value: told
                            onToldChanged: value = told
                            Accessible.name: W.t("startsAt")
                            onValueChanged: {
                                if (value === told || !/^\d\d:\d\d$/.test(value)) return
                                const m = +value.slice(0, 2) * 60 + +value.slice(3)
                                if (m + team.minutes <= 1440 && team.ahead(team.hoursDay, m)) team.pick = { day: team.hoursDay, min: m }
                                else Qt.callLater(() => { value = told })
                            }
                        }
                    }
                    Flow {
                        width: parent.width
                        spacing: 6
                        visible: hours.starts.length > 0
                        Repeater {
                            model: hours.starts
                            AbstractButton {
                                id: hour
                                required property int modelData
                                readonly property bool on: team.chosen !== null && team.chosen.min === modelData
                                width: hourText.implicitWidth + 24; height: 34
                                hoverEnabled: true
                                Accessible.role: Accessible.RadioButton; Accessible.checked: on; Accessible.name: W.hm(modelData)
                                onClicked: team.pick = { day: team.hoursDay, min: modelData }
                                background: Rectangle { radius: 17; color: hour.on ? team.c.action : hour.hovered ? team.c.okTint : team.c.card; border.width: hour.visualFocus ? 2 : 1; border.color: hour.visualFocus ? team.c.saffron : hour.on ? team.c.action : team.c.line }
                                contentItem: Text { id: hourText; textFormat: Text.PlainText; text: W.hm(hour.modelData); horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: "JetBrains Mono"; font.pixelSize: 14; font.weight: Font.Medium; color: hour.on ? team.c.actionText : team.c.text }
                            }
                        }
                    }
                    Label { textFormat: Text.PlainText; visible: hours.starts.length === 0; width: parent.width; wrapMode: Text.WordWrap; color: team.c.muted; text: W.t(team.board.waiting ? "askingFree" : "noStart") }
                    Label { textFormat: Text.PlainText; visible: team.notFree.length > 0; width: parent.width; wrapMode: Text.WordWrap; font.weight: Font.DemiBold; color: team.c.danger; text: W.t("notFreeThen", { n: W.list(team.notFree) }) }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 10
                OButton {
                    kind: "primary"; height_: 38
                    enabled: team.chosen !== null
                    text: !team.chosen ? W.t("pickMoment") : W.t(team.moving ? "moveTo" : "createAt", { w: W.t("dayAt", { d: W.dayName(team.chosen.day, true), t: W.hm(team.chosen.min) }) })
                    onClicked: team.moving ? team.moveWanted(team.moving, team.chosen.day, team.chosen.min, team.minutes) : team.createWanted(team.chosen.day, team.chosen.min, team.minutes, team.emails)
                }
                OButton { visible: !team.moving && agenda.web.open; height_: 38; text: W.t("proposeDates"); onClicked: team.proposeWanted(team.emails.map(e => ({ email: e, name: team.nameOf(e) }))) }
                Label { textFormat: Text.PlainText; height: 38; verticalAlignment: Text.AlignVCenter; text: W.t("onlyBusy"); color: team.c.muted }
            }
        }
    }
}
