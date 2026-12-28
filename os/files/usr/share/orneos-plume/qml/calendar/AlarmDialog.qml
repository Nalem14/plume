// A reminder of one's own: so long before or after the start or the end, or at a date; a notification, an e-mail, a sound.
import QtQuick
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

ODialog {
    id: dialog
    property bool allDay: false
    property date start: new Date()
    property var was: null              // the reminder changed, null: a new one
    property string how: "rel"
    property int count: 10
    property int unit: 1
    property int dir: -1
    property bool end_: false
    property int days: 0
    property string action: "DISPLAY"
    signal picked(var reminder, var was)
    function show(allDay_, start_, old) {
        allDay = allDay_; start = start_; was = old || null
        const o = old || { before: allDay_ ? -540 : 10, action: agenda.web.settings.alarmType || "DISPLAY" }, m = -(o.before || 0), abs = Math.abs(m)
        unit = abs && abs % 10080 === 0 ? 10080 : abs && abs % 1440 === 0 ? 1440 : abs && abs % 60 === 0 ? 60 : 1
        count = abs / unit; dir = m > 0 ? 1 : -1; end_ = !!o.end; how = o.at ? "at" : "rel"; action = o.action || "DISPLAY"
        days = allDay_ ? Math.max(0, -Math.floor(m / 1440)) : 0
        const t = o.at ? new Date(o.at) : D.addDays(start_, -1)
        date.value = t
        time.value = allDay_ && !o.at ? W.hm(((m % 1440) + 1440) % 1440) : o.at ? D.hm(t) : "9:00"
        open()
    }
    function make() {
        const o = { index: -1, action: action, before: 0, end: false, at: "" }
        const at = D.withTime(date.value, time.value)
        if (how === "at") o.at = D.isoLocal(at)
        else if (allDay) o.before = days * 1440 - D.minutes(at)
        else { o.before = -dir * count * unit; o.end = end_ }
        return o
    }
    title: W.t(was ? "changeIt" : "addReminder")
    width: Math.min(440, parent ? parent.width - 48 : 440)
    component Pick: OComboBox {
        id: box
        property var options: []
        property var now
        signal chosen(var value)
        Layout.fillWidth: true
        model: options.map(x => ({ value: x[0], text: x[1] }))
        currentIndex: Math.max(0, options.findIndex(x => x[0] === now))
        onActivated: index => chosen(options[index][0])
    }
    Pick { options: [["rel", W.t(dialog.allDay ? "daysBefore" : "aroundEvent")], ["at", W.t("onADate")]]; now: dialog.how; onChosen: v => dialog.how = v; Accessible.name: W.t("whenW") }
    RowLayout {
        visible: dialog.how === "at" || dialog.allDay
        Layout.fillWidth: true
        spacing: 8
        DateField { id: date; visible: dialog.how === "at"; Layout.fillWidth: true }
        Pick {
            visible: dialog.how !== "at"
            options: [0, 1, 2, 3, 5, 7, 14].concat([0, 1, 2, 3, 5, 7, 14].indexOf(dialog.days) < 0 ? [dialog.days] : []).map(x => [x, x === 0 ? W.t("sameDay") : x === 1 ? W.t("dayBefore") : W.t("nDaysBefore", { n: x })])
            now: dialog.days; onChosen: v => dialog.days = v; Accessible.name: W.t("day")
        }
        TimeField { id: time }
    }
    RowLayout {
        visible: dialog.how === "rel" && !dialog.allDay
        Layout.fillWidth: true
        spacing: 8
        Stepper { from: 0; to: 999; value: dialog.count; onEdited: v => dialog.count = v }
        Pick { options: [[1, W.t("uMinutes")], [60, W.t("uHours")], [1440, W.t("uDays")], [10080, W.t("uWeeks")]]; now: dialog.unit; onChosen: v => dialog.unit = v; Accessible.name: W.t("length") }
    }
    RowLayout {
        visible: dialog.how === "rel" && !dialog.allDay
        Layout.fillWidth: true
        spacing: 8
        Pick { options: [[-1, W.t("beforeW")], [1, W.t("afterW")]]; now: dialog.dir; onChosen: v => dialog.dir = v; Accessible.name: W.t("whenW") }
        Pick { options: [[false, W.t("theStart")], [true, W.t("theEnd")]]; now: dialog.end_; onChosen: v => dialog.end_ = v; Accessible.name: W.t("whenW") }
    }
    Pick { visible: !agenda.web.settings.alarmType; options: [["DISPLAY", W.t("byNotif")], ["EMAIL", W.t("byEmail")], ["AUDIO", W.t("bySound")]]; now: dialog.action; onChosen: v => dialog.action = v; Accessible.name: W.t("how") }
    Txt { Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.muted; text: { dialog.how; dialog.count; dialog.unit; dialog.dir; dialog.end_; dialog.days; dialog.action; time.value; date.value; return W.alarmText(dialog.make(), dialog.allDay) } }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { kind: "primary"; text: W.t("save"); onClicked: { time.commit(); dialog.picked(dialog.make(), dialog.was); dialog.close() } }
    ]
}
