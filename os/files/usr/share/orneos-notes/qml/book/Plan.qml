// The plan: the scenes as cards under their chapter, the same in a grid where each line says what is wanted, what stands in the way and how it ends, and the threads across the
// chapters. All of it is on the card of each scene: written here or beside the text, it is the same thing.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Item {
    id: plan
    readonly property var c: theme.c
    readonly property bool ro: !!books.head.readonly
    property string cur: ""
    readonly property string how: books.view.plan || "cards"
    readonly property bool narrow: width < 900
    function begin(a) { cur = a.key || books.day.last || ""; if (a.key && width > 1000) beside.show(a.key) }
    function show(key, o) { cur = key; beside.show(key, o && o.focus) }
    function pick(key, name) { cur = key; beside.show(key, name) }
    function key(event) { if (event.key === Qt.Key_Escape && beside.scene) { beside.scene = ""; return true } return false }
    Moves { id: moves; chooser: chooser; readOnly: plan.ro; go: (key, o) => plan.pick(key, o && (o.title || o.focus !== false)); onCardAsked: key => plan.pick(key) }
    Choose { id: chooser }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.margins: plan.narrow ? 14 : 28; Layout.topMargin: 16; Layout.bottomMargin: 12
            spacing: 16
            Say { text: books.t.tabPlan; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6 }
            Segments { value: plan.how; model: [{ value: "cards", text: books.t.planCards }, { value: "grid", text: books.t.planGrid }, { value: "threads", text: books.t.planThreads }]; onPicked: v => { books.flush(); books.setView("plan", v === "cards" ? null : v) } }
            Item { Layout.fillWidth: true }
            OButton { visible: !plan.ro && books.ornis.on; height_: 34; font.pixelSize: 13; kind: "quiet"; iconName: "shuffle"; iconSize: 15; text: plan.width > 760 ? books.t.whatIf : ""; tip: text ? "" : books.t.whatIf; onClicked: book.whatIf() }
            OButton { visible: !plan.ro && books.ornis.on; height_: 34; font.pixelSize: 13; kind: "quiet"; iconName: "ornis"; iconSize: 15; text: plan.width > 760 ? books.t.fromText : ""; tip: text ? "" : books.t.fromText; onClicked: book.fillPlan() }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 0
            Loader { id: stage; objectName: "planStage"; Layout.fillWidth: true; Layout.fillHeight: true; visible: !(plan.narrow && beside.visible); sourceComponent: plan.how === "grid" ? grid_ : plan.how === "threads" ? threads_ : cards_ }
            Beside { id: beside; objectName: "beside"; Layout.preferredWidth: plan.narrow ? plan.width : 330; Layout.fillHeight: true; onClosed: plan.forceActiveFocus() }
        }
    }
    Component { id: cards_; PlanCards {} }
    Component { id: grid_; PlanGrid {} }
    Component { id: threads_; PlanThreads {} }
}
