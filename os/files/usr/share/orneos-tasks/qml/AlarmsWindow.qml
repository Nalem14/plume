// The reminders of a task: those it has, ready-made ones, a moment, or any delay. d: {key}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var a: tasks.read("alarms", [d.key])
    property var own: null                         // {k, u, s, r, h}
    readonly property bool whole: !!own && a.whole[own.r] && own.u >= 1440
    title: app.words.reminders
    width: Math.min(540, parent ? parent.width - 32 : 540)
    function again() { a = tasks.read("alarms", [d.key]) }
    function put(k, v) { own = Object.assign({}, own, { [k]: v }) }
    function add() {
        const day = whole ? Number(own.h.slice(0, 2)) * 60 + Number(own.h.slice(3, 5)) : 0
        tasks.act("addAlarm", [d.key, { rel: own.r, min: own.s * own.k * own.u + day }]); own = null
    }
    Connections { target: tasks; function onCardChanged() { w.again() } function onPageChanged() { w.again() } }
    Say { visible: w.a.none !== ""; Layout.fillWidth: true; text: w.a.none; wrapMode: Text.Wrap; color: theme.c.muted }
    Repeater {
        model: w.a.rows
        RowLayout {
            id: line
            required property var modelData
            required property int index
            Layout.fillWidth: true; spacing: 11
            Icon { name: line.modelData.place ? "location" : "bell"; size: 18; color: theme.c.muted }
            Column { Layout.fillWidth: true; Say { width: parent.width; text: line.modelData.text; font.weight: Font.Medium; wrapMode: Text.Wrap } Say { width: parent.width; visible: text !== ""; text: line.modelData.again; font.pixelSize: 13; color: theme.c.muted } }
            OComboBox { visible: !line.modelData.place; implicitWidth: 142; implicitHeight: 34; model: w.a.actions; Accessible.name: app.words.howRemind; Component.onCompleted: select(line.modelData.action); onActivated: tasks.act("alarmHow", [w.d.key, line.index, currentValue]) }
            IconBtn { iconName: "close"; tip: app.words.delete; onClicked: tasks.act("offAlarm", [w.d.key, line.index]) }
        }
    }
    Say { Layout.topMargin: 6; text: app.words.addAlarm; font.weight: Font.DemiBold; font.pixelSize: 13; color: theme.c.muted }
    Flow {
        Layout.fillWidth: true; spacing: 6
        Repeater { model: w.a.choices; Pick { required property var modelData; text: modelData.text; onClicked: tasks.act("addAlarm", [w.d.key, modelData.alarm]) } }
        Pick { text: app.words.atMoment; onClicked: tasks.act("askAlarmAt", [w.d.key]) }
        Pick { visible: w.a.dated; text: app.words.custom; on: !!w.own; onClicked: w.own = w.own ? null : { k: w.a.whole[w.a.rel] ? 1 : 15, u: w.a.whole[w.a.rel] ? 1440 : 1, s: -1, r: w.a.rel, h: "09:00" } }
    }
    Rectangle {
        visible: !!w.own
        Layout.fillWidth: true; Layout.preferredHeight: ownRow.height + 20
        radius: 8; color: theme.c.bg; border.width: 1; border.color: theme.c.line
        Flow {
            id: ownRow
            x: 10; y: 10; width: parent.width - 20; spacing: 8
            NumberField { value: w.own ? w.own.k : 1; most: 400; Accessible.name: app.words.howMany; onPicked: n => w.put("k", n) }
            Own { k: "u"; implicitWidth: 118; model: [{ value: 1, text: app.words.minutes }, { value: 60, text: app.words.hours }, { value: 1440, text: app.words.days }, { value: 10080, text: app.words.weeks }] }
            Own { k: "s"; implicitWidth: 104; model: [{ value: -1, text: app.words.beforeW }, { value: 1, text: app.words.afterW }] }
            Own { k: "r"; visible: w.a.both; implicitWidth: 138; model: [{ value: "END", text: app.words.theDue }, { value: "START", text: app.words.theStart }] }
            ClockField { visible: w.whole; value: w.own ? w.own.h : "09:00"; Accessible.name: app.words.atTime; onPicked: v => w.put("h", v || "09:00") }
            OButton { kind: "primary"; height_: 38; text: app.words.add; onClicked: w.add() }
        }
    }
    footer: [ Item { Layout.fillWidth: true }, OButton { kind: "primary"; text: app.words.done; onClicked: w.close() } ]
    component Own: OComboBox { property string k; readonly property var now: w.own ? w.own[k] : null; onNowChanged: if (now !== null) select(now); Component.onCompleted: if (now !== null) select(now); onActivated: w.put(k, currentValue) }
}
