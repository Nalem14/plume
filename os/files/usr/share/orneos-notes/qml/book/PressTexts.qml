// The pages around the text (rights, dedication, epigraph, thanks, about the author), or one text of the publisher's file with its first draft by Ornis
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Flickable {
    id: texts
    property string which: "around"                   // around | synopsis | back | letter
    readonly property bool ro: !!books.head.readonly
    contentHeight: body.height + 80; clip: true; boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
    signal saveWanted(string which)
    onWhichChanged: { drafting.on = false; contentY = 0 }
    Column {
        id: body
        x: Math.max(18, (texts.width - 760) / 2); y: 26; width: Math.min(760, texts.width - 36); spacing: 14
        Say { visible: texts.which === "around"; width: parent.width; text: books.t.pgItalic; muted: true; size: 14; wrapMode: Text.WordWrap }
        Repeater {
            model: texts.which === "around" ? ["rights", "dedication", "epigraph", "thanks", "bio"] : []
            Panel {
                id: one
                required property string modelData
                width: body.width; title: books.t["pg_" + modelData]; gap: 6
                Say { width: parent.width; text: books.t["pgw_" + one.modelData]; muted: true; size: 13.5; wrapMode: Text.WordWrap }
                PageField { id: field; which: one.modelData }
                OButton { visible: one.modelData === "rights" && !texts.ro && !field.text.trim(); height_: 30; font.pixelSize: 13; text: books.t.pgModel; onClicked: { field.text = books.press.rightsModel(); field.put() } }
            }
        }
        // ---- the synopsis, the back cover, the letter
        Column { visible: texts.which !== "around"; width: parent.width; spacing: 4; Say { width: parent.width; text: books.t["pg_" + texts.which] || ""; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; wrapMode: Text.WordWrap } Say { width: parent.width; text: books.t["pgw_" + texts.which] || ""; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
        Loader {
            width: parent.width; active: texts.which !== "around"; visible: active
            sourceComponent: Panel {
                width: body.width; gap: 10
                PageField { id: page; objectName: "pressText"; which: texts.which; least: 300; onWhichChanged: { quiet = true; text = books.press.pageText(which); quiet = false } }
                Flow {
                    width: parent.width; spacing: 6
                    Say { height: 32; verticalAlignment: Text.AlignVCenter; rightPadding: 14; text: page.length_.text; size: 13; muted: !page.length_.over; color: page.length_.over ? theme.c.danger : theme.c.muted }
                    OButton { kind: "quiet"; height_: 32; font.pixelSize: 13; iconName: "copy"; iconSize: 14; text: books.t.copy; onClicked: { books.copyText(page.text); win.toast.show(app.t.copied) } }
                    OButton { kind: "quiet"; height_: 32; font.pixelSize: 13; iconName: "download"; iconSize: 14; text: "Word"; onClicked: { page.put(); texts.saveWanted(texts.which) } }
                    OButton { visible: !texts.ro && books.ornis.on; height_: 32; font.pixelSize: 13; iconName: "ornis"; iconSize: 15; text: books.t.pgDraft; enabled: !drafting.on || drafting.over; onClicked: { page.put(); drafting.text = ""; drafting.why = ""; drafting.over = false; drafting.on = true; books.ornis.draft(texts.which) } }
                }
            }
        }
        Panel {
            id: drafting
            property bool on: false
            property bool over: false
            property string text: ""
            property string why: ""
            visible: on && texts.which !== "around"
            width: parent.width; gap: 10
            Connections { target: books.ornis; function onDrafted(which, text, over, why) { if (!drafting.on || which !== texts.which) return; if (text) drafting.text = text; drafting.over = over; drafting.why = why } }
            RowLayout { width: parent.width; spacing: 10; Icon { name: "ornis-mascot"; size: 26 } Say { Layout.fillWidth: true; text: books.t.pgDraftOf; size: 15.5; font.weight: Font.Bold; wrapMode: Text.WordWrap } }
            Say { visible: drafting.why !== ""; width: parent.width; text: drafting.why; color: theme.c.danger; wrapMode: Text.WordWrap }
            Row { visible: !drafting.text && !drafting.over; spacing: 10; OrnisThinking { text: "" } Say { anchors.verticalCenter: parent.verticalCenter; text: books.t.pgDrafting; muted: true } }
            TextEdit { visible: drafting.text !== ""; width: parent.width; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; text: drafting.text; font.family: "Literata"; font.pixelSize: 16; color: theme.c.body; selectionColor: theme.c.tint; selectedTextColor: theme.c.text }
            Flow { width: parent.width; spacing: 6; OButton { visible: drafting.over && drafting.text !== ""; kind: "primary"; height_: 32; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: books.t.pgTake; onClicked: { books.press.takeDraft(texts.which, drafting.text); drafting.on = false } } OButton { visible: drafting.over && drafting.text !== ""; height_: 32; font.pixelSize: 13; iconName: "copy"; iconSize: 14; text: books.t.copy; onClicked: { books.copyText(drafting.text); win.toast.show(app.t.copied) } } OButton { kind: "quiet"; height_: 32; font.pixelSize: 13; text: drafting.over ? books.t.bkDrop : books.t.cancel; onClicked: { books.ornis.dropDraft(); drafting.on = false } } }
        }
    }
}
