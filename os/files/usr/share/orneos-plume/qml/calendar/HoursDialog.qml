// My hours: what the others see as free when they look for a time. Kept by the cloud, in the zone of this computer.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property var days: ({})
    property string bad
    readonly property bool busy: agenda.web.working.indexOf("hours") >= 0
    width: Math.min(560, parent ? parent.width - 48 : 560)
    tint: theme.c.famOrganize
    title: W.t("myHours")
    function show() {
        const d = agenda.web.hours.days || {}, out = {}, given = Object.keys(d).some(k => d[k].length)
        for (const [i, k] of ["MO", "TU", "WE", "TH", "FR", "SA", "SU"].entries())
            out[k] = given ? (d[k] || []).map(s => [s[0], s[1]]) : i < 5 ? [[540, 720], [840, 1080]] : []
        days = out; week.open = ""; bad = ""
        open()
    }
    Connections {
        target: agenda.web
        enabled: dialog.visible
        function onDone(what) { if (what === "hours") dialog.close() }
        function onFailed(what, sentence) { if (what === "hours") dialog.bad = sentence }
    }
    Txt { Layout.fillWidth: true; color: theme.c.muted; text: W.t("myHoursSub") }
    Flickable {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(week.implicitHeight, 420)
        contentHeight: week.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        DayHours { id: week; none: W.t("notWorking"); width: parent.width - 10; days: dialog.days; onEdited: d => { dialog.days = d; dialog.bad = "" } }
    }
    Txt { visible: dialog.bad !== ""; Layout.fillWidth: true; color: theme.c.danger; text: dialog.bad }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { kind: "primary"; enabled: !dialog.busy; text: W.t(dialog.busy ? "savingW" : "save"); onClicked: agenda.web.setHours(dialog.days) }
    ]
}
