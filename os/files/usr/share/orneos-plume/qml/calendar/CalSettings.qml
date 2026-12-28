// The settings of a calendar, each one kept as soon as it changes: name, colour, whether it takes time, its reminders.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property int calendarId: 0
    readonly property var cal: agenda.calendars.find(x => x.id === calendarId) || ({ id: 0, name: "", color: "#002FA7", readonly: true, shared: true, followed: false, behalf: "", ownerName: "" })
    readonly property var web: { agenda.web.rev; return calendarId ? agenda.web.calendar(calendarId) : ({}) }
    readonly property bool mine: !cal.shared && !cal.followed
    width: Math.min(520, parent ? parent.width - 48 : 520)
    tint: theme.c.famOrganize
    title: W.t("calSettings")
    function show(c) { calendarId = c.id; name.text = c.name; agenda.web.again("cals"); open() }
    function rename() { const v = name.text.trim(); if (v && v !== cal.name) agenda.renameCalendar(calendarId, v) }
    onAboutToHide: rename()
    /** The reminders to choose from, in seconds, with the one kept if it is another */
    function alarms(day, now) {
        const list = (day ? [540, -420, -900, -2340, -9540] : [0, -5, -10, -15, -30, -60, -120, -1440]).slice()
        const m = now === null || now === undefined || now === "" ? null : Math.round(now / 60)
        if (m !== null && list.indexOf(m) < 0) list.push(m)
        return [{ text: W.t("asAccount"), value: "" }].concat(list.map(x => { const s = W.alarmText(String(-x), day); return { text: s.charAt(0).toUpperCase() + s.slice(1), value: String(x * 60) } }))
    }

    OTextField { id: name; Layout.fillWidth: true; enabled: dialog.cal.behalf === ""; maximumLength: 100; Accessible.name: W.t("name"); onEditingFinished: dialog.rename() }
    Swatches { visible: dialog.cal.behalf === ""; Layout.fillWidth: true; value: dialog.cal.color; onPicked: color => agenda.recolorCalendar(dialog.calendarId, color) }
    Column {
        Layout.fillWidth: true
        SetRow {
            visible: !dialog.cal.followed && dialog.cal.behalf === ""
            ruled: false
            label: W.t("notInFree"); sub: W.t("notInFreeSub")
            OSwitch { checked: !!dialog.web.free; Accessible.name: W.t("notInFree"); onToggled: agenda.web.setCalendar(dialog.calendarId, "free", checked) }
        }
        SetRow {
            label: W.t("quietCal"); sub: W.t("quietCalSub")
            OSwitch { checked: !!dialog.web.quiet; Accessible.name: W.t("quietCal"); onToggled: agenda.web.setCalendar(dialog.calendarId, "quiet", checked) }
        }
        component Pick: OComboBox {
            property bool day
            readonly property var now: dialog.web[day ? "alarmDay" : "alarm"]
            implicitWidth: 230
            model: dialog.alarms(day, now)
            currentIndex: Math.max(0, model.findIndex(x => x.value === (now === null || now === undefined ? "" : String(now))))
            onActivated: i => agenda.web.setCalendar(dialog.calendarId, day ? "alarmDay" : "alarm", model[i].value === "" ? null : parseInt(model[i].value))
        }
        SetRow { visible: dialog.mine; label: W.t("reminderPart"); Pick { Accessible.name: W.t("reminderPart") } }
        SetRow { visible: dialog.mine; label: W.t("reminderDay"); Pick { day: true; Accessible.name: W.t("reminderDay") } }
    }
    Txt {
        visible: text !== ""
        Layout.fillWidth: true
        font.pixelSize: 13; color: theme.c.muted
        wrapMode: Text.WrapAnywhere
        text: dialog.cal.followed && dialog.web.source ? W.t("followsLink") + "\n" + dialog.web.source
              : dialog.cal.shared && !dialog.cal.behalf && dialog.cal.ownerName ? W.t("ownedBy", { n: dialog.cal.ownerName }) + ". " + W.t(dialog.cal.readonly ? "canReadIt" : "canEditIt") : ""
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: W.t("done"); onClicked: dialog.close() }
    ]
}
