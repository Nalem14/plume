// The open hours of a week, day by day: a strip that shows them, unfolded to change them. Used by a booking page and by my
// own hours (Réglages). days: {MO: [[540, 720]]}, minutes of the day.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

Column {
    id: hours
    readonly property var c: theme.c
    property var days: ({})
    property string open: ""
    property string none: W.t("closedW")      // a day without hours
    readonly property var keys_: ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
    signal edited(var days)
    function along(m) { return (Math.max(360, Math.min(1320, m)) - 360) / 960 }
    function name(i) { return W.wd((i + 1) % 7) }
    function put(day, spans) {
        const out = Object.assign({}, days), merged = []
        for (const s of spans.slice().sort((a, b) => a[0] - b[0])) {
            const last = merged[merged.length - 1]
            if (last && s[0] < last[1]) last[1] = Math.max(last[1], s[1])
            else merged.push(s.slice())
        }
        out[day] = merged
        edited(out)
    }
    function add(day) {
        const l = days[day] || [], last = l[l.length - 1], a = last ? last[1] + 60 : 540
        open = day
        if (a < 1380) put(day, l.concat([[a, Math.min(1440, a + (last ? 120 : 180))]]))
    }
    function change(day, i, j, text) {
        const l = (days[day] || []).map(s => s.slice()), p = text.split(":"), m = +p[0] * 60 + +p[1]
        if (!l[i] || l[i][j] % 1440 === m) return
        l[i][j] = j && m === 0 ? 1440 : m
        if (l[i][1] <= l[i][0]) l[i][1 - j] = j ? Math.max(0, m - 60) : Math.min(1440, m + 60)
        put(day, l)
    }
    spacing: 0
    Item {
        width: parent.width; height: 18
        Repeater { model: 5; Text { required property int index; textFormat: Text.PlainText; x: 96 + (parent.width - 96 - 40 - width) * index / 4; text: 6 + index * 4 + " h"; font.family: "JetBrains Mono"; font.pixelSize: 11; color: hours.c.muted } }
    }
    Repeater {
        model: hours.keys_
        Column {
            id: day
            required property string modelData
            required property int index
            readonly property var spans: hours.days[modelData] || []
            readonly property bool on: hours.open === modelData
            width: hours.width
            Item {
                width: parent.width; height: 40
                AbstractButton {
                    id: strip
                    width: parent.width - 40; height: 40
                    hoverEnabled: true
                    Accessible.name: hours.name(day.index) + ", " + (day.spans.length ? day.spans.map(s => W.span(s[0], s[1])).join(", ") : hours.none)
                    onClicked: hours.open = day.on ? "" : day.modelData
                    background: Rectangle { radius: 6; color: "transparent"; border.width: strip.visualFocus ? 2 : 0; border.color: hours.c.saffron }
                    contentItem: Item {
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: hours.name(day.index); font.capitalization: Font.Capitalize; font.weight: day.on ? Font.Bold : Font.Medium }
                        Rectangle {
                            id: bar
                            x: 96; width: parent.width - 96; height: 22; anchors.verticalCenter: parent.verticalCenter
                            radius: 5; color: strip.hovered ? hours.c.hover : hours.c.bg
                            Txt { visible: day.spans.length === 0; anchors.centerIn: parent; text: hours.none; font.pixelSize: 12; color: hours.c.muted }
                            Repeater { model: day.spans; Rectangle { required property var modelData; x: hours.along(modelData[0]) * bar.width; width: (hours.along(modelData[1]) - hours.along(modelData[0])) * bar.width; height: bar.height; radius: 5; color: hours.c.action; opacity: 0.85 } }
                        }
                    }
                }
                OButton { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 30; implicitWidth: 32; tip: W.t("addSpan"); Accessible.name: W.t("addSpanOn", { d: hours.name(day.index) }); onClicked: hours.add(day.modelData) }
            }
            Column {
                visible: day.on
                x: 96; width: parent.width - 96
                spacing: 8
                topPadding: 4; bottomPadding: 12
                Repeater {
                    model: day.on ? day.spans : []
                    Row {
                        id: span
                        required property var modelData
                        required property int index
                        spacing: 8
                        function stamp(m) { return String(Math.floor(m % 1440 / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0") }
                        TimeField { width: 96; value: span.stamp(span.modelData[0]); Accessible.name: W.t("startTime"); onValueChanged: hours.change(day.modelData, span.index, 0, value) }
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: "–" }
                        TimeField { width: 96; value: span.stamp(span.modelData[1]); Accessible.name: W.t("endTime"); onValueChanged: hours.change(day.modelData, span.index, 1, value) }
                        OButton { kind: "quiet"; iconName: "close"; iconSize: 13; implicitWidth: 34; tip: W.t("remove"); onClicked: hours.put(day.modelData, day.spans.filter((s, k) => k !== span.index)) }
                    }
                }
                Row {
                    spacing: 8
                    OButton { iconName: "plus"; iconSize: 14; height_: 32; text: W.t("addSpan"); onClicked: hours.add(day.modelData) }
                    OButton { height_: 32; text: W.t("sameWeekdays"); onClicked: { const l = day.spans, out = Object.assign({}, hours.days); for (const k of hours.keys_.slice(0, 5)) out[k] = l.map(s => s.slice()); hours.edited(out) } }
                }
            }
        }
    }
}
