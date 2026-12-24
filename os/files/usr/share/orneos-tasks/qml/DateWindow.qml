// A date, and its hour: said in words, near days, a month. d: {title, day, time, clear, timed, past, noTime, do}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property string day: d.day || win.today()
    property string time: d.time || (d.timed && !d.clear ? ("0" + Math.min(23, new Date().getHours() + 1)).slice(-2) + ":00" : "")
    title: d.title || app.words.pickDate
    width: Math.min(400, parent ? parent.width - 32 : 400)
    function ok(day_, time_) { clock.keep(); const at = day_ === undefined ? time : time_; const on = day_ === undefined ? day : day_; close(); if (d.then) d.then(on, at); else tasks.act(d.do[0], d.do[1].concat([on, at])) }
    onOpened: d.past ? grid.forceActiveFocus() : said.forceActiveFocus()
    OTextField {
        id: said
        visible: !w.d.past
        Layout.fillWidth: true
        iconName: "calendar"
        placeholderText: app.words.datePh
        Accessible.name: placeholderText
        onTextEdited: { const x = tasks.read("when", [text]); if (x.day) { w.day = x.day; if (x.time && !w.d.noTime) w.time = x.time } }
        onAccepted: w.ok()
    }
    Flow {
        visible: !w.d.past
        Layout.fillWidth: true; spacing: 6
        Repeater { model: grid.m.quick; Pick { required property var modelData; text: modelData.text; on: w.day === modelData.day; onClicked: w.day = modelData.day } }
    }
    MonthGrid { id: grid; Layout.fillWidth: true; day: w.day; onPicked: v => w.day = v; onChosen: w.ok() }
    RowLayout {
        visible: !w.d.noTime
        Layout.fillWidth: true; spacing: 10
        Icon { name: "clock"; size: 18; color: theme.c.muted }
        Say { text: app.words.time }
        ClockField { id: clock; value: w.time; onPicked: v => w.time = v; onAccepted: { keep(); w.ok() } }
        Say { visible: w.time === ""; Layout.fillWidth: true; text: app.words.wholeDay; color: theme.c.muted }
        OButton { visible: w.time !== ""; kind: "quiet"; height_: 32; text: app.words.noTime; onClicked: w.time = "" }
        Item { Layout.fillWidth: true }
    }
    footer: [
        OButton { text: w.d.clear ? app.words.noDate : app.words.cancel; onClicked: w.d.clear ? w.ok("", "") : w.close() },
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.words.choose; onClicked: w.ok() }
    ]
}
