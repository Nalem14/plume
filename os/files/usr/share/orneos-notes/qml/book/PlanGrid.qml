// The plan as a grid: a line per scene, written in place. Entrée goes to the one below, the name of the scene stays while the rest goes by.
import QtQuick
import QtQuick.Controls
import "../components"
import "ink.js" as Ink

Item {
    id: grid
    readonly property var cols: [{ f: "title", w: 200, text: books.t.scene }, { f: "pov", w: 116, text: books.t.layPov }, { f: "date", w: 128, text: books.t.when }, { f: "goal", w: 210, text: books.t.wants }, { f: "obstacle", w: 210, text: books.t.obstacle }, { f: "outcome", w: 210, text: books.t.outcome }, { f: "tension", w: 76, text: books.t.tension }, { f: "status", w: 112, text: books.t.state }]
    readonly property real natural: cols.reduce((a, x) => a + x.w, 0)
    readonly property real wide: Math.max(natural, frame.width)
    function w(i) { const extra = wide - natural; return cols[i].w + (i === 0 ? extra * 0.19 : i >= 3 && i <= 5 ? extra * 0.27 : 0) }
    function x_(i) { let a = 0; for (let k = 0; k < i; k++) a += w(k); return a }
    function step(from, field, by) {
        for (let i = from + by; i >= 0 && i < list.count; i += by) {
            if (books.grid.at(i).kind !== "scene") continue
            list.positionViewAtIndex(i, ListView.Contain)
            const it = list.itemAtIndex(i)
            if (it) it.enter(field)
            return
        }
    }
    Surface {
        id: frame
        anchors { fill: parent; leftMargin: plan.narrow ? 14 : 28; rightMargin: plan.narrow ? 14 : 28; bottomMargin: 24 }
        Flickable {
            id: across
            anchors.fill: parent
            contentWidth: grid.wide; contentHeight: height
            clip: true; boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.HorizontalFlick
            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
            Item {
                id: heads
                width: grid.wide; height: 42; z: 3
                Repeater { model: grid.cols; Say { required property var modelData; required property int index; x: grid.x_(index) + (index ? 10 : 16); width: grid.w(index) - 14; anchors.verticalCenter: parent.verticalCenter; text: modelData.text; size: 12.5; font.weight: Font.DemiBold; muted: true; elide: Text.ElideRight } }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.c.line }
            }
            ListView {
                id: list
                objectName: "gridList"
                y: 42; width: grid.wide; height: parent.height - 42
                clip: true; boundsBehavior: Flickable.StopAtBounds
                model: books.grid
                cacheBuffer: 1200
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded; x: across.contentX + across.width - width }
                Component.onCompleted: { const i = books.grid.find(plan.cur); if (i > 3) positionViewAtIndex(i, ListView.Center) }
                delegate: Item {
                    id: lane
                    required property var row
                    required property int index
                    readonly property bool on: row.key === plan.cur
                    function enter(field) { const f = ({ title: null, date: date, goal: goal, obstacle: obstacle, outcome: outcome })[field]; if (f) f.area.forceActiveFocus(Qt.TabFocusReason) }
                    width: grid.wide
                    height: row.kind === "part" ? 40 : row.kind === "chapter" ? 42 : Math.max(42, goal.implicitHeight + 8, obstacle.implicitHeight + 8, outcome.implicitHeight + 8, name.implicitHeight + 18)
                    Rectangle { anchors.fill: parent; color: lane.on ? Qt.alpha(theme.c.tint, 0.6) : "transparent" }
                    Rectangle { visible: lane.row.kind === "scene"; width: parent.width; height: 1; color: theme.c.line }
                    Say { visible: lane.row.kind === "part"; x: across.contentX + 16; y: 16; text: visible ? lane.row.title : ""; size: 13; font.weight: Font.Bold; muted: true }
                    Row { visible: lane.row.kind === "chapter"; x: across.contentX + 16; y: 14; spacing: 9; Say { text: lane.row.n || ""; mono: true; size: 12; muted: true; y: 3 } Say { text: lane.row.title || ""; size: 15; font.weight: Font.Bold } }
                    // its name stays at the left
                    AbstractButton {
                        id: title
                        visible: lane.row.kind === "scene"
                        z: 2
                        x: across.contentX; y: 1; width: grid.w(0); height: parent.height - 1
                        hoverEnabled: true; Accessible.name: lane.row.title || ""
                        onClicked: plan.pick(lane.row.key)
                        background: Rectangle { color: lane.on ? theme.c.tint : theme.c.card; Rectangle { visible: across.contentX > 2; anchors.right: parent.right; width: 1; height: parent.height; color: theme.c.line } Rectangle { visible: title.visualFocus; anchors.fill: parent; anchors.margins: 2; radius: 5; color: "transparent"; border.width: 2; border.color: theme.c.saffron } }
                        contentItem: Item { Dot { x: 16; y: 15; status: lane.row.status || 0 } Say { id: name; x: 33; y: 9; width: parent.width - 41; text: lane.row.title || ""; size: 14; font.weight: Font.DemiBold; font.underline: title.hovered; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight } }
                    }
                    AbstractButton {
                        id: pov
                        visible: lane.row.kind === "scene"
                        x: grid.x_(1) + 8; y: 7; height: 28; width: Math.min(grid.w(1) - 14, who.implicitWidth + 20)
                        enabled: !plan.ro; hoverEnabled: true
                        Accessible.name: books.t.layPov + ", " + (lane.row.pov || "")
                        onClicked: chooser.ask(pov, books.t.nameOr, words => { const l = books.find_cards("person", words), n = words.trim(); const rows = l.map(x => ({ dot: x.color, text: x.name, sub: x.sub, run: () => books.addRef(lane.row.key, "pov", x.ref) })); if (n && !l.some(x => x.name.toLowerCase() === n.toLowerCase())) rows.push({ icon: "plus", text: books.say("createNamed", { q: n }), run: () => books.addRef(lane.row.key, "pov", books.newCard("person", n)) }); return rows.length ? rows : [{ head: books.t.noCard_person }] })
                        background: Rectangle { radius: 6; color: lane.row.color ? Ink.tint(theme, lane.row.color) : pov.hovered ? theme.c.hover : "transparent"; border.width: pov.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                        contentItem: Say { id: who; text: lane.row.pov || (plan.ro ? "" : "…"); size: 13; font.weight: Font.Medium; color: lane.row.color ? Ink.ink(theme, lane.row.color) : theme.c.muted; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                    }
                    component Cell: Field {
                        property int col
                        property string f
                        visible: lane.row.kind === "scene"
                        x: grid.x_(col) + 14; y: 5; width: grid.w(col) - 24
                        compact: true; size: 14; readOnly: plan.ro
                        label: grid.cols[col].text
                        value: lane.row[f] || ""
                        onChanged: v => books.setCard(lane.row.key, f, v.replace(/\s+/g, " "))
                        onStepped: by => grid.step(lane.index, f, by)
                    }
                    Cell { id: date; col: 2; f: "date"; line: true; hint: "…"; onChanged: v => books.setCard(parent.row.key, "date", v) }
                    Cell { id: goal; col: 3; f: "goal" }
                    Cell { id: obstacle; col: 4; f: "obstacle" }
                    Cell { id: outcome; col: 5; f: "outcome" }
                    AbstractButton {
                        id: tn
                        visible: lane.row.kind === "scene"
                        x: grid.x_(6) + 6; y: 7; width: 62; height: 28
                        enabled: !plan.ro; hoverEnabled: true
                        Accessible.name: books.t.tension + (lane.row.tension >= 0 ? " " + lane.row.tension : "")
                        ToolTip.text: lane.row.tension >= 0 ? books.say("tensionOf", { n: lane.row.tension }) : books.t.tensionNone; ToolTip.visible: hovered; ToolTip.delay: 450
                        onClicked: chooser.show(tn, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(v => ({ text: String(v), checked: lane.row.tension === v, run: () => books.setCard(lane.row.key, "tension", v) })))
                        background: Rectangle { radius: 6; color: tn.hovered ? theme.c.hover : "transparent"; border.width: tn.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                        contentItem: Item { Tension { x: 8; anchors.verticalCenter: parent.verticalCenter; value: lane.row.tension === undefined ? -1 : lane.row.tension } }
                    }
                    AbstractButton {
                        id: st
                        visible: lane.row.kind === "scene"
                        x: grid.x_(7) + 6; y: 7; width: grid.w(7) - 12; height: 28
                        enabled: !plan.ro; hoverEnabled: true
                        Accessible.name: books.t.state + ", " + books.choices.states[lane.row.status || 0]
                        onClicked: chooser.show(st, books.choices.states.map((x, k) => ({ text: x, checked: lane.row.status === k, run: () => books.setCard(lane.row.key, "status", k) })))
                        background: Rectangle { radius: 6; color: st.hovered ? theme.c.hover : "transparent"; border.width: st.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                        contentItem: Say { leftPadding: 6; text: books.choices.states[lane.row.status || 0]; size: 13.5; muted: !st.hovered; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                    }
                }
            }
        }
    }
}
