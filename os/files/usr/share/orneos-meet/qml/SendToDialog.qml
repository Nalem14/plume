// « Envoyer vers… » on a message, as Meet web's meet-sendto.js: a task (its list, its due day and time), a note
// (its folder), a Kanban card (board, column, due day) or an event (calendar, day, start and end or all day). The
// title and the text come from the message and can be changed; « Reformuler avec Ornis » writes them for the place
// chosen (and the day the message gives), only on a click. A link back to the message goes with it unless unticked.
// The last place, list, folder, board, column and calendar come back (meet.sendToMemory).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    property var message: ({})
    property string target: "task"
    property var memory: ({})
    property var lists: ({})          // what each place offers, once loaded: task, event, note, card, stacks
    property var failed: ({})
    property bool busy: false
    property string error: ""
    property int ornisRequest: -1
    property string extraDue: ""      // a day Ornis gave that is not in the list of days
    property string extraDate: ""
    property int length: 60           // an event's length in minutes: the end follows the start
    signal created(string text, string url)

    title: app.t.st_title
    tint: c.famOrganize

    readonly property var targets: [{ id: "task", icon: "checklist", text: app.t.st_task }, { id: "note", icon: "note", text: app.t.st_note },
                                    { id: "card", icon: "kanban", text: app.t.st_card }, { id: "event", icon: "calendar", text: app.t.st_event }]
                                   .filter(x => meet.sendTargets.indexOf(x.id) >= 0)

    function pad(n) { return (n < 10 ? "0" : "") + n }
    function ymd(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) }
    function days(extra, none) {
        const out = none ? [{ text: app.t.st_no_due, value: "" }] : []
        const now = new Date()
        for (let i = 0; i < 120; i++) {
            const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i)
            out.push({ text: app.day(Math.round(d.getTime() / 1000) + 43200), value: ymd(d) })
        }
        if (extra && !out.some(x => x.value === extra)) {
            const p = extra.split("-")
            const d = new Date(+p[0], +p[1] - 1, +p[2])
            out.push({ text: app.day(Math.round(d.getTime() / 1000) + 43200), value: extra })
        }
        return out
    }
    function times(none) {
        const out = none ? [{ text: app.t.st_no_time, value: "" }] : []
        for (let m = 0; m < 24 * 60; m += 15) out.push({ text: pad(Math.floor(m / 60)) + ":" + pad(m % 60), value: pad(Math.floor(m / 60)) + ":" + pad(m % 60) })
        return out
    }
    function minutes(clock) { const p = String(clock).split(":"); return (+p[0]) * 60 + (+p[1]) }
    function clockOf(m) { m = ((m % 1440) + 1440) % 1440; return pad(Math.floor(m / 60)) + ":" + pad(m % 60) }

    function start(m, place) {
        message = m
        memory = meet.sendToMemory()
        lists = ({}); failed = ({}); error = ""; busy = false; ornisRequest = -1; extraDue = ""; extraDate = ""; length = 60
        const ids = targets.map(x => x.id)
        target = ids.indexOf(place) >= 0 ? place : (ids.indexOf(memory.target) >= 0 ? memory.target : ids[0])
        const plain = String(m.plain || "").trim()
        const first = plain.split("\n")[0].replace(/\s+/g, " ").trim()
        nameField.text = first.length > 120 ? first.slice(0, 119) + "…" : first
        textField.text = plain
        withLink.checked = true
        folderField.text = memory.folder !== undefined ? memory.folder : "Meet"
        dueDay.currentIndex = 0; dueTime.currentIndex = 0; cardDue.currentIndex = 0
        const at = new Date(Date.now() + 3600 * 1000); at.setMinutes(0, 0, 0)
        eventDay.select(ymd(at)); startTime.select(clockOf(at.getHours() * 60)); endTime.select(clockOf(at.getHours() * 60 + 60))
        allDay.checked = false
        open()
        load()
        nameField.forceActiveFocus()
        nameField.selectAll()
    }
    function load() {
        if (lists[target] === undefined && !failed[target]) meet.sendToLoad(target)
    }
    onTargetChanged: if (visible) load()

    function chosen(box) { return box.currentIndex >= 0 && box.model[box.currentIndex] ? box.model[box.currentIndex] : null }
    readonly property bool ready: {
        if (busy || nameField.text.trim() === "") return false
        if (target === "task") return !!chosen(taskList)
        if (target === "card") return !!chosen(boardBox) && !!chosen(stackBox)
        if (target === "event") return !!chosen(eventCal) && (allDay.checked || minutes(endTime.currentValue) !== minutes(startTime.currentValue))
        return true
    }
    function submit() {
        if (!ready) return
        error = ""
        const where = target === "task" ? chosen(taskList).text : target === "event" ? chosen(eventCal).text
                    : target === "card" ? chosen(boardBox).text : (folderField.text.trim() || app.t.st_note)
        busy = true
        meet.sendTo({ target: target, title: nameField.text.trim(), text: textField.text, withLink: withLink.checked,
                      messageId: message.id || 0, author: message.name || "", whereLabel: where,
                      list: target === "task" ? chosen(taskList).value : "", due: dueDay.currentValue || "", dueTime: dueTime.currentValue || "",
                      folder: folderField.text, board: target === "card" ? chosen(boardBox).value : "", stack: target === "card" ? chosen(stackBox).value : "",
                      cardDue: cardDue.currentValue || "", calendar: target === "event" ? chosen(eventCal).value : "",
                      date: eventDay.currentValue || "", start: startTime.currentValue || "", end: endTime.currentValue || "", allDay: allDay.checked })
    }
    function rewrite() {
        const now = new Date()
        const week = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        ornisRequest = ornis.ask("sendto", { target: target, text: String(message.plain || "").trim(), author: message.name || "",
                                             room: meet.room.name || "Meet", today: ymd(now) + " (" + week[now.getDay()] + ") " + pad(now.getHours()) + ":" + pad(now.getMinutes()) })
    }
    function parseObject(text) {
        text = String(text || "")
        const a = text.indexOf("{"), b = text.lastIndexOf("}")
        if (a < 0 || b <= a) return null
        try { const d = JSON.parse(text.slice(a, b + 1)); return d && typeof d === "object" && !Array.isArray(d) ? d : null } catch (e) { return null }
    }

    Connections {
        target: meet
        function onSendToLoaded(what, items) {
            if (!dialog.visible) return          // (the answer may come before the opening's animation ends)
            const key = what.split(":")[0]
            if (what.endsWith(":failed")) {
                const f = Object.assign({}, dialog.failed); f[key] = true; dialog.failed = f
                dialog.error = app.t.st_unreachable
                return
            }
            const l = Object.assign({}, dialog.lists)
            if (key === "stacks") {
                if (what.slice(7) !== String(boardBox.currentValue || "")) return
                l.stacks = items
            } else l[key] = items
            dialog.lists = l
            Qt.callLater(dialog.restore, key)
        }
        function onSentTo(ok, text, url) {
            if (!dialog.visible) return
            dialog.busy = false
            if (!ok) { dialog.error = text; return }
            dialog.close()
            dialog.created(text, url)
        }
    }
    Connections {
        target: ornis
        function onAnswered(request, kind, text) {
            if (request !== dialog.ornisRequest) return
            dialog.ornisRequest = -1
            const o = dialog.parseObject(text)
            if (!o || !o.title) { dialog.error = app.t.ornis_failed; return }
            nameField.text = String(o.title).slice(0, 255)
            if (o.text) textField.text = String(o.text)
            const date = /^\d{4}-\d{2}-\d{2}$/.test(o.date || "") ? o.date : ""
            const m = /^(\d{1,2}):(\d{2})$/.exec(o.time || "")
            const clock = m ? dialog.pad(+m[1]) + ":" + m[2] : ""
            if (date) {
                dialog.extraDue = date; dialog.extraDate = date
                Qt.callLater(() => {
                    dueDay.select(date); cardDue.select(date); eventDay.select(date)
                    if (clock && clock.slice(3) % 15 === 0) {
                        dueTime.select(clock); allDay.checked = false; startTime.select(clock); endTime.select(dialog.clockOf(dialog.minutes(clock) + dialog.length))
                    }
                })
            }
            app.toast(app.t.st_ornis_done)
        }
        function onFailed(request, kind, text) {
            if (request !== dialog.ornisRequest) return
            dialog.ornisRequest = -1
            dialog.error = text || app.t.ornis_failed
        }
    }
    // the choices of last time, once their list is there
    function restore(key) {
        if (key === "task") taskList.select(memory.task || "")
        else if (key === "event") eventCal.select(memory.event || "")
        else if (key === "card") { boardBox.select(memory.board || ""); meet.sendToStacks(String(boardBox.currentValue || "")) }
        else if (key === "stacks") stackBox.select(memory.stack || "")
    }

    // the places, as a segmented choice
    Rectangle {
        Layout.fillWidth: true
        implicitHeight: 40; radius: 10
        color: dialog.c.hover
        visible: dialog.targets.length > 1
        RowLayout {
            anchors.fill: parent; anchors.margins: 3
            spacing: 2
            Repeater {
                model: dialog.targets
                AbstractButton {
                    id: place
                    required property var modelData
                    readonly property bool on: dialog.target === modelData.id
                    objectName: "place-" + modelData.id
                    Layout.fillWidth: true; Layout.fillHeight: true
                    hoverEnabled: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: modelData.text
                    Accessible.checked: on
                    onClicked: dialog.target = modelData.id
                    background: Rectangle { radius: 8; color: place.on ? dialog.c.card : "transparent"; border.width: place.on ? 1 : 0; border.color: dialog.c.line }
                    contentItem: Item {
                        Row {
                            anchors.centerIn: parent
                            width: Math.min(implicitWidth, place.width - 8)
                            spacing: 6
                            Icon { id: placeIcon; name: place.modelData.icon; size: 14; color: place.on ? dialog.c.text : dialog.c.muted; visible: dialog.width > 480
                                   anchors.verticalCenter: parent.verticalCenter }
                            Text { textFormat: Text.PlainText; text: place.modelData.text; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter
                                   width: Math.min(implicitWidth, place.width - 8 - (placeIcon.visible ? 20 : 0))
                                   font.pixelSize: 13; font.weight: place.on ? Font.DemiBold : Font.Medium; color: place.on ? dialog.c.text : dialog.c.muted }
                        }
                    }
                }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        Icon { name: "chat"; size: 13; color: dialog.c.muted }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; font.pixelSize: 12; color: dialog.c.muted
               text: app.t.st_from.replace("%1", dialog.message.name || "").replace("%2", meet.room.name || "Meet") }
    }
    Text { textFormat: Text.PlainText; text: app.t.st_name; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
    OTextField { id: nameField; objectName: "sendName"; Layout.fillWidth: true; maximumLength: 255; Accessible.name: app.t.st_name; onAccepted: dialog.submit() }
    Text { textFormat: Text.PlainText; text: dialog.target === "card" || dialog.target === "event" ? app.t.st_desc : app.t.st_text; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
    OTextArea { id: textField; objectName: "sendText"; Layout.fillWidth: true; Layout.preferredHeight: 104; wrapMode: TextEdit.Wrap; Accessible.name: app.t.st_text }
    OButton {
        objectName: "sendOrnis"
        visible: String(dialog.message.plain || "").trim() !== ""
        kind: "quiet"; iconName: "ornis"; height_: 30
        text: dialog.ornisRequest >= 0 ? app.t.st_ornis_working : app.t.st_ornis
        enabled: dialog.ornisRequest < 0
        onClicked: dialog.rewrite()
    }
    OSwitch { id: withLink; objectName: "sendLink"; text: app.t.st_link; checked: true }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: dialog.c.line }

    // a task: its list, its due day and time
    GridLayout {
        visible: dialog.target === "task"
        Layout.fillWidth: true
        columns: 2; columnSpacing: 12; rowSpacing: 6
        Text { textFormat: Text.PlainText; Layout.columnSpan: 2; text: app.t.st_list; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: taskList; objectName: "sendList"; Layout.columnSpan: 2; Layout.fillWidth: true; model: dialog.lists.task || []
                    displayText: dialog.lists.task === undefined ? app.t.st_loading : currentText }
        Text { textFormat: Text.PlainText; text: app.t.st_due; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        Text { textFormat: Text.PlainText; text: app.t.st_time; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: dueDay; objectName: "sendDue"; Layout.fillWidth: true; model: dialog.days(dialog.extraDue, true)
                    onCurrentValueChanged: if (!currentValue) dueTime.currentIndex = 0 }
        OComboBox { id: dueTime; Layout.preferredWidth: 130; model: dialog.times(true); enabled: !!dueDay.currentValue }
    }
    // a note: its folder (those in use are offered)
    ColumnLayout {
        visible: dialog.target === "note"
        Layout.fillWidth: true
        spacing: 6
        Text { textFormat: Text.PlainText; text: app.t.st_folder; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OTextField { id: folderField; objectName: "sendFolder"; Layout.fillWidth: true; maximumLength: 100; placeholderText: app.t.st_no_folder }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: (dialog.lists.note || []).slice(0, 12)
                AbstractButton {
                    id: folderChip
                    required property var modelData
                    readonly property bool on: folderField.text.trim() === modelData.value
                    implicitHeight: 28; implicitWidth: folderText.implicitWidth + 22
                    hoverEnabled: true
                    onClicked: folderField.text = modelData.value
                    background: Rectangle { radius: 14; color: folderChip.on ? dialog.c.tint : folderChip.hovered ? dialog.c.hover : "transparent"
                                            border.width: 1; border.color: folderChip.on ? dialog.c.accentLine : dialog.c.line }
                    contentItem: Text { id: folderText; textFormat: Text.PlainText; text: folderChip.modelData.text; horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter; font.pixelSize: 12; color: folderChip.on ? dialog.c.tintText : dialog.c.text }
                }
            }
        }
    }
    // a card: board, column, due day
    GridLayout {
        visible: dialog.target === "card"
        Layout.fillWidth: true
        columns: 2; columnSpacing: 12; rowSpacing: 6
        Text { textFormat: Text.PlainText; text: app.t.st_board; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        Text { textFormat: Text.PlainText; text: app.t.st_column; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: boardBox; objectName: "sendBoard"; Layout.fillWidth: true; model: dialog.lists.card || []
                    displayText: dialog.lists.card === undefined ? app.t.st_loading : currentText
                    onActivated: { const l = Object.assign({}, dialog.lists); delete l.stacks; dialog.lists = l; meet.sendToStacks(String(currentValue || "")) } }
        OComboBox { id: stackBox; objectName: "sendStack"; Layout.fillWidth: true; model: dialog.lists.stacks || []
                    displayText: dialog.lists.stacks === undefined && dialog.lists.card !== undefined && boardBox.count > 0 ? app.t.st_loading : currentText }
        Text { textFormat: Text.PlainText; Layout.columnSpan: 2; text: app.t.st_due; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: cardDue; Layout.columnSpan: 2; Layout.fillWidth: true; model: dialog.days(dialog.extraDue, true) }
        Text { textFormat: Text.PlainText; Layout.columnSpan: 2; visible: dialog.lists.card !== undefined && boardBox.count === 0; text: app.t.st_none_card; font.pixelSize: 12; color: dialog.c.danger }
    }
    // an event: calendar, day, start and end (or all day)
    GridLayout {
        visible: dialog.target === "event"
        Layout.fillWidth: true
        columns: 3; columnSpacing: 12; rowSpacing: 6
        Text { textFormat: Text.PlainText; Layout.columnSpan: 3; text: app.t.st_calendar; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: eventCal; objectName: "sendCalendar"; Layout.columnSpan: 3; Layout.fillWidth: true; model: dialog.lists.event || []
                    displayText: dialog.lists.event === undefined ? app.t.st_loading : currentText }
        Text { textFormat: Text.PlainText; text: app.t.st_date; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        Text { textFormat: Text.PlainText; text: app.t.st_start; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        Text { textFormat: Text.PlainText; text: app.t.st_end + (!allDay.checked && dialog.minutes(endTime.currentValue) < dialog.minutes(startTime.currentValue) ? " · " + app.t.st_next_day : "")
               font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.text }
        OComboBox { id: eventDay; objectName: "sendDate"; Layout.fillWidth: true; model: dialog.days(dialog.extraDate, false) }
        OComboBox { id: startTime; objectName: "sendStart"; Layout.preferredWidth: 110; model: dialog.times(false); enabled: !allDay.checked
                    onActivated: endTime.select(dialog.clockOf(dialog.minutes(currentValue) + dialog.length)) }
        OComboBox { id: endTime; objectName: "sendEnd"; Layout.preferredWidth: 110; model: dialog.times(false); enabled: !allDay.checked
                    onActivated: { const d = dialog.minutes(currentValue) - dialog.minutes(startTime.currentValue); if (d !== 0) dialog.length = d > 0 ? d : d + 1440 } }
        OSwitch { id: allDay; Layout.columnSpan: 3; text: app.t.st_all_day }
        Text { textFormat: Text.PlainText; Layout.columnSpan: 3; visible: !allDay.checked && dialog.minutes(endTime.currentValue) === dialog.minutes(startTime.currentValue)
               text: app.t.st_end_before; font.pixelSize: 12; color: dialog.c.danger }
    }
    Text {
        textFormat: Text.PlainText
        objectName: "sendError"
        Layout.fillWidth: true
        visible: dialog.error !== ""
        text: dialog.error
        wrapMode: Text.WordWrap
        font.pixelSize: 13; color: dialog.c.danger
    }

    footer: [
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton {
            objectName: "sendCreate"
            kind: "primary"; iconName: "send"
            text: dialog.busy ? app.t.st_loading : app.t["st_create_" + dialog.target]
            enabled: dialog.ready
            onClicked: dialog.submit()
        }
    ]
}
