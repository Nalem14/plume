// The note of a task as it reads: titles, lists, quotes, code, boxes one can tick. A click on the text opens it to write.
import QtQuick
import QtQuick.Controls
import "components"

Column {
    id: note
    property var blocks: []
    property bool edit: false
    property string taskKey
    signal asked()
    spacing: 8
    Say { visible: note.blocks.length === 0; width: parent.width; height: 30; verticalAlignment: Text.AlignVCenter; text: note.edit ? app.words.notesPh : app.words.none; font.pixelSize: 15; color: theme.c.muted; TapHandler { onTapped: note.asked() } }
    Repeater {
        model: note.blocks
        Item {
            id: block
            required property var modelData
            readonly property string k: modelData.k
            readonly property int lead: k === "li" || k === "ol" ? 22 : k === "ck" ? 29 : k === "quote" ? 14 : k === "pre" ? 12 : 0
            width: note.width
            height: k === "hr" ? 9 : body.height + (k === "pre" ? 20 : 0)
            Rectangle { visible: block.k === "hr"; y: 4; width: parent.width; height: 1; color: theme.c.line }
            Rectangle { visible: block.k === "quote"; width: 3; height: parent.height; color: theme.c.line }
            Rectangle { visible: block.k === "pre"; anchors.fill: parent; radius: 6; color: theme.c.chrome }
            Say { visible: block.k === "li" || block.k === "ol"; x: 4; y: 1; text: block.k === "li" ? "•" : block.modelData.n + "."; font.pixelSize: 15; color: theme.c.muted }
            AbstractButton {
                visible: block.k === "ck"
                y: 1; width: 20; height: 20
                enabled: note.edit; focusPolicy: Qt.TabFocus
                Accessible.role: Accessible.CheckBox; Accessible.checked: !!block.modelData.on
                onClicked: tasks.act("noteTick", [note.taskKey, block.modelData.line])
                contentItem: Mark { on: !!block.modelData.on }
            }
            Text {
                id: body
                visible: block.k !== "hr"
                x: block.lead; y: block.k === "pre" ? 10 : 0; width: parent.width - block.lead - (block.k === "pre" ? 12 : 0)
                textFormat: block.k === "pre" ? Text.PlainText : Text.StyledText
                text: block.modelData.t || ""
                wrapMode: Text.Wrap
                lineHeight: 1.2
                font.family: block.k === "pre" ? "JetBrains Mono" : "Schibsted Grotesk"
                font.pixelSize: block.k === "h" ? 16 : block.k === "pre" ? 13 : 15
                font.weight: block.k === "h" ? Font.DemiBold : Font.Normal
                font.strikeout: block.k === "ck" && !!block.modelData.on
                color: block.k === "quote" || block.k === "ck" && block.modelData.on ? theme.c.muted : theme.c.text
                linkColor: theme.c.action
                onLinkActivated: link => tasks.act("openLink", [link])
                HoverHandler { cursorShape: body.hoveredLink ? Qt.PointingHandCursor : note.edit ? Qt.IBeamCursor : Qt.ArrowCursor }
                TapHandler { onTapped: point => { if (!body.linkAt(point.position.x, point.position.y)) note.asked() } }
            }
        }
    }
}
