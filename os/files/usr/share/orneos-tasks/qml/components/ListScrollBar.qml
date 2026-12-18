// The vertical scroll bar of a list whose rows have their own heights (messages, conversations): it follows the
// list and moves it only when it is dragged or clicked. Attached (ScrollBar.vertical), a ScrollBar writes the list's
// position back each time its size changes (the list's height counted again as rows are made), the list moves,
// makes other rows, its height changes again… without end: Plume frozen on Meet with 2.6 GB (18/12, Qt 6.11).
// Use: ListScrollBar { list: myList } inside the list, in place of ScrollBar.vertical (it sits on the list itself,
// not in what scrolls).
import QtQuick
import QtQuick.Controls

ScrollBar {
    id: bar
    property Flickable list: null
    parent: list
    anchors.top: parent ? parent.top : undefined
    anchors.bottom: parent ? parent.bottom : undefined
    anchors.right: parent ? parent.right : undefined
    z: 3
    orientation: Qt.Vertical
    policy: ScrollBar.AsNeeded
    size: list ? list.visibleArea.heightRatio : 1
    // follows the list, except while held (the hand moves the list then: no loop between the two)
    Binding on position { when: !bar.pressed && bar.list !== null; value: bar.list ? bar.list.visibleArea.yPosition : 0 }
    active: hovered || pressed || (list !== null && list.moving)
    // only the hand moves the list: a change of size or position from the list itself is never written back
    onPositionChanged: if (pressed && list) list.contentY = list.originY + position * list.contentHeight
}
