// A note on the home, as on the web: its title, its first words, its boxes (ticked here), its picture, its folder and its
// date, on the colour chosen for it. A click opens it, Ctrl or Shift chooses several; it drags like a line of the list.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "palette.js" as Palette

AbstractButton {
    id: card
    required property var r
    property bool chosen: false
    property bool showFolder: true
    readonly property var c: theme.c
    readonly property var p: theme.dark ? Palette.dark : Palette.light
    readonly property color line_: r.color ? p.lines[r.color] : c.line
    signal picked(string mod)
    signal menuWanted(var item)
    property var dragKeys: [r.key]

    // found by a search: its lines when they say the word, else the passage that does
    readonly property var boxes: { const q = notes.query.trim().toLowerCase(); return !q || r.boxes.some(b => q.split(/\s+/).some(w => String(b.text).toLowerCase().indexOf(w) >= 0)) ? r.boxes : [] }
    readonly property string words: notes.query !== "" && !boxes.length ? r.preview : r.text
    implicitHeight: body.implicitHeight
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: r.title
    onClicked: picked(app.modifier())
    Keys.onReturnPressed: picked("")

    background: Surface {
        radius: 12
        color: card.r.color ? card.p.tints[card.r.color] : card.c.card
        raised: true
        Rectangle {
            anchors.fill: parent
            radius: 12; color: "transparent"
            border.width: card.chosen || card.visualFocus ? 2 : 1
            border.color: card.chosen ? card.c.action : card.visualFocus ? card.c.saffron
                        : card.r.color ? Qt.alpha(card.line_, card.hovered ? 0.55 : 0.28) : card.hovered ? card.c.faint : card.c.line
        }
    }
    contentItem: Column {
        id: body
        Item {
            visible: (card.r.thumb || "") !== ""
            width: parent.width; height: visible ? Math.min(180, width * 0.56) : 0
            Image {
                anchors.fill: parent; anchors.margins: 1
                source: card.r.thumb || ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                sourceSize.width: 640
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: card.c.line }
        }
        ColumnLayout {
            width: parent.width
            spacing: 6
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 16; Layout.rightMargin: 12; Layout.topMargin: 14
                spacing: 8
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: card.r.title
                    wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 16; font.weight: Font.Bold; font.letterSpacing: -0.15
                    lineHeight: 1.1
                    color: card.c.text
                }
                Icon { visible: !!card.r.readonly; Layout.alignment: Qt.AlignTop; name: "lock"; size: 14; color: card.c.muted }
                Rectangle {
                    visible: !!card.r.pending
                    Layout.alignment: Qt.AlignTop; Layout.topMargin: 6
                    implicitWidth: 7; implicitHeight: 7; radius: 3.5; color: card.c.saffron
                    HoverHandler { id: waiting }
                    ToolTip.text: app.t.pending_one; ToolTip.visible: waiting.hovered
                }
            }
            Text {
                textFormat: Text.PlainText
                visible: text !== ""
                Layout.fillWidth: true
                Layout.leftMargin: 16; Layout.rightMargin: 16
                text: card.words
                wrapMode: Text.WordWrap; maximumLineCount: card.boxes.length ? 3 : 5; elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                lineHeight: 1.25
                color: card.c.body
            }
            Repeater {
                model: card.boxes
                AbstractButton {
                    id: box
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.leftMargin: 14; Layout.rightMargin: 14
                    implicitHeight: Math.max(24, boxText.implicitHeight + 4)
                    enabled: !card.r.readonly
                    focusPolicy: Qt.NoFocus
                    hoverEnabled: true
                    checkable: false
                    Accessible.role: Accessible.CheckBox
                    Accessible.name: modelData.text
                    Accessible.checked: modelData.on
                    onClicked: desk.tick(card.r.key, modelData.line, !modelData.on)
                    contentItem: RowLayout {
                        spacing: 8
                        Rectangle {
                            Layout.alignment: Qt.AlignTop; Layout.topMargin: 2
                            implicitWidth: 17; implicitHeight: 17; radius: 8.5
                            color: box.modelData.on ? card.c.saffron : "transparent"
                            border.width: box.modelData.on ? 0 : 1.5
                            border.color: box.hovered ? card.c.accent : card.c.faint
                            Icon { anchors.centerIn: parent; visible: box.modelData.on; name: "check"; size: 12; color: card.c.saffronText }
                        }
                        Text {
                            id: boxText
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: box.modelData.text
                            wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 14
                            font.strikeout: box.modelData.on
                            color: box.modelData.on ? card.c.muted : card.c.body
                        }
                    }
                }
            }
            Text {
                textFormat: Text.PlainText
                visible: card.r.more > 0 && card.boxes.length > 0
                Layout.leftMargin: 39
                text: app.t.more_boxes.replace("%1", card.r.more)
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: card.c.muted
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 16; Layout.rightMargin: 14; Layout.topMargin: 4; Layout.bottomMargin: 12
                spacing: 6
                Icon { visible: !!card.r.sharedKind; name: card.r.sharedKind === "out" && card.r.sharedWho === app.t.public_link ? "link" : "people"; size: 14; color: card.c.muted }
                Icon { visible: (card.r.audio || "") !== ""; name: "mic"; size: 14; color: card.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: card.r.sharedKind === "in" ? card.r.sharedWho : card.showFolder && card.r.folder ? card.r.folderName : ""
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: card.c.muted
                }
                Text {
                    textFormat: Text.PlainText
                    visible: card.r.total > 0
                    text: card.r.done + "/" + card.r.total
                    font.family: "JetBrains Mono"; font.pixelSize: 11
                    color: card.c.muted
                }
                Text {
                    textFormat: Text.PlainText
                    text: app.short(card.r.modified)
                    font.family: "JetBrains Mono"; font.pixelSize: 11
                    color: card.c.muted
                }
            }
        }
    }
    // the pin, and the rest of what can be done, on hover
    Row {
        z: 3
        anchors { top: parent.top; right: parent.right; margins: 7 }
        visible: card.hovered || card.r.pinned || more.hovered || pinB.hovered
        OButton {
            id: pinB
            kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "pushpin"; iconSize: 16
            tip: card.r.pinned ? app.t.unpin : app.t.pin
            onClicked: notes.togglePin(card.r.key)
            Rectangle { visible: !!card.r.pinned; anchors { right: parent.right; top: parent.top; margins: 4 } width: 6; height: 6; radius: 3; color: card.c.saffron }
        }
        OButton {
            id: more
            visible: card.hovered || hovered || pinB.hovered
            kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "more"; iconSize: 16; tip: app.t.more
            onClicked: card.menuWanted(more)
        }
        Rectangle { z: -1; anchors.fill: parent; radius: 8; visible: card.hovered; color: card.r.color ? card.p.tints[card.r.color] : card.c.card }
    }
    TapHandler { acceptedButtons: Qt.RightButton; onTapped: card.menuWanted(card) }
    DragHandler { id: dragger; target: null; enabled: !card.r.trashed }
    Drag.active: dragger.active
    Drag.dragType: Drag.Automatic
    Drag.supportedActions: Qt.MoveAction | Qt.CopyAction | Qt.LinkAction
    Drag.mimeData: card.hovered ? notes.dragData(card.dragKeys) : ({ "orneos/notes": card.dragKeys.join(",") })
    Drag.source: card
    readonly property var keys: dragKeys
    Drag.onDragStarted: notes.dragStarted()
    Drag.onDragFinished: notes.dragEnded()
}
