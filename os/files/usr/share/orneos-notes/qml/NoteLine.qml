// A note on the home as one line: its colour, its title, its first words, its folder, its boxes, its date.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "palette.js" as Palette

AbstractButton {
    id: line
    required property var r
    property bool chosen: false
    readonly property var c: theme.c
    readonly property var p: theme.dark ? Palette.dark : Palette.light
    property var dragKeys: [r.key]
    signal picked(string mod)
    signal menuWanted(var item)
    implicitHeight: 48
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: r.title || ""
    onClicked: picked(app.modifier())
    Keys.onReturnPressed: picked("")
    background: Item {
        Rectangle {
            anchors.fill: parent; anchors.leftMargin: -12; anchors.rightMargin: -12
            radius: 8
            color: line.chosen ? line.c.tint : line.hovered ? line.c.card : "transparent"
            border.width: line.visualFocus ? 2 : 0; border.color: line.c.saffron
        }
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: line.c.hairline }
    }
    contentItem: RowLayout {
        spacing: 12
        Rectangle { implicitWidth: 4; implicitHeight: 24; radius: 2; color: line.r.color ? line.p.lines[line.r.color] : "transparent"; visible: !!line.r.color }
        Icon { visible: !!line.r.pinned; name: "pushpin"; size: 14; color: line.c.saffron }
        Text {
            textFormat: Text.PlainText
            Layout.maximumWidth: line.width * 0.42
            text: line.r.title || ""
            elide: Text.ElideRight
            font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
            color: line.c.text
        }
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: notes.query !== "" ? line.r.preview || "" : line.r.text || (line.r.boxes || []).map(b => b.text).join(", ")
            elide: Text.ElideRight; maximumLineCount: 1
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: line.c.muted
        }
        Rectangle { visible: !!line.r.pending; implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: line.c.saffron }
        Icon { visible: !!line.r.sharedKind; name: line.r.sharedKind === "out" && line.r.sharedWho === app.t.public_link ? "link" : "people"; size: 14; color: line.c.muted }
        Text { textFormat: Text.PlainText; visible: !!line.r.folder && line.width > 560; text: line.r.folderName || ""; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: line.c.muted }
        Text { textFormat: Text.PlainText; visible: line.r.total > 0; text: line.r.done + "/" + line.r.total; font.family: "JetBrains Mono"; font.pixelSize: 12; color: line.c.muted }
        Text { textFormat: Text.PlainText; text: line.r.modified ? app.short(line.r.modified) : ""; font.family: "JetBrains Mono"; font.pixelSize: 12; color: line.c.muted }
        OButton { id: more; kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "more"; iconSize: 16; tip: app.t.more; opacity: line.hovered || hovered ? 1 : 0; onClicked: line.menuWanted(more) }
    }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: line.menuWanted(line) }
    DragHandler { id: dragger; target: null }
    Drag.active: dragger.active
    Drag.dragType: Drag.Automatic
    Drag.supportedActions: Qt.MoveAction | Qt.CopyAction | Qt.LinkAction
    Drag.mimeData: line.hovered ? notes.dragData(line.dragKeys) : ({ "orneos/notes": line.dragKeys.join(",") })
    Drag.source: line
    readonly property var keys: dragKeys
    Drag.onDragStarted: notes.dragStarted()
    Drag.onDragFinished: notes.dragEnded()
}
