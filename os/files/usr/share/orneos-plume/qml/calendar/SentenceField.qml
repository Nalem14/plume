// The sentence that writes an event (« Déjeuner avec Léa jeudi 12h30 »): understood as it is typed, the words read are
// lit, each thing understood is a chip that can be changed, and the event is already on the grid (draft). Entrée adds
// it, Ctrl+Entrée adds it and opens its card. Everything is read here (sentence.js); nothing is sent.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "sentence.js" as S
import "words.js" as W

Rectangle {
    id: cap
    readonly property var c: theme.c
    property string seen: D.iso(new Date())      // the day one is looking at
    property var newCalendar: () => agenda.defaultCalendar
    property bool narrow: false
    property alias text: input.text
    readonly property bool typing: input.activeFocus
    signal submitted(var fields, bool open)
    signal said(string text)                     // something to tell (no calendar to write to…)

    property var folk: []
    property var like: null                      // an event of the past written the same way
    property int calendarId: 0                   // chosen by hand (0: what the sentence says, else the usual one)
    property var who: ({})                       // the people invited, once said yes: {email: true}
    property bool waiting: false                 // a Meet is being made
    readonly property var r: text.trim() ? S.read(text, folk) : null
    readonly property bool live: r !== null && (r.ok || r.start !== null)
    readonly property var when: { agenda.web.rev; return r ? S.when(r, like, seen) : null }
    readonly property int target: calendarId || (r && r.cal) || (like && like.calendarId) || newCalendar()
    readonly property var calendar: agenda.calendars.find(x => x.id === target) || ({ name: "", color: "#002FA7" })
    readonly property string place: r ? r.place || (like && like.location) || "" : ""
    readonly property var crowd: when && !when.all && live ? agenda.web.under(S.seconds(when.day, when.start), S.seconds(when.day, when.end), "") : []
    readonly property var likes: r && !like && !live && r.title.length >= 2 ? agenda.suggestions(r.title).slice(0, 3) : []
    // on the grid while it is typed: {from, to, allDay, title, color, bad}
    readonly property var draft: !live ? null : {
        from: when.all ? W.date(when.day) : S.moment(when.day, when.start),
        to: when.all ? W.date(W.plus(when.to || when.day, 1)) : S.moment(when.day, when.end),
        allDay: !!when.all, title: r.title, color: calendar.color, bad: crowd.length > 0
    }
    onRChanged: if (like && (!r || !S.fold(r.title).startsWith(S.fold(like.title)))) like = null

    function clear() { input.text = ""; like = null; calendarId = 0; who = ({}); waiting = false }
    function focusIn() { input.forceActiveFocus(); input.selectAll() }
    function fill(words) { input.text = words; input.forceActiveFocus(); input.cursorPosition = input.text.length }
    function fields() {
        const guests = (r.who || []).map(p => p.email).filter(e => who[e])
        const f = Object.assign({ eventId: 0, rid: "", calendarId: target, title: r.title || text.trim(), location: place,
                                  description: "", attendees: guests }, S.times(when))
        f.alarms = r.alarm !== null ? [String(r.alarm)] : like && like.alarms && like.alarms.length ? like.alarms : agenda.web.alarms(target, !!when.all)
        if (r.rrule) f.rrule = r.rrule
        if (r.url) f.url = r.url
        const trip = when.all ? 0 : r.travel || agenda.web.trip(place)
        if (trip) f.travel = trip
        return f
    }
    property var held: null                      // the event waiting for its Meet
    property bool heldOpen: false
    function commit(open) {
        if (!text.trim()) { focusIn(); return }
        if (waiting) return
        if (!target) { said(W.t("noCalToWrite")); return }
        const f = fields()
        if (r.meet || (agenda.web.prefs.meet && f.attendees.length)) {
            held = f; heldOpen = open; waiting = true
            agenda.createMeet(f.title)
            return
        }
        clear()
        submitted(f, open)
    }
    Connections {
        target: agenda
        enabled: cap.waiting
        function onMeetCreated(url) {
            const f = cap.held, open = cap.heldOpen
            cap.held = null
            if (url) { f.meet = url; f.description = "Orneos Meet : " + url }
            else cap.said(plume.t.meet_failed)
            cap.clear()
            cap.submitted(f, open)
        }
    }

    implicitHeight: 46 + (chips.visible ? chips.height + 10 : 0)
    radius: 10
    color: c.card
    border.width: input.activeFocus ? 2 : theme.dark ? 1 : 0
    border.color: input.activeFocus ? c.saffron : c.line

    RowLayout {
        id: line
        x: 14; width: parent.width - 21; height: 46
        spacing: 10
        Icon { name: cap.waiting ? "clock" : "plus"; size: 18; color: cap.c.action }
        TextInput {
            id: input
            objectName: "sentence"
            Layout.fillWidth: true
            Layout.fillHeight: true
            verticalAlignment: TextInput.AlignVCenter
            clip: true
            readOnly: cap.waiting
            selectByMouse: true
            font.family: "Schibsted Grotesk"; font.pixelSize: 16
            color: cap.c.text
            selectionColor: cap.c.tint; selectedTextColor: cap.c.text
            Accessible.role: Accessible.EditableText
            Accessible.name: W.t("newEvent")
            onActiveFocusChanged: if (activeFocus) cap.folk = agenda.web.known()
            onTextEdited: if (!text.trim()) cap.clear()
            Keys.onReturnPressed: event => cap.commit(!!(event.modifiers & Qt.ControlModifier))
            Keys.onEnterPressed: event => cap.commit(!!(event.modifiers & Qt.ControlModifier))
            Keys.onEscapePressed: event => { if (text) cap.clear(); else focus = false }
            Text {
                visible: input.text === ""
                anchors.fill: parent
                verticalAlignment: Text.AlignVCenter
                textFormat: Text.PlainText
                elide: Text.ElideRight
                text: W.t(cap.narrow ? "capPhShort" : "capPh")
                font: input.font
                color: cap.c.muted
            }
            // the words understood
            Repeater {
                model: cap.r ? cap.r.spans : []
                Rectangle {
                    required property var modelData
                    readonly property rect a: { input.contentWidth; input.cursorPosition; input.width; return input.positionToRectangle(modelData[0]) }
                    readonly property rect b: { input.contentWidth; input.cursorPosition; input.width; return input.positionToRectangle(modelData[1]) }
                    z: -1
                    x: a.x - 2; width: b.x - a.x + 4
                    y: (input.height - height) / 2; height: 24
                    radius: 4
                    color: cap.c.saffronTint
                }
            }
        }
        DictateButton {
            onSaid: words => cap.fill((input.text.trim() + " " + words.trim().replace(/[.!]+$/, "")).trim())
            onProblem: words => cap.said(words)
        }
        OButton { kind: "primary"; height_: 34; text: W.t("add"); enabled: !cap.waiting; onClicked: cap.commit(false) }
    }

    readonly property color inkBlue: c.tintText
    readonly property color inkGreen: c.okInk
    Flow {
        id: chips
        x: 42; y: 46
        width: parent.width - 54
        visible: cap.r !== null && (cap.live || cap.likes.length > 0 || cap.like !== null || cap.place !== "" || cap.r.who.length > 0)
        spacing: 6
        Chip {
            id: dayChip
            visible: cap.live
            iconName: "calendar"; ink: cap.inkBlue; ground: cap.c.tint
            text: cap.live ? W.dayName(cap.when.day) + (cap.when.to && cap.when.to !== cap.when.day ? " – " + W.dayName(cap.when.to) : "") : ""
            onClicked: { days.selected = W.date(cap.when.day); dayPop.open() }
            Popup {
                id: dayPop
                y: parent.height + 6
                width: 268; padding: 12
                background: Rectangle { radius: 12; color: cap.c.overlay; border.width: 1; border.color: cap.c.overlayLine }
                contentItem: MiniMonth {
                    id: days
                    weekBand: false
                    onPicked: day => { dayPop.close(); cap.fill(S.redate(cap.text, cap.r, D.iso(day))) }
                }
            }
        }
        Chip {
            id: timeChip
            visible: cap.live
            live: cap.live && !cap.when.all
            iconName: "clock"; ink: cap.inkBlue; ground: cap.c.tint
            text: !cap.live ? "" : cap.when.all ? W.t("allDay") : W.span(cap.when.start, cap.when.end) + (cap.when.auto ? ", " + W.t(cap.when.none ? "noFree" : "firstFree") : "")
            readonly property int size: cap.live && !cap.when.all ? cap.when.end - cap.when.start : 60
            onClicked: timeMenu.open()
            OMenu {
                id: timeMenu
                y: parent.height + 6
                heading: W.t("freeThen")
                Repeater {
                    model: timeMenu.visible ? agenda.web.freeTimes(cap.when.day, timeChip.size, 8) : []
                    OMenuItem {
                        required property var modelData
                        iconName: "clock"; text: W.span(modelData[0], modelData[0] + timeChip.size)
                        onTriggered: cap.fill(S.retime(cap.text, cap.r, modelData[0], modelData[0] + timeChip.size))
                    }
                }
                Rectangle { width: parent.width; height: 1; color: cap.c.hairline }
                Repeater {
                    model: [15, 30, 45, 60, 90, 120]
                    OMenuItem {
                        required property int modelData
                        iconName: modelData === timeChip.size ? "check" : ""
                        text: W.dur(modelData)
                        onTriggered: cap.fill(S.retime(cap.text, cap.r, cap.when.start, cap.when.start + modelData))
                    }
                }
            }
        }
        Chip {
            visible: cap.crowd.length > 0
            live: false
            iconName: "warning"; ink: cap.c.danger; ground: cap.c.dangerTint
            text: visible ? W.t("overlaps", { t: cap.crowd[0] || plume.t.untitled }) : ""
        }
        Chip {
            // another moment of that day, the nearest one long enough
            readonly property var other: cap.crowd.length === 0 ? null
                : agenda.web.freeTimes(cap.when.day, timeChip.size, 12).slice().sort((a, b) => Math.abs(a[0] - cap.when.start) - Math.abs(b[0] - cap.when.start))[0] || null
            visible: other !== null
            iconName: "clock"; ink: cap.inkGreen; ground: cap.c.okTint
            text: other ? W.t("rather", { t: W.hm(other[0]) }) : ""
            onClicked: cap.fill(S.retime(cap.text, cap.r, other[0], other[0] + timeChip.size))
        }
        Chip {
            visible: !!cap.r && cap.r.rrule !== ""
            live: false
            iconName: "repeat"; ground: cap.c.okTint; ink: cap.inkGreen
            text: visible ? W.ruleText(cap.r.rrule) : ""
        }
        Chip {
            visible: cap.place !== ""
            live: false
            iconName: "pin"; ink: cap.c.famSpace; ground: Qt.alpha(cap.c.famSpace, 0.13)
            text: cap.place
        }
        Repeater {
            model: cap.r ? cap.r.who : []
            Chip {
                required property var modelData
                readonly property bool on: !!cap.who[modelData.email]
                readonly property int free: { agenda.web.rev; return cap.live && !cap.when.all ? agenda.web.personFree(modelData.email, cap.when.day, cap.when.start, cap.when.end) : -1 }
                iconName: on ? "check" : "people"; ink: cap.inkGreen; ground: cap.c.okTint
                text: W.t(on ? "invitedN" : "inviteN", { n: modelData.name.split(/\s+/)[0] }) + (free === 0 ? ", " + W.t("busyLow") : free === 1 ? ", " + W.t("freeLow") : "")
                onClicked: { const o = Object.assign({}, cap.who); if (on) delete o[modelData.email]; else o[modelData.email] = true; cap.who = o; input.forceActiveFocus() }
            }
        }
        Chip { visible: !!cap.r && cap.r.meet; live: false; iconName: "video"; ink: cap.inkBlue; ground: cap.c.tint; text: "Meet" }
        Chip { visible: !!cap.r && cap.r.travel > 0; live: false; iconName: "pin"; text: visible ? W.t("tripN", { n: W.dur(cap.r.travel) }) : "" }
        Chip { visible: !!cap.r && cap.r.alarm !== null; live: false; iconName: "bell"; text: visible ? W.alarmText(cap.r.alarm, false) : "" }
        Chip {
            id: calChip
            visible: cap.live || cap.like !== null
            iconName: "list"
            readonly property color tone: Colors.display(cap.calendar.color, theme.dark)
            ink: Colors.over(tone, 0.75, cap.c.text); ground: Colors.over(tone, theme.dark ? 0.30 : 0.15, cap.c.card)
            text: cap.calendar.name
            onClicked: calMenu.open()
            OMenu {
                id: calMenu
                y: parent.height + 6
                Repeater {
                    model: agenda.calendars.filter(x => !x.readonly)
                    OMenuItem {
                        required property var modelData
                        text: modelData.label
                        iconName: modelData.id === cap.target ? "check" : "calendar"
                        onTriggered: { cap.calendarId = modelData.id; input.forceActiveFocus() }
                    }
                }
            }
        }
        // what I already wrote like this
        Repeater {
            model: cap.likes
            Chip {
                required property var modelData
                iconName: "history"
                text: modelData.title + ", " + (modelData.allDay ? W.t("allDay").toLowerCase() : W.dur(modelData.minutes)) + (modelData.location ? ", " + modelData.location : "")
                onClicked: { cap.fill(modelData.title + " "); cap.like = modelData }
            }
        }
    }
}
