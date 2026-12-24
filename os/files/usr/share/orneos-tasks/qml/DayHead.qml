// The head of a day, on the Klein field: its ring, what it holds in figures, the line to add a task, the rule of the hours and
// what Ornis proposes for it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: head
    readonly property var p: tasks.page
    readonly property real side: Math.max(width < 780 ? 22 : 36, (width - 1120) / 2)
    property alias line: cap
    color: theme.c.rail
    implicitHeight: col.height + 44
    Grid48 { anchors.fill: parent }

    Column {
        id: col
        x: head.side; y: 24; width: head.width - 2 * head.side
        spacing: 18
        RowLayout {
            width: parent.width
            spacing: 16
            Burger { onField: true; Layout.rightMargin: -8 }
            DayRing {
                visible: head.width > 560                  // small: the date needs the room, the ring is on the left column
                implicitWidth: 58; implicitHeight: 58; lineWidth: 5
                n: head.p.ring ? head.p.ring.n : 0; k: head.p.ring ? head.p.ring.k : 0
                on: "#F0A202"; off: Qt.rgba(1, 1, 1, 0.28); ink: "#FFFFFF"
                text: head.p.ring ? head.p.ring.text : ""
            }
            Column {
                Layout.fillWidth: true
                spacing: 3
                Say {
                    width: parent.width
                    text: head.p.title || ""
                    font.pixelSize: head.width <= 560 ? 21 : head.width < 700 ? 26 : 32; font.weight: Font.DemiBold; font.letterSpacing: -0.9
                    color: "#FFFFFF"
                }
                Text {                              // « 2 h 45 de tâches, 7 h 50 libres d'ici 20:00 »
                    width: parent.width
                    textFormat: Text.StyledText
                    elide: Text.ElideRight
                    function b(x) { return "<b><font color='#FFFFFF'>" + x + "</font></b> " }
                    text: (head.p.load ? b(head.p.load) + app.words.ofTasks : head.p.nothing || "")
                        + (head.p.free && head.width > 560 ? ", " + b(head.p.free) + app.words.freeTime + (head.width > 640 ? " " + head.p.until : "") : "")
                        + (head.p.worked ? ", " + b(head.p.worked) + app.words.wkToday : "")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 15
                    color: "#DDE4FA"
                }
            }
            FieldButton { visible: head.p.now === false && head.width > 620; text: app.words.today; onClicked: win.go({ v: "day" }) }
            FieldButton { visible: !!head.p.canPlan && !head.p.plan; iconName: "ornis"; text: head.width > 760 ? head.p.planText || "" : ""; tip: head.width > 760 ? "" : head.p.planText || ""; onClicked: tasks.act("plan", []) }
            Row {
                IconBtn { onField: true; size: 38; iconName: "chevronLeft"; tip: app.words.dayBefore + "  (←)"; onClicked: win.go({ v: "day", day: head.p.before }) }
                IconBtn { onField: true; size: 38; iconName: "chevronRight"; tip: app.words.dayAfter + "  (→)"; onClicked: win.go({ v: "day", day: head.p.after }) }
                IconBtn { id: more; onField: true; size: 38; iconName: "more"; tip: app.words.more; onClicked: win.menu("day", [], more) }
            }
        }
        CaptureLine { id: cap; width: parent.width; onField: true; onGaveUp: win.takeFocus() }
        DayRule { width: parent.width; visible: !!head.p.rule; r: head.p.rule || ({}) }
        PlanCard { width: parent.width; visible: !!head.p.plan; plan: head.p.plan || ({}); more: app.words.planMove; onNo: tasks.act("noplan", []); onYes: tasks.act("okplan", []) }
    }
}
