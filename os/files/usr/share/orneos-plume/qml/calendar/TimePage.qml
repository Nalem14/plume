// Where the time goes: how much is spent in events, with whom, on what, against the stretch before.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

PageFrame {
    id: page
    property string span: "month"
    property string at: D.iso(new Date())
    readonly property var bounds: {
        const d = W.date(at), y = d.getFullYear(), m = d.getMonth()
        if (span === "week") { const a = D.addDays(d, -((d.getDay() - agenda.web.prefs.first + 7) % 7)); return [D.iso(a), D.iso(D.addDays(a, 6))] }
        if (span === "year") return [y + "-01-01", y + "-12-31"]
        const from = span === "quarter" ? Math.floor(m / 3) * 3 : m
        return [D.iso(new Date(y, from, 1)), D.iso(new Date(y, from + (span === "quarter" ? 3 : 1), 0))]
    }
    readonly property var r: { agenda.web.rev; return visible ? agenda.web.time(bounds[0], bounds[1]) : ({ sum: 0, cal: [], who: [], what: [], wk: [0, 0, 0, 0, 0, 0, 0] }) }
    signal opened(var occ)
    title: W.t("whereTime")
    sub: W.t("timeSub")
    wide: true
    function pc(v) { return r.sum ? Math.round(v / r.sum * 100) + W.NB + "%" : "" }
    function head() {
        const a = bounds[0]
        return span === "week" ? D.capitalize(W.days2(bounds[0], bounds[1])) : span === "year" ? a.slice(0, 4)
             : span === "quarter" ? W.t("quarterN", { n: Math.floor((+a.slice(5, 7) - 1) / 3) + 1, y: a.slice(0, 4) }) : W.month(a) + " " + a.slice(0, 4)
    }
    component Bar: Column {
        id: bar
        property string label
        property string note
        property real part
        property int minutes
        property color tone: page.c.action
        property var who: null
        property var open: null
        width: parent ? parent.width : 0
        spacing: 5
        RowLayout {
            width: parent.width
            spacing: 8
            Face { visible: bar.who !== null; name: bar.who ? bar.who.name : ""; email: bar.who ? bar.who.email : ""; size: 24 }
            Txt { Layout.fillWidth: true; wrapMode: Text.NoWrap; elide: Text.ElideRight; text: bar.label; font.weight: Font.Medium; font.underline: over.hovered && bar.open !== null
                  HoverHandler { id: over; enabled: bar.open !== null; cursorShape: Qt.PointingHandCursor }
                  TapHandler { enabled: bar.open !== null; onTapped: page.opened(bar.open) } }
            Txt { text: bar.note; font.pixelSize: 13; color: page.c.muted }
            Txt { text: W.dur(bar.minutes); font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium }
        }
        Rectangle { width: parent.width; height: 7; radius: 3.5; color: page.c.bg; Rectangle { width: Math.max(4, parent.width * bar.part); height: 7; radius: 3.5; color: bar.tone } }
    }
    component Kpi: Card {
        property alias big: bigWord.text
        property alias what: whatWord.text
        property alias more: moreWord.text
        Layout.fillWidth: true; Layout.preferredWidth: 100
        Layout.fillHeight: true
        spacing: 2
        Txt { id: bigWord; font.pixelSize: 28; font.weight: Font.ExtraBold; font.letterSpacing: -0.8 }
        Txt { id: whatWord; width: parent.width }
        Txt { id: moreWord; visible: text !== ""; width: parent.width; font.pixelSize: 13; color: page.c.muted }
    }
    component Head2: Txt { font.pixelSize: 16; font.weight: Font.ExtraBold; bottomPadding: 2 }

    Flow {
        width: parent.width
        spacing: 12
        Segments { options: ["week", "month", "quarter", "year"].map(s => [s, W.t("span_" + s)]); value: page.span; onPicked: s => page.span = s }
        Row {
            spacing: 4
            OButton { kind: "quiet"; iconName: "chevronLeft"; implicitWidth: 34; tip: W.t("prev"); onClicked: page.at = W.plus(page.bounds[0], -1) }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: page.head(); font.weight: Font.Bold; wrapMode: Text.NoWrap }
            OButton { kind: "quiet"; iconName: "chevronRight"; implicitWidth: 34; tip: W.t("next"); onClicked: page.at = W.plus(page.bounds[1], 1) }
        }
    }
    Nothing { visible: page.r.sum === 0; title: W.t("timeNothing"); text: W.t("timeNothingSub") }
    RowLayout {
        visible: page.r.sum > 0
        width: parent.width
        spacing: 14
        Kpi { big: W.dur(page.r.sum); what: W.n("inEventsN", page.r.n || 0); more: !page.r.before ? "" : page.r.delta === 0 ? W.t("sameAsBefore") : W.t(page.r.delta > 0 ? "moreThanBefore" : "lessThanBefore", { n: Math.abs(page.r.delta) }) }
        Kpi { big: page.pc(page.r.others || 0); what: W.t("withOthersW"); more: page.r.meet ? W.t("ofWhichVideo", { n: W.dur(page.r.meet) }) : "" }
        Kpi { big: W.dur(page.r.trips || page.r.evening || 0); what: W.t(page.r.trips ? "inTrips" : "afterEight"); more: page.r.full && page.r.full.d ? W.t("fullestDay", { d: W.dayName(page.r.full.d, true), n: W.dur(page.r.full.m) }) : "" }
    }
    GridLayout {
        visible: page.r.sum > 0
        width: parent.width
        columns: page.width < 820 ? 1 : 2
        columnSpacing: 14; rowSpacing: 14
        Column {
            Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.alignment: Qt.AlignTop
            spacing: 14
            Card { spacing: 12
                Head2 { text: W.t("byCal") }
                Repeater { model: page.r.cal; Bar { required property var modelData; label: modelData.name; minutes: modelData.m; part: modelData.m / page.r.cal[0].m; note: page.pc(modelData.m); tone: Colors.display(modelData.color, theme.dark) } } }
            Card { spacing: 12
                Head2 { text: W.t("byDayAvg") }
                Row {
                    id: week
                    readonly property real most: Math.max(1, ...page.r.wk)
                    width: parent.width
                    Repeater {
                        model: 7
                        Column {
                            id: wday
                            required property int index
                            readonly property int k: (index + agenda.web.prefs.first + 6) % 7      // wk begins on Monday
                            width: week.width / 7
                            spacing: 5
                            Item { width: parent.width; height: 110; Rectangle { anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom } width: Math.min(34, parent.width - 10); height: Math.max(3, 110 * page.r.wk[wday.k] / week.most); radius: 5; color: wday.k > 4 ? page.c.line : page.c.action } }
                            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: W.durShort(Math.round(page.r.wk[wday.k] / 15) * 15); font.family: "JetBrains Mono"; font.pixelSize: 11; color: page.c.muted }
                            Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: D.capitalize(W.loc().dayName((wday.k + 1) % 7, Locale.ShortFormat)); font.pixelSize: 13 }
                        }
                    }
                } }
        }
        Column {
            Layout.fillWidth: true; Layout.preferredWidth: 100; Layout.alignment: Qt.AlignTop
            spacing: 14
            Card { spacing: 12
                Head2 { text: W.t("byPerson") }
                Txt { visible: page.r.who.length === 0; width: parent.width; color: page.c.muted; text: W.t("onlyYou") }
                Repeater { model: page.r.who; Bar { required property var modelData; who: modelData; label: modelData.name; minutes: modelData.m; part: modelData.m / page.r.who[0].m; note: W.n("timesN", modelData.n) } } }
            Card { spacing: 12
                Head2 { text: W.t("byEvent") }
                Repeater { model: page.r.what; Bar { required property var modelData; label: modelData.name || W.t("untitled"); open: modelData; minutes: modelData.m; part: modelData.m / page.r.what[0].m; note: modelData.n > 1 ? W.n("timesN", modelData.n) : ""; tone: page.c.ok } } }
        }
    }
    Txt { visible: page.r.sum > 0; width: parent.width; font.pixelSize: 13; color: page.c.muted; text: W.t("timeNote") }
}
