// « Ajouter avec Ornis »: a photo (a poster, a timetable), a text or a voice; the events found, ticked and corrected before
// anything is written.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

ODialog {
    id: dialog
    property string way: "text"               // photo, text, voice
    property var items: null                  // null: nothing read yet
    property string shot                      // the picture shown
    property int job: 0
    property string step: ""                  // what Ornis is doing: a key of the words
    property int calendarId: 0
    readonly property var calendar: agenda.calendars.find(x => x.id === (calendarId || agenda.defaultCalendar)) || ({ id: 0, name: "", color: "#002FA7" })
    readonly property var kept: (items || []).filter(x => x.on)
    signal added(var list, int calendar)      // [{title, …, rrule}] as agenda.save wants them
    signal said(string text)
    width: Math.min(600, parent ? parent.width - 48 : 600)
    tint: theme.c.famOrganize
    title: W.t("addOrnis")

    function show(text) {
        items = null; shot = ""; stop(); calendarId = 0; way = "text"
        area.text = text || ""
        open()
        if (text) read()
        else area.textArea.forceActiveFocus()
    }
    function photo(path) {
        way = "photo"; items = null; shot = path.startsWith("/") ? "file://" + path : path
        stop(); step = "photoReading"
        job = agenda.web.photo(path)
    }
    function stop() { if (job) agenda.web.stop(job); job = 0; step = "" }
    function read() {
        if (!area.text.trim()) { area.textArea.forceActiveFocus(); return }
        stop(); items = null; step = "aiReading"
        job = agenda.web.extract(area.text)
    }
    function edit(i, x) { items = items.map((o, k) => k === i ? Object.assign({}, o, x) : o) }
    function there(x) { return agenda.occurrences(x.day, 1).some(o => (o.title || "").toLowerCase() === x.title.toLowerCase() && (x.start < 0 ? o.allDay : !o.allDay && D.minutes(new Date(o.start)) === x.start)) }
    function when(x) { return D.capitalize(W.dl(x.day)) + (x.to ? " – " + W.dl(x.to) : "") + ", " + (x.start < 0 ? W.t("allDay").toLowerCase() : x.end >= 0 ? W.span(x.start, x.end) : W.hm(x.start)) }
    function hit(x) {
        if (x.start < 0) return ""
        const a = W.date(x.day).getTime() / 1000 + x.start * 60, z = a + ((x.end >= 0 ? x.end : x.start + 60) - x.start) * 60
        const o = agenda.occurrences(x.day, 1).find(o => !o.allDay && !o.free && o.startTs < z && o.endTs > a)
        return o ? o.title || W.t("untitled") : ""
    }
    function add() {
        const out = kept.map(x => {
            const allDay = x.start < 0, iso = (day, m) => D.isoLocal(new Date(W.date(day).getTime() + m * 60000))
            return { title: x.title, location: x.place, notes: x.note, allDay: allDay, calendarId: calendar.id, rrule: x.repeat ? "FREQ=" + x.repeat.toUpperCase() : "",
                     start: allDay ? x.day : iso(x.day, x.start), end: allDay ? W.plus(x.to || x.day, 1) : iso(x.to || x.day, x.end >= 0 ? x.end : x.start + agenda.web.prefs.minutes),
                     alarms: agenda.web.alarms(calendar.id, allDay) }
        })
        const id = calendar.id
        close()
        added(out, id)
    }
    onClosed: { stop(); mic.cancel() }
    Connections {
        target: agenda.web
        function onOrnisSaid(number, answer) {
            if (!number || number !== dialog.job) return
            dialog.job = 0; dialog.step = ""
            if (answer.text !== undefined) {
                area.text = answer.text
                if (answer.text) dialog.read()
                else dialog.said(W.t("photoEmpty"))
            } else {
                const list = answer.list || []
                if (list.length) dialog.items = list.map(x => Object.assign({ on: !dialog.there(x), edit: false }, x))
                else dialog.said(W.t("aiNothing"))
            }
        }
        function onOrnisFailed(number, phrase) { if (number && number === dialog.job) { dialog.job = 0; dialog.step = ""; dialog.said(phrase) } }
    }
    FileDialog { id: file; nameFilters: [W.t("posterPhoto") + " (*.jpg *.jpeg *.png *.webp *.gif *.heic *.bmp)"]; onAccepted: dialog.photo(selectedFile.toString()) }

    Segments {
        Layout.fillWidth: true; stretch: true; implicitHeight: 38
        options: [["photo", W.t("posterPhoto")], ["text", W.t("aText")], ["voice", W.t("dictation")]]
        value: dialog.way
        onPicked: way => { dialog.stop(); dialog.items = null; dialog.way = way; if (way === "photo") file.open(); else if (way === "text") area.textArea.forceActiveFocus() }
    }
    OTextArea {
        id: area
        visible: dialog.way === "text" && dialog.items === null
        Layout.fillWidth: true; Layout.preferredHeight: 170
        placeholderText: W.t("aiPh"); Accessible.name: W.t("aiText")
        Keys.onPressed: event => {
            if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) { dialog.read(); event.accepted = true }
        }
    }
    AbstractButton {
        id: drop
        visible: dialog.way === "photo"
        Layout.fillWidth: true
        Layout.preferredHeight: dialog.shot ? (dialog.items ? 110 : 220) : 150
        hoverEnabled: true
        Accessible.name: W.t("choosePhoto")
        onClicked: file.open()
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle { radius: 10; color: drop.hovered ? theme.c.hover : theme.c.bg; border.width: drop.visualFocus || zone.containsDrag ? 2 : 1; border.color: zone.containsDrag ? theme.c.action : drop.visualFocus ? theme.c.saffron : theme.c.line }
        contentItem: Item {
            Image { visible: dialog.shot !== ""; anchors.fill: parent; anchors.margins: 6; source: dialog.shot; fillMode: Image.PreserveAspectFit; asynchronous: true; autoTransform: true; sourceSize.width: 900 }
            Column {
                visible: dialog.shot === ""
                anchors.centerIn: parent
                spacing: 8
                Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "camera"; size: 28; color: theme.c.muted }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; text: W.t("photoLead"); color: theme.c.muted }
            }
        }
        DropArea { id: zone; anchors.fill: parent; keys: ["text/uri-list"]; onDropped: e => { if (e.urls.length) { dialog.photo(e.urls[0].toString()); e.accept() } } }
    }
    Column {
        visible: dialog.way === "voice" && dialog.items === null
        Layout.fillWidth: true
        spacing: 12; topPadding: 20; bottomPadding: 20
        DictateButton {
            id: mic
            function cancel() { if (v && v.recording && mine) v.cancel(); mine = false }
            anchors.horizontalCenter: parent.horizontalCenter
            scale: 1.6
            onSaid: text => { area.text = text; if (text.trim()) dialog.read(); else dialog.said(W.t("voiceEmpty")) }
            onProblem: text => dialog.said(text)
        }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; color: theme.c.muted; text: mic.v && mic.v.recording ? W.t("voiceOn") : mic.v && mic.v.busy ? W.t("voiceReading") : mic.visible ? W.t("voiceLead") : W.t("micNo") }
    }
    RowLayout {
        visible: dialog.step !== ""
        Layout.fillWidth: true
        spacing: 10
        Icon { name: "ornis"; size: 18; color: theme.c.action; SequentialAnimation on opacity { running: dialog.step !== ""; loops: Animation.Infinite; NumberAnimation { to: 0.35; duration: 600 } NumberAnimation { to: 1; duration: 600 } } }
        Txt { Layout.fillWidth: true; text: dialog.step ? W.t(dialog.step) : ""; color: theme.c.muted }
    }
    RowLayout {
        visible: dialog.items !== null
        Layout.fillWidth: true
        Txt { Layout.fillWidth: true; text: W.n("foundN", (dialog.items || []).length); color: theme.c.muted }
        Chip {
            visible: agenda.calendars.filter(x => !x.readonly).length > 1
            iconName: "chevronDown"; text: dialog.calendar.name
            onClicked: calMenu.open()
            OMenu { id: calMenu; x: parent.width - width; y: parent.height + 6
                Repeater { model: agenda.calendars.filter(x => !x.readonly); OMenuItem { required property var modelData; dot: modelData.color; text: modelData.label; onTriggered: dialog.calendarId = modelData.id } } }
        }
    }
    ListView {
        id: found
        visible: dialog.items !== null
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, 340)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        model: dialog.items || []
        delegate: Item {
            id: row
            required property var modelData
            required property int index
            readonly property string hit: dialog.hit(modelData)
            readonly property bool there: dialog.there(modelData)
            width: ListView.view.width
            height: line.implicitHeight + 20
            Rectangle { visible: row.index > 0; width: parent.width; height: 1; color: theme.c.line }
            RowLayout {
                id: line
                y: 10; width: parent.width - 4
                spacing: 12
                AbstractButton {
                    id: tick
                    Layout.alignment: Qt.AlignTop
                    implicitWidth: 22; implicitHeight: 22
                    Accessible.role: Accessible.CheckBox; Accessible.checked: row.modelData.on; Accessible.name: row.modelData.title
                    onClicked: dialog.edit(row.index, { on: !row.modelData.on })
                    background: Rectangle { radius: 6; color: row.modelData.on ? theme.c.action : "transparent"; border.width: tick.visualFocus ? 2 : 1.5; border.color: tick.visualFocus ? theme.c.saffron : row.modelData.on ? theme.c.action : theme.c.faint; Icon { visible: row.modelData.on; anchors.centerIn: parent; name: "check"; size: 14; color: theme.c.actionText } }
                }
                Column {
                    visible: !row.modelData.edit
                    Layout.fillWidth: true
                    spacing: 2
                    Txt { width: parent.width; text: row.modelData.title; font.weight: Font.DemiBold }
                    Txt { width: parent.width; font.pixelSize: 13; color: theme.c.muted; text: dialog.when(row.modelData) + (row.modelData.repeat ? ", " + W.ruleText("FREQ=" + row.modelData.repeat.toUpperCase()) : "") + (row.modelData.place ? "\n" + row.modelData.place : "") }
                    Txt { width: parent.width; visible: text !== ""; font.pixelSize: 13; font.weight: Font.DemiBold; color: row.there ? theme.c.okInk : theme.c.saffronInk; text: row.there ? W.t("alreadyThere") : row.hit ? W.t("overlaps", { t: row.hit }) : "" }
                }
                Column {
                    visible: row.modelData.edit
                    Layout.fillWidth: true
                    spacing: 6
                    OTextField { id: titleField; width: parent.width; text: row.modelData.title; Accessible.name: W.t("title") }
                    Row {
                        spacing: 6
                        DateField { id: dayField; value: W.date(row.modelData.day) }
                        TimeField { id: fromField; width: 88; visible: row.modelData.start >= 0; value: row.modelData.start >= 0 ? stamp(row.modelData.start) : "09:00"; Accessible.name: W.t("startTime"); function stamp(m) { return String(Math.floor(m % 1440 / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0") } }
                        TimeField { id: toField; width: 88; visible: row.modelData.start >= 0; value: fromField.stamp(row.modelData.end >= 0 ? row.modelData.end : Math.max(0, row.modelData.start) + 60); Accessible.name: W.t("endTime") }
                    }
                    OTextField { id: placeField; width: parent.width; text: row.modelData.place; placeholderText: W.t("placePh"); Accessible.name: W.t("place") }
                }
                OButton {
                    Layout.alignment: Qt.AlignTop
                    kind: "quiet"; height_: 30; implicitWidth: 34; iconName: row.modelData.edit ? "check" : "draft"; tip: W.t("changeIt")
                    onClicked: {
                        if (!row.modelData.edit) { dialog.edit(row.index, { edit: true }); return }
                        const min = text => +text.split(":")[0] * 60 + +text.split(":")[1], timed = row.modelData.start >= 0, a = min(fromField.value), z = min(toField.value), day = D.iso(dayField.value)
                        dialog.edit(row.index, { edit: false, title: titleField.text.trim() || row.modelData.title, place: placeField.text.trim(), day: day, to: row.modelData.to > day ? row.modelData.to : "",
                                                 start: timed ? a : -1, end: timed ? (z > a ? z : z + 1440) : -1 })
                    }
                }
            }
        }
    }
    Txt { Layout.fillWidth: true; text: W.t("aiPrivate"); font.pixelSize: 13; color: theme.c.muted }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton {
            visible: dialog.items !== null || dialog.way !== "voice"
            kind: "primary"
            enabled: dialog.step === "" && (dialog.items === null || dialog.kept.length > 0)
            text: dialog.items ? W.n("addN", dialog.kept.length) : W.t(dialog.way === "photo" ? "choosePhoto" : "findEvents")
            onClicked: dialog.items ? dialog.add() : dialog.way === "photo" ? file.open() : dialog.read()
        }
    ]
}
