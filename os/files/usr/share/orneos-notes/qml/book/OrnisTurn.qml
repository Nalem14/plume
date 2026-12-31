// What a page of the book did in the conversation of the one Ornis (ornis_core/beside.py, Aside): what was asked, on which passage, then what it gives: a text whose scenes are links,
// versions of the passage to put in its place, the scenes an « and if… » would change, a character who answers.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/safe.js" as Safe
import "ink.js" as Ink

Column {
    id: turn
    property var m: none                              // book_ornis.py, _blank
    readonly property var none: ({ me: "", quote: "", text: "", html: "", error: "", busy: false, wait: "", offers: [], head: [], scenes: [], said: "", wonder: "", used: -1, kept: false, left: false, person: false, ro: false })
    function openLink(link) { if (link.indexOf("scene:") !== 0) notes.openLink(link); else if (!lender.follow(link)) book.follow(link) }
    spacing: 14
    Item {
        width: parent.width; height: bubble.height
        Rectangle {
            id: bubble
            anchors.right: parent.right
            width: Math.min(parent.width * 0.88, Math.max(said.implicitWidth, passage.visible ? passage.implicitWidth : 0) + 30); height: words.implicitHeight + 22
            radius: 14; color: theme.c.tint
            Column {
                id: words
                x: 15; y: 11; width: parent.width - 30; spacing: 5
                Say { id: passage; visible: !!turn.m.quote; width: parent.width; text: turn.m.quote ? "« " + turn.m.quote + " »" : ""; serif: true; size: 13.5; muted: true; wrapMode: Text.Wrap; maximumLineCount: 4; elide: Text.ElideRight }
                Say { id: said; width: parent.width; text: turn.m.me || ""; size: 15; wrapMode: Text.Wrap; lineHeight: 1.15 }
            }
        }
    }
    Item {
        width: parent.width; height: Math.max(30, it.implicitHeight)
        Icon { name: "ornis-mascot"; size: 30; thinking: turn.m.busy === true }
        Column {
            id: it
            x: 44; width: parent.width - 44
            topPadding: 3
            spacing: 9
            Row { visible: turn.m.busy && !turn.m.text; spacing: 10; OrnisThinking { text: "" } Say { anchors.verticalCenter: parent.verticalCenter; text: turn.m.wait; muted: true; size: 14 } }
            Say { visible: turn.m.error !== ""; width: parent.width; text: turn.m.error; color: theme.c.danger; wrapMode: Text.WordWrap }
            TextEdit {
                id: answer
                visible: turn.m.text !== ""
                width: parent.width
                readOnly: true; selectByMouse: true; textFormat: TextEdit.MarkdownText; wrapMode: TextEdit.Wrap
                text: visible ? Safe.noPictures(turn.m.html || turn.m.text) : ""
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                color: theme.c.body; selectionColor: theme.c.tint; selectedTextColor: theme.c.text
                readonly property color linkInk: theme.c.accent
                function tint() { desk.tintLinks(textDocument, String(linkInk)) }
                onTextChanged: Qt.callLater(tint)
                onLinkInkChanged: Qt.callLater(tint)
                onLinkActivated: link => turn.openLink(link)
                HoverHandler { cursorShape: answer.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
            }
            // « and if… »
            Linked { width: parent.width; parts: turn.m.head; muted: false; size: 14.5 }
            Say { visible: turn.m.said !== ""; width: parent.width; text: turn.m.said; size: 14; font.weight: turn.m.scenes.length ? Font.Bold : Font.Normal; muted: !turn.m.scenes.length; wrapMode: Text.WordWrap }
            Repeater {
                model: turn.m.scenes
                Item {
                    id: scene
                    required property var modelData
                    width: it.width; height: told.implicitHeight + 6
                    Rectangle { width: 3; height: parent.height - 6; radius: 1.5; color: Ink.ink(theme, scene.modelData.how === "gone" ? "prune" : scene.modelData.how === "big" ? "safran" : "vdg") }
                    Column { id: told; x: 12; width: parent.width - 72; Say { width: parent.width; text: scene.modelData.title; size: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap } Say { width: parent.width; text: scene.modelData.d; size: 13.5; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.15 } }
                    Source { anchors.right: parent.right; of: scene.modelData.source }
                }
            }
            // what it proposes for a passage
            Repeater {
                model: turn.m.offers
                Surface {
                    id: offer
                    required property var modelData
                    required property int index
                    readonly property bool used: turn.m.used === index
                    width: it.width; height: inside.implicitHeight + 24; radius: 10; opacity: used ? 0.6 : 1
                    Rectangle { anchors.fill: parent; radius: 10; color: "transparent"; border.width: 1; border.color: theme.c.line }
                    Column {
                        id: inside
                        x: 14; y: 12; width: parent.width - 28; spacing: 8
                        Text { width: parent.width; wrapMode: Text.Wrap; textFormat: offer.modelData.diff ? Text.StyledText : Text.PlainText; text: offer.modelData.diff || offer.modelData.text; font.family: "Literata"; font.pixelSize: 15; lineHeight: 1.2; color: theme.c.text }
                        Say { visible: text !== ""; width: parent.width; text: offer.modelData.say; size: 13; muted: true; wrapMode: Text.WordWrap }
                        Flow { width: parent.width; spacing: 6; OButton { visible: !turn.m.ro; kind: "primary"; height_: 30; font.pixelSize: 13; text: offer.modelData.use; enabled: !offer.used && !turn.m.left; onClicked: books.ornis.use(turn.m.key, offer.index) } OButton { kind: "quiet"; height_: 30; font.pixelSize: 13; iconName: "copy"; iconSize: 14; text: books.t.copy; onClicked: { books.copyText(books.ornis.offer(turn.m.key, offer.index)); win.toast.show(app.t.copied) } } }
                    }
                }
            }
            Flow {
                visible: !turn.m.busy && !turn.m.error && (turn.m.text !== "" || turn.m.wonder !== "")
                width: parent.width; spacing: 4
                component Act: OButton { kind: "quiet"; height_: 28; font.pixelSize: 13; iconSize: 14 }
                Act { visible: turn.m.text !== ""; iconName: "copy"; text: books.t.copy; onClicked: { books.copyText(books.ornis.plainText(turn.m.key)); win.toast.show(app.t.copied) } }
                Act { visible: turn.m.text !== "" && turn.m.person && !turn.m.ro; enabled: !turn.m.kept && !turn.m.left; iconName: "plus"; text: books.t.talkKeep; onClicked: books.ornis.keepSaid(turn.m.key) }
                Act { visible: turn.m.wonder !== "" && !turn.m.ro; enabled: !turn.m.kept && !turn.m.left; iconName: "plus"; text: books.t.whatIfKeep; onClicked: books.ornis.keepWhatIf(turn.m.key) }
                Act { visible: turn.m.scenes.length > 0 && !turn.m.left && book.marked !== null; text: books.t.whatIfHide; onClicked: book.marked = null }
            }
        }
    }
}
