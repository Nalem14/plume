// Days away: from when to when, a word for the others, a longer message; the meetings that fall in it are said.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

ODialog {
    id: dialog
    property bool there: false               // an absence is already kept: it can be taken away
    property string bad
    readonly property bool busy: agenda.web.working.indexOf("absence") >= 0
    // what falls in it: events of mine with others, at an hour
    readonly property var hit: {
        if (!visible) return []
        agenda.revision
        const a = D.iso(from.value), n = W.gap(a, D.iso(to.value)) + 1
        return n < 1 ? [] : agenda.occurrences(a, Math.min(n, 370)).filter(o => !o.allDay && !o.task && !o.behalf && o.others > 0 && o.myStatus !== "DECLINED")
    }
    width: Math.min(520, parent ? parent.width - 48 : 520)
    guard: true
    tint: theme.c.famOrganize
    title: W.t("awayTitle")
    function state() { return JSON.stringify([D.iso(from.value), D.iso(to.value), word.text, long_.text]) }
    function show(a) {
        there = !!a; bad = ""
        from.value = a ? W.date(a.firstDay) : new Date()
        to.value = a ? W.date(a.lastDay) : D.addDays(new Date(), 6)
        word.text = a ? a.status || "" : ""; long_.text = a ? a.message || "" : ""
        open()
    }
    Connections {
        target: agenda.web
        enabled: dialog.visible
        function onDone(what) { if (what === "absence") dialog.close() }
        function onFailed(what, sentence) { if (what === "absence") dialog.bad = sentence }
    }
    Txt { Layout.fillWidth: true; color: theme.c.muted; text: W.t("awaySub") }
    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 4
            Txt { text: W.t("from"); font.pixelSize: 13; color: theme.c.muted }
            DateField { id: from; Layout.fillWidth: true; onValueChanged: if (to.value < value) to.value = value } }
        ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 4
            Txt { text: W.t("toIncl"); font.pixelSize: 13; color: theme.c.muted }
            DateField { id: to; Layout.fillWidth: true; onValueChanged: if (value < from.value) from.value = value } }
    }
    ColumnLayout { Layout.fillWidth: true; spacing: 4
        Txt { text: W.t("awayShort"); font.pixelSize: 13; color: theme.c.muted }
        OTextField { id: word; objectName: "awayWord"; Layout.fillWidth: true; maximumLength: 100; placeholderText: W.t("awayShortPh"); Accessible.name: W.t("awayShort") } }
    ColumnLayout { Layout.fillWidth: true; spacing: 4
        Txt { text: W.t("awayLong"); font.pixelSize: 13; color: theme.c.muted }
        OTextArea { id: long_; Layout.fillWidth: true; Layout.preferredHeight: 92; placeholderText: W.t("awayLongPh"); Accessible.name: W.t("awayLong") } }
    Column {
        visible: dialog.hit.length > 0
        Layout.fillWidth: true
        spacing: 4
        Txt { width: parent.width; font.weight: Font.DemiBold; color: theme.c.saffronInk; text: W.n("awayMeet", dialog.hit.length) }
        Repeater {
            model: dialog.hit.slice(0, 5)
            Txt { required property var modelData; width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 13; text: (modelData.title || W.t("untitled")) + " · " + W.whenOf(modelData, true); color: theme.c.muted }
        }
    }
    Txt { visible: dialog.bad !== ""; Layout.fillWidth: true; color: theme.c.danger; text: dialog.bad }
    footer: [
        OButton { visible: dialog.there; danger: true; kind: "quiet"; enabled: !dialog.busy; text: W.t("awayStop"); onClicked: agenda.web.setAbsence(null) },
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { kind: "primary"; enabled: !dialog.busy; text: W.t(dialog.busy ? "savingW" : "save")
                  onClicked: agenda.web.setAbsence({ from: D.iso(from.value), to: D.iso(to.value), status: word.text, message: long_.text }) }
    ]
}
