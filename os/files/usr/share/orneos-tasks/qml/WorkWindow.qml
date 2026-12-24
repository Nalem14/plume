// The time spent on a task, put right by hand: each stretch, its day, from when to when. d: {key, rows}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var r: d.rows || ({ rows: [], total: "" })
    title: app.words.wkEdit
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function put(what, i, value) { r = tasks.read("work", [d.key, r.rows, what, i, value]) }
    Say { visible: w.r.rows.length === 0; Layout.fillWidth: true; text: app.words.wkNone; color: theme.c.muted }
    Repeater {
        model: w.r.rows
        RowLayout {
            id: line
            required property var modelData
            required property int index
            Layout.fillWidth: true; spacing: 8
            Avatar { visible: !!line.modelData.who; who: line.modelData.who || ({}); size: 24 }
            OButton { height_: 36; Layout.fillWidth: true; Layout.maximumWidth: 190; text: line.modelData.dayName; iconName: "calendar"; iconSize: 16; onClicked: win.show("date", { title: app.words.wkEdit, day: line.modelData.day, time: "", clear: false, timed: false, noTime: true, past: true, then: day => w.put("day", line.index, day) }) }
            ClockField { value: line.modelData.from; onPicked: v => { if (v) w.put("from", line.index, v) } }
            Say { text: "–"; color: theme.c.muted }
            ClockField { visible: !!line.modelData.to; value: line.modelData.to; onPicked: v => { if (v) w.put("to", line.index, v) } }
            Say { visible: !line.modelData.to; Layout.preferredWidth: 84; horizontalAlignment: Text.AlignHCenter; text: app.words.wkRunning; font.weight: Font.DemiBold; color: theme.c.famOrganize }
            OTextField { visible: !!line.modelData.to; Layout.preferredWidth: 88; text: line.modelData.dur; Accessible.name: app.words.duration; onEditingFinished: if (text !== line.modelData.dur) { w.put("dur", line.index, text); text = Qt.binding(() => line.modelData.dur) } }
            IconBtn { iconName: "close"; tip: app.words.delete; onClicked: w.put("del", line.index, "") }
        }
    }
    OButton { kind: "quiet"; iconName: "plus"; text: app.words.wkAdd; onClicked: w.put("add", -1, "") }
    footer: [
        Say { Layout.fillWidth: true; text: w.r.total; font.weight: Font.DemiBold },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: app.words.save; onClicked: { w.close(); tasks.act("workSave", [w.d.key, w.r.rows]) } }
    ]
}
