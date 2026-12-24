// A page of Tâches that scrolls as a whole: its parts one under the other.
import QtQuick
import QtQuick.Controls

Flickable {
    id: page
    readonly property var p: tasks.page
    readonly property real side: Math.max(width < 780 ? 20 : 32, (width - top_) / 2)
    property real top_: 1120                       // as wide as it gets
    default property alias parts: col.data
    function focusLine() { return false }
    function see(key) {}
    contentHeight: col.height + 80
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}
    Column { id: col; width: page.width }
}
