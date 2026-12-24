// Search and commands, from anywhere: tasks, lists, tags, what one can do, or the words made a task.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"

Popup {
    id: pal
    parent: Overlay.overlay
    x: parent ? (parent.width - width) / 2 : 0
    y: parent ? Math.min(90, parent.height * 0.08) : 0
    width: Math.min(620, parent ? parent.width - 32 : 620)
    padding: 14; bottomPadding: 10
    modal: true; focus: true
    Overlay.modal: Rectangle { color: theme.c.scrim }
    function ask(text) { s.text = text || ""; s.rows = tasks.read("find", [s.text]); open() }
    onOpened: { s.field.forceActiveFocus(); s.field.selectAll() }
    onClosed: win.takeFocus()
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120 } }
    background: Item {
        RectangularShadow { anchors.fill: card; radius: 12; blur: 40; offset.y: 16; color: theme.c.shadow }
        Rectangle { id: card; anchors.fill: parent; radius: 12; color: theme.c.overlay; border.width: 1; border.color: theme.c.overlayLine }
    }
    contentItem: SearchList {
        id: s
        tall: Math.max(200, (pal.parent ? pal.parent.height : 700) * 0.84 - 160)
        hint: app.words.palettePh
        onTyped: if (pal.visible) rows = tasks.read("find", [text])
        onTaken: x => { pal.close(); tasks.act(x.do[0], x.do[1]) }
    }
}
