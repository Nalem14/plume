// The cards of a day or of a column, one under the other; the page keeps its place while they change.
import QtQuick

Column {
    id: col
    property var list: []
    property string target
    property bool ordered: false                   // a card can be put between two others
    spacing: 8
    Repeater {
        model: col.list
        Item {
            id: cell
            required property var modelData
            width: col.width; height: card.implicitHeight
            TaskCard { id: card; width: parent.width; height: implicitHeight; row: cell.modelData; over: spot.zone === "into" }
            Rectangle { visible: spot.zone === "before" || spot.zone === "after"; width: parent.width; height: 3; radius: 2; y: spot.zone === "before" ? -6 : parent.height + 3; color: theme.c.action }
            DropArea {
                id: spot
                anchors.fill: parent
                property string zone
                function zoneAt(d) {
                    if (win.dragged.indexOf(cell.modelData.key) >= 0) return ""
                    const own = d.formats.indexOf("orneos/tasks") >= 0
                    return !own ? (cell.modelData.edit ? "into" : "") : col.ordered ? (d.y < height / 2 ? "before" : "after") : "in"
                }
                onEntered: drag => { drag.accepted = win.takes(drag); zone = drag.accepted ? zoneAt(drag) : "" }
                onPositionChanged: drag => zone = zoneAt(drag)
                onExited: zone = ""
                onDropped: drop => {
                    const z = zoneAt(drop); zone = ""
                    if (z === "") return
                    if (z === "into") win.dropped(drop, "into:" + cell.modelData.key, null)
                    else win.dropped(drop, col.target, z === "in" ? null : { key: cell.modelData.key, after: z === "after" })
                }
            }
        }
    }
}
