// What can be done with a passage chosen on the sheet, just above it
import QtQuick
import QtQuick.Controls
import "../components"

Item {
    id: bubble
    property var write
    property var b: null
    visible: false
    function look(block) { b = block; soon.restart() }
    Timer {
        id: soon; interval: 180
        onTriggered: {
            const a = bubble.b ? bubble.b.area : null
            bubble.visible = !!a && a.activeFocus && a.selectionStart !== a.selectionEnd && !bubble.write.calm && !bubble.b.readOnly
            if (bubble.visible) bubble.place()
        }
    }
    function place() {
        const a = b.area, r = a.positionToRectangle(a.selectionStart), p = a.mapToItem(bubble.parent, r.x, r.y), end = a.mapToItem(bubble.parent, 0, a.positionToRectangle(a.selectionEnd).y + r.height)
        x = Math.max(8, Math.min(bubble.parent.width - width - 8, p.x - 30))
        y = p.y - height - 8 > 0 ? p.y - height - 8 : Math.min(bubble.parent.height - height - 8, end.y + 8)
    }
    Connections { target: bubble.visible ? bubble.write.page : null; function onContentYChanged() { bubble.place() } }
    Connections { target: bubble.b ? bubble.b.area : null; function onSelectedTextChanged() { soon.restart() } function onActiveFocusChanged() { soon.restart() } }
    width: tools.implicitWidth + 10; height: 42; z: 20
    Surface { anchors.fill: parent; radius: 9; color: theme.c.overlay }
    Rectangle { anchors.fill: parent; radius: 9; color: "transparent"; border.width: 1; border.color: theme.c.overlayLine }
    component Act: OButton { kind: "quiet"; height_: 32; iconSize: 16; font.pixelSize: 13; focusPolicy: Qt.NoFocus; implicitWidth: text ? 0 : 34; Component.onCompleted: if (text) implicitWidth = Qt.binding(() => contentItem.implicitWidth + 18) }
    Row {
        id: tools
        anchors.centerIn: parent
        readonly property bool roomy: bubble.write.width > 700
        Act { iconName: "italic"; tip: books.t.italic + "  (Ctrl+I)"; onClicked: bubble.b.wrap("*") }
        Act { iconName: "bold"; tip: books.t.bold + "  (Ctrl+B)"; onClicked: bubble.b.wrap("**") }
        Rectangle { width: 1; height: 22; color: theme.c.line; anchors.verticalCenter: parent.verticalCenter }
        Act { id: ornis_; iconName: "ornis"; text: tools.roomy ? "Ornis" : ""; tip: text ? "" : "Ornis"; onClicked: bubble.write.passage(bubble.b, ornis_) }
        Rectangle { width: 1; height: 22; color: theme.c.line; anchors.verticalCenter: parent.verticalCenter }
        Act { iconName: "chat"; text: tools.roomy ? books.t.commentIt : ""; tip: text ? "" : books.t.commentIt; onClicked: { bubble.visible = false; bubble.write.comment(bubble.b) } }
        Act { iconName: "cut"; text: tools.roomy ? books.t.toCuts : ""; tip: text ? "" : books.t.toCuts; onClicked: { bubble.visible = false; bubble.b.cutAway() } }
        Act { iconName: "people"; text: tools.roomy ? books.t.keepFact : ""; tip: text ? "" : books.t.keepFact; onClicked: { bubble.visible = false; bubble.write.keepFact(bubble.b) } }
        Act { iconName: "checklist"; tip: books.t.taskIt; onClicked: { bubble.visible = false; bubble.write.makeTask(bubble.b) } }
        Act { iconName: "volume"; tip: books.t.listen; onClicked: { bubble.visible = false; bubble.write.listen(bubble.b, bubble.b.lineStart(bubble.b.area.selectionStart)) } }
    }
}
