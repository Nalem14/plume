// What makes a task draggable: onto an hour, a day, a list, a state, a tag, another task, or outside (a link). A small card
// follows the pointer. The drop itself waits for the end of the drag (orneos/dragguard.py). The clicks are taken here too: a
// MouseArea under a DragHandler never sees the press (tests/tasks/inputtest.py).
import QtQuick

Item {
    id: source
    property string key
    property bool on: true
    property bool hovered: false
    readonly property bool active: dragger.active
    signal clicked()
    signal doubled()
    signal held(real x)
    signal asked(real x, real y)                  // its menu
    readonly property var keys: tasks.picked.indexOf(key) >= 0 ? tasks.picked : [key]
    anchors.fill: parent
    DragHandler {
        id: dragger
        target: null
        enabled: source.on
        acceptedButtons: Qt.LeftButton
        onActiveChanged: if (active) win.dragged = source.keys
    }
    TapHandler {
        acceptedButtons: Qt.LeftButton
        gesturePolicy: TapHandler.ReleaseWithinBounds      // the press is held: nothing under the task takes it
        onTapped: if (tapCount === 1) source.clicked()
        onDoubleTapped: source.doubled()
    }
    TapHandler { acceptedButtons: Qt.RightButton; gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: p => source.asked(p.position.x, p.position.y) }
    PointHandler {
        enabled: source.on
        acceptedButtons: Qt.LeftButton
        onActiveChanged: if (active) { source.held(point.position.x); win.prepareDrag(source.keys) }
    }
    Drag.active: dragger.active
    Drag.dragType: Drag.Automatic
    Drag.supportedActions: Qt.MoveAction | Qt.CopyAction | Qt.LinkAction
    Drag.imageSource: win.dragImage
    Drag.hotSpot: Qt.point(-8, 14)
    Drag.mimeData: hovered || dragger.active ? tasks.dragData(keys) : ({ "orneos/tasks": keys.join(",") })
    Drag.onDragStarted: tasks.dragStarted()
    Drag.onDragFinished: { win.dragged = []; tasks.dragEnded() }
}
