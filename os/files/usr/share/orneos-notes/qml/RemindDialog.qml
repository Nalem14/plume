// « Me le rappeler… », « Choisir une date… »: a day in a month, and a time. Also « Nouvelle tâche » and « Nouvel événement »
// (startNew): a title, a day (a task may have none: a second click takes it off), a time or the whole day.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    signal chosen(real at)
    signal dayChosen(string iso)
    signal made(string kind, string title, real at, bool allDay)
    property string kind: ""                       // "task" or "event" when it makes one
    property bool dayOnly: false                   // « Expiration »: a day, no time
    readonly property var c: theme.c
    property string about
    property string iso
    property string today
    property int year: 2026
    property int month: 1
    property var weeks: []
    width: Math.min(380, parent ? parent.width - 48 : 380)
    property string named
    title: kind === "task" ? app.t.new_task : kind === "event" ? app.t.new_event : dayOnly ? named : app.t.remind

    // line: what desk.lineAt says of a line; the date it says is proposed, else tomorrow at 9
    function start(line) {
        kind = ""
        const d = new Date(), said = line.at ? new Date(line.at * 1000) : null
        today = Qt.formatDate(d, "yyyy-MM-dd")
        d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0)
        const at = said && said > new Date() ? said : d
        if (line.allDay) at.setHours(9, 0, 0, 0)
        about = line.title || ""
        iso = Qt.formatDate(at, "yyyy-MM-dd")
        time.text = Qt.formatTime(at, "HH:mm")
        year = at.getFullYear(); month = at.getMonth() + 1
        weeks = desk.month(year, month)
        open()
    }
    function startNew(what, line) {
        const now_ = new Date(), said = line.at ? new Date(line.at * 1000) : null
        kind = what; about = ""
        name.text = line.title || ""
        today = Qt.formatDate(now_, "yyyy-MM-dd")
        const at = said && Qt.formatDate(said, "yyyy-MM-dd") >= today ? said : now_
        iso = said || what === "event" ? Qt.formatDate(at, "yyyy-MM-dd") : ""
        time.text = said && !line.allDay ? Qt.formatTime(said, "HH:mm") : ""
        year = at.getFullYear(); month = at.getMonth() + 1
        weeks = desk.month(year, month)
        open()
        name.forceActiveFocus(); name.selectAll()
    }
    function startDay(day, label) {
        kind = ""
        dayOnly = true; named = label; about = ""
        today = Qt.formatDate(new Date(Date.now() + 86400000), "yyyy-MM-dd")
        iso = day
        year = +day.slice(0, 4); month = +day.slice(5, 7)
        weeks = desk.month(year, month)
        open()
    }
    function shift(by) { let m = month + by; if (m < 1) { m = 12; year-- } if (m > 12) { m = 1; year++ } month = m; weeks = desk.month(year, month) }
    readonly property var clock: { const m = time.text.match(/^(\d{1,2}):(\d{2})$/); return m && +m[1] < 24 && +m[2] < 60 ? [+m[1], +m[2]] : null }
    readonly property bool wholeDay: kind !== "" && time.text.replace(/\D/g, "") === ""
    readonly property real at: iso && clock ? desk.moment(iso, clock[0], clock[1]) : iso && wholeDay ? desk.moment(iso, 0, 0) : 0
    readonly property bool ready: kind ? name.text.trim() !== "" && (iso !== "" || kind === "task") && (iso === "" || wholeDay || !!clock) : dayOnly ? iso >= today : at * 1000 > Date.now()
    function save() {
        if (kind && ready) { dialog.made(kind, name.text.trim(), at, wholeDay); close(); return }
        if (kind) { (name.text.trim() === "" ? name : time).forceActiveFocus(); return }
        if (!ready) { time.forceActiveFocus(); return } if (dayOnly) dialog.dayChosen(iso); else dialog.chosen(at); close()
    }

    OTextField { id: name; objectName: "newName"; visible: dialog.kind !== ""; Layout.fillWidth: true; placeholderText: app.t.title; Accessible.name: app.t.title; onAccepted: dialog.save() }

    Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: text !== ""; text: dialog.about; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.muted }
    RowLayout {
        Layout.fillWidth: true
        spacing: 0
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.leftMargin: 6; text: desk.monthName(dialog.year, dialog.month); font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Bold; color: dialog.c.text }
        OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronLeft"; tip: app.t.month_before; enabled: Qt.formatDate(new Date(dialog.year, dialog.month - 1, 1), "yyyy-MM-dd") > dialog.today; onClicked: dialog.shift(-1) }
        OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronRight"; tip: app.t.month_after; onClicked: dialog.shift(1) }
    }
    Grid {
        id: grid
        Layout.fillWidth: true
        columns: 7
        readonly property real side: width / 7
        Repeater {
            model: app.t.weekdays.split(",")
            Text { required property string modelData; textFormat: Text.PlainText; width: grid.side; height: 24; text: modelData[0].toUpperCase(); horizontalAlignment: Text.AlignHCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium; color: dialog.c.muted }
        }
        Repeater {
            model: dialog.weeks
            AbstractButton {
                id: day
                required property var modelData
                readonly property bool on: modelData.iso === dialog.iso
                width: grid.side; height: 36
                enabled: modelData.iso >= dialog.today
                hoverEnabled: true
                Accessible.name: desk.dayTitle(modelData.iso)
                onClicked: dialog.iso = dialog.kind === "task" && on ? "" : modelData.iso
                onDoubleClicked: { dialog.iso = modelData.iso; dialog.save() }
                background: Rectangle {
                    anchors.fill: parent; anchors.margins: 1
                    radius: 8
                    color: day.on ? dialog.c.action : day.hovered ? dialog.c.hover : "transparent"
                    border.width: day.visualFocus ? 2 : day.modelData.today && !day.on ? 1.5 : 0
                    border.color: day.visualFocus ? dialog.c.saffron : dialog.c.action
                }
                contentItem: Text { textFormat: Text.PlainText; text: day.modelData.day; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: day.on ? Font.Bold : Font.Normal; color: day.on ? dialog.c.actionText : !day.enabled || day.modelData.other ? dialog.c.faint : dialog.c.text; opacity: day.enabled ? 1 : 0.55 }
            }
        }
    }
    RowLayout {
        visible: !dialog.dayOnly
        Layout.fillWidth: true
        spacing: 10
        Text { textFormat: Text.PlainText; Layout.leftMargin: 6; text: app.t.remind_time; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
        TextField {
            id: time
            implicitWidth: 86; implicitHeight: 38
            inputMask: "99:99"
            horizontalAlignment: Text.AlignHCenter
            font.family: "Schibsted Grotesk"; font.pixelSize: 15
            color: dialog.c.text
            enabled: dialog.iso !== ""
            opacity: enabled ? 1 : 0.5
            Accessible.name: app.t.remind_time
            background: Rectangle { radius: 6; color: dialog.c.field; border.width: 1; border.color: time.activeFocus ? dialog.c.action : dialog.c.line }
            onAccepted: dialog.save()
        }
        Text { Layout.fillWidth: true; textFormat: Text.PlainText; visible: dialog.kind !== ""; text: dialog.iso === "" ? app.t.no_day : dialog.wholeDay ? app.t.whole_day : ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted }
        Item { visible: dialog.kind === ""; Layout.fillWidth: true }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { kind: "primary"; iconName: dialog.kind === "task" ? "checklist" : dialog.dayOnly || dialog.kind ? "calendar" : "bell"; text: dialog.kind ? app.t.add : app.t.apply; enabled: dialog.ready; onClicked: dialog.save() }
    ]
}
