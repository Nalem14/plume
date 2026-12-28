// A task (or a card of the Kanban) of the grid: its list, its due date, its note, then what can be done with it from here, as
// on the web (js/agenda.js, taskMenu).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

Popup {
    id: sheet
    property var occ: ({ title: "", listName: "", tags: [], note: "", start: "" })
    property string part: ""                // "", length, due
    readonly property var c: theme.c
    readonly property bool mine: !!occ.placeable || (!!occ.done && !occ.board)
    readonly property string day: String(occ.start).slice(0, 10)
    signal placed(var list)
    function show(o, item) {
        occ = o; part = ""
        const p = item ? item.mapToItem(parent, item.width / 2, Math.min(item.height, 40)) : Qt.point(parent.width / 2, parent.height / 3)
        x = Math.max(8, Math.min(parent.width - width - 8, p.x - width / 2)); y = p.y + 6
        open()
    }
    function put(minute, minutes, on) { close(); placed([{ uid: occ.uid, title: occ.title, day: on || day, minute: minute, minutes: minutes || 0 }]) }
    width: 290; padding: 6; margins: 8
    focus: true
    onPartChanged: if (visible) forceActiveFocus()       // the line just pressed is gone: Échap still belongs here
    background: Surface { radius: 12 }
    component Line: OMenuItem { width: sheet.width - 12 }
    contentItem: Column {
        spacing: 0
        Column {
            x: 10; width: parent.width - 20
            topPadding: 8; bottomPadding: 8
            spacing: 5
            Txt { width: parent.width; text: sheet.occ.title || plume.t.untitled; font.pixelSize: 16; font.weight: Font.Bold; maximumLineCount: 3; elide: Text.ElideRight }
            Txt {
                width: parent.width; font.pixelSize: 13; color: sheet.c.muted
                text: [sheet.occ.listName, sheet.occ.due ? W.t("dueOnD", { d: W.dayName(sheet.occ.due, true) }) : "", sheet.occ.percent && !sheet.occ.done ? sheet.occ.percent + " %" : ""].filter(x => x).join(", ")
            }
            Flow {
                visible: (sheet.occ.tags || []).length > 0
                width: parent.width; spacing: 4
                Repeater { model: sheet.occ.tags || []; Chip { required property string modelData; text: modelData; enabled: false } }
            }
            Txt { visible: !!sheet.occ.note; width: parent.width; text: sheet.occ.note || ""; font.pixelSize: 13; maximumLineCount: 5; elide: Text.ElideRight }
        }
        Rectangle { width: parent.width; height: 1; color: sheet.c.hairline }
        Column {
            visible: sheet.part === ""
            width: parent.width
            topPadding: 5
            Line { text: W.t(sheet.occ.board ? "openCard" : "openTask"); iconName: "openExternal"; onTriggered: { sheet.close(); agenda.openTask(sheet.occ.uid) } }
            Line { visible: !!sheet.occ.board; height: visible ? implicitHeight : 0; text: W.t("openBoard"); iconName: "kanban"; onTriggered: { sheet.close(); plume.openUrl(agenda.web.boardUrl(sheet.occ.board)) } }
            Line { visible: sheet.mine; height: visible ? implicitHeight : 0; text: W.t(sheet.occ.done ? "undoDone" : "finishIt"); iconName: "check"; onTriggered: { sheet.close(); agenda.tickTask(sheet.occ.uid) } }
            Line { visible: !!sheet.occ.placeable && !sheet.occ.allDay; height: visible ? implicitHeight : 0; text: W.t("keepTime"); iconName: "clock"; hint: W.dur(sheet.occ.minutes || 30); onTriggered: sheet.part = "length" }
            Line { visible: !!sheet.occ.placeable; height: visible ? implicitHeight : 0; text: W.t("dueOn"); iconName: "calendar"; onTriggered: sheet.part = "due" }
            Line { visible: !!sheet.occ.placeable && !sheet.occ.allDay; height: visible ? implicitHeight : 0; text: W.t("takeFromAgenda"); iconName: "close"; onTriggered: sheet.put(-2) }
        }
        Column {
            visible: sheet.part === "length"
            width: parent.width
            topPadding: 5
            Repeater {
                model: sheet.part === "length" ? [15, 30, 45, 60, 90, 120] : []
                Line { required property int modelData; text: W.dur(modelData); iconName: (sheet.occ.minutes || 30) === modelData ? "check" : ""; onTriggered: sheet.put(D.minutes(new Date(sheet.occ.start)), modelData) }
            }
        }
        Item {
            visible: sheet.part === "due"
            width: parent.width; height: visible ? month.implicitHeight + 16 : 0
            MiniMonth { id: month; x: 6; y: 8; width: parent.width - 12; weekBand: false; firstDay: agenda.web.prefs.first; selected: sheet.day ? W.date(sheet.day) : new Date(); onPicked: date => sheet.put(-1, 0, D.iso(date)) }
        }
    }
}
