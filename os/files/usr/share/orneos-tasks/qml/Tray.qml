// The tasks without a date, under a week or a timeline: dragged from here onto a day.
import QtQuick
import QtQuick.Controls
import "components"

Column {
    id: tray
    property var list: []
    property int n: 0
    property int more: 0
    topPadding: 22; spacing: 8
    Row {
        spacing: 9
        Say { text: app.words.noDate; font.pixelSize: 15; font.weight: Font.DemiBold }
        Say { anchors.baseline: parent.children[0].baseline; text: tray.n; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
    }
    Rectangle {
        width: tray.width; height: flow.height + 24
        radius: 10; color: spot.lit ? theme.c.tint : theme.c.card
        border.width: spot.lit ? 2 : 1; border.color: spot.lit ? theme.c.action : theme.c.line
        DropSpot { id: spot; anchors.fill: parent; target: "day:" }
        Flow {
            id: flow
            x: 12; y: 12; width: parent.width - 24; spacing: 8
            Say { visible: tray.list.length === 0; text: app.words.noUndated; color: theme.c.muted; height: 30; verticalAlignment: Text.AlignVCenter }
            Repeater { model: tray.list; TaskCard { required property var modelData; width: Math.min(230, flow.width); height: implicitHeight; row: modelData } }
            OButton { visible: tray.more > 0; kind: "quiet"; height_: 34; text: app.say("showMore", { n: tray.more }); onClicked: tasks.act("more", ["undated"]) }
        }
    }
}
