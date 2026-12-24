// How a task comes back: ready-made rules, or every detail; what it means is said in words, with its next dates. d: {key, f}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var f: d.f || ({})
    readonly property var r: tasks.read("repeat", [d.key, f])
    readonly property bool big: f.freq === "MONTHLY" || f.freq === "YEARLY"
    title: app.words.repeat
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function put(o) { f = Object.assign({}, f, o, { dirty: true }) }
    function flip(a, v) { return a.indexOf(v) >= 0 ? a.length > 1 ? a.filter(x => x !== v) : a : a.concat([v]) }
    Flow {
        Layout.fillWidth: true; spacing: 6
        Repeater { model: w.r.quick; Pick { required property var modelData; text: modelData.text; on: modelData.on; onClicked: w.f = tasks.read("quickRule", [w.d.key, modelData.rule]) } }
    }
    Field {
        label: app.words.every
        NumberField { value: w.f.k; most: 99; enabled: w.f.freq !== ""; Accessible.name: app.words.every; onPicked: n => w.put({ k: n }) }
        Of { k: "freq"; implicitWidth: 130; model: w.r.freqs; onActivated: w.put({ freq: currentValue, odd: false }) }
    }
    Field {
        visible: w.f.freq === "WEEKLY"; label: app.words.theDays
        Flow {
            Layout.preferredWidth: Math.min(340, w.width - 190); spacing: 5
            Repeater { model: w.r.days; Pick { required property var modelData; text: modelData.text; tip: modelData.tip; implicitWidth: 43; on: (w.f.days.length ? w.f.days : [w.r.code]).indexOf(modelData.d) >= 0; onClicked: w.put({ days: w.flip(w.f.days.length ? w.f.days : [w.r.code], modelData.d) }) } }
        }
    }
    Say { visible: w.f.freq === "YEARLY"; text: app.words.theMonths; font.weight: Font.Medium }
    Flow {
        id: months
        visible: w.f.freq === "YEARLY"
        Layout.fillWidth: true; spacing: 5
        Repeater { model: w.r.months; Pick { required property var modelData; width: Math.max(20, Math.floor((months.width - 25) / 6)); text: modelData.text; tip: modelData.tip; on: w.f.mo.indexOf(modelData.m) >= 0; onClicked: w.put({ mo: w.flip(w.f.mo, modelData.m), odd: false }) } }
    }
    Field { visible: w.big; label: app.words.theDay; Of { k: "mode"; implicitWidth: 220; model: w.r.modes; onActivated: w.put({ mode: currentValue, odd: false }) } }
    Field {
        visible: w.big && w.f.mode === "nth"; label: app.words.byRankOn
        Of { k: "p"; implicitWidth: 130; model: w.r.ranks; onActivated: w.put({ p: currentValue, odd: false }) }
        Of { k: "on"; implicitWidth: 150; model: w.r.ons; onActivated: w.put({ on: currentValue, odd: false }) }
    }
    Flow {
        id: dates
        visible: w.big && w.f.mode === "day"
        Layout.fillWidth: true; spacing: 5
        readonly property real cell: Math.max(20, Math.floor((width - 30) / 7))
        Repeater { model: 31; Pick { required property int index; width: dates.cell; text: String(index + 1); on: w.f.md.indexOf(index + 1) >= 0; onClicked: w.put({ md: w.flip(w.f.md, index + 1), odd: false }) } }
        Pick { width: dates.cell * 2 + 5; text: w.r.last; on: w.f.md.indexOf(-1) >= 0; onClicked: w.put({ md: w.flip(w.f.md, -1), odd: false }) }
    }
    Field {
        visible: w.f.freq !== ""; label: app.words.ends
        Of { k: "end"; implicitWidth: 150; model: w.r.ends; onActivated: w.put({ end: currentValue }) }
        OButton { visible: w.f.end === "until"; height_: 38; iconName: "calendar"; text: w.f.until ? new Date(w.f.until + "T12:00").toLocaleDateString(Qt.locale(app.lang), Locale.ShortFormat) : ""; onClicked: win.show("date", { title: app.words.onADate, day: w.f.until, time: "", clear: false, timed: false, noTime: true, then: day => w.put({ until: day < w.r.base ? w.r.base : day }) }) }
        NumberField { visible: w.f.end === "count"; value: w.f.count; Accessible.name: app.words.afterTimes; onPicked: n => w.put({ count: n }) }
    }
    Rectangle {
        Layout.fillWidth: true; Layout.preferredHeight: says.height + 24
        radius: 8; color: w.r.rule ? theme.c.saffronTint : theme.c.bg
        Column {
            id: says
            x: 14; y: 12; width: parent.width - 28; spacing: 3
            Say { visible: text !== ""; width: parent.width; text: w.r.says; font.weight: Font.DemiBold; wrapMode: Text.Wrap }
            Say { width: parent.width; text: w.r.next; wrapMode: Text.Wrap; font.pixelSize: 13; color: theme.c.muted }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: app.words.save; onClicked: { const x = w.f; w.close(); tasks.act("repeat", [w.d.key, x]) } }
    ]
    component Of: OComboBox { property string k; readonly property var now: w.f[k]; onNowChanged: select(now); Component.onCompleted: select(now) }
}
