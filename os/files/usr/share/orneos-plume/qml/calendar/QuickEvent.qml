// The quick creation, beside the slot chosen in the grid (a second click, a double click, a drag, Entrée): a title,
// the calendar (the last one used, changed in one click), Entrée creates it at once. What I already wrote that
// starts the same way is offered below the title, with its calendar, its length, its place and its reminders: a
// week of the same appointments is typed in a few letters. « Plus d'options » opens the whole editor with it.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "repeat.js" as R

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
    readonly property var writable: agenda.calendars.filter(c => !c.readonly)
    readonly property var calendar: writable.find(c => c.id === calendarId) || ({ name: "", color: "#002FA7" })
    readonly property var suggestions: titleField.text.trim().length >= 2 ? agenda.suggestions(titleField.text) : []
    property alias titleText: titleField.text
    property point anchorPoint
    property real anchorWidth
    property real anchorHeight
    signal changedRange(date from, date to, bool allDay)     // the slot in the grid follows (a suggestion's length)
    signal titleTyped(string title, string color)
    signal moreRequested(var fields)
    signal created(string title)

    function defaultAlarms(allDayEvent) {
        const pref = plume.prefs.cal_reminder
        return pref === "" || pref === undefined || pref === null ? [] : [String(allDayEvent ? R.convert(pref, true) : pref)]
    }
    function show(start, end, wholeDay, anchorItem, calendar) {
        from = start; to = end; allDay = wholeDay
        sized = !wholeDay && Math.round((end - start) / 60000) !== (plume.prefs.cal_duration || 60)
        calendarId = calendar
        place = ""
        alarms = defaultAlarms(wholeDay)
        current = -1
        saved = false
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
    onHeightChanged: if (opened) place_()

    function apply(s) {
        titleField.text = s.title
        if (writable.some(c => c.id === s.calendarId))
            calendarId = s.calendarId
        place = s.location || ""
        if (s.allDay && !allDay) {
            allDay = true
            from = D.startOfDay(from)
            to = D.addDays(from, 1)
        } else if (!s.allDay && !allDay && s.minutes > 0 && !sized) {
            to = new Date(from.getTime() + s.minutes * 60000)
        }
        alarms = (s.alarms || []).length ? s.alarms.slice() : defaultAlarms(allDay)
        current = -1
        changedRange(from, to, allDay)
        titleField.cursorPosition = titleField.text.length
    }
    function fields() {
        return {
            eventId: 0, rid: "", calendarId: calendarId, title: titleField.text.trim() || plume.t.untitled,
            allDay: allDay, start: allDay ? D.iso(from) : D.isoLocal(from),
            end: allDay ? D.iso(to > from ? to : D.addDays(from, 1)) : D.isoLocal(to),
            location: place, description: "", meet: "", attendees: [], alarms: alarms
        }
    }
    function save() {
        if (current >= 0 && current < suggestions.length) {
            apply(suggestions[current])
        }
        const f = fields()
        saved = true
        agenda.save(f)
        close()
        created(f.title)
    }
    function more() {
        const f = fields()
        f.title = titleField.text.trim()
        saved = true
        close()
        moreRequested(f)
    }
    onCalendarChanged: titleTyped(titleField.text, calendar.color)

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

            OTextField {
                id: titleField
                objectName: "quickTitle"
                Layout.fillWidth: true
                plain: true
                placeholderText: plume.t.cal_quick_ph
                font.pixelSize: 19; font.weight: Font.DemiBold
                Accessible.name: plume.t.cal_quick_ph
                onTextChanged: { quick.current = -1; quick.titleTyped(text, quick.calendar.color) }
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
                                Layout.fillWidth: true
                                text: sug.modelData.title
                                elide: Text.ElideRight
                                font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
                                color: quick.c.text
                            }
                            Text {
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
                    Layout.fillWidth: true
                    text: {
                        const day = D.capitalize(quick.loc.toString(quick.from, "dddd d MMMM"))
                        if (quick.allDay) {
                            const last = D.addDays(quick.to, -1)
                            return (last > quick.from ? day + " – " + quick.loc.toString(last, "d MMMM") : day) + " · " + plume.t.all_day
                        }
                        return day + " · " + D.hm(quick.from) + " – " + D.hm(quick.to)
                    }
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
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
                    Layout.fillWidth: true
                    text: quick.place
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: quick.c.text
                }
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
                                text: modelData.name
                                dot: Colors.display(modelData.color, theme.dark)
                                onTriggered: { quick.calendarId = modelData.id; titleField.forceActiveFocus() }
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
                Layout.fillWidth: true
                text: plume.t.cal_quick_hint
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: quick.c.faint
            }
            OButton { text: plume.t.cal_more_options; kind: "quiet"; onClicked: quick.more() }
            OButton { text: plume.t.save; kind: "primary"; enabled: quick.calendarId > 0; onClicked: quick.save() }
        }
    }
}
