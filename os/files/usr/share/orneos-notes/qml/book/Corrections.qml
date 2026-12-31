// A corrected Word file came back: every correction in its sentence, scene after scene, to be taken or left; the remarks go in the margin of their scene
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Rectangle {
    id: back
    readonly property var d: books.press.review
    readonly property bool ro: !!d.ro
    signal leaving()
    color: theme.c.bg
    function finish() { if (d.left) book.confirmDo(books.t.bkClose, d.close, books.t.bkClose, () => { books.press.leaveReview(true); back.leaving() }); else { books.press.leaveReview(true); back.leaving() } }
    function leave() { books.press.leaveReview(false); back.leaving() }
    function many() { if (d.only === "all" && d.many > 20) book.confirmDo(d.all, d.after, books.t.bkYes, () => books.press.takeMany("")); else { list.forceActiveFocus(); books.press.takeMany("") } }
    function step(by) { let i = list.currentIndex + by; while (i >= 0 && i < list.count && books.press.corrections.at(i).head) i += by; if (i >= 0 && i < list.count) { list.currentIndex = i; list.positionViewAtIndex(i, ListView.Contain) } }
    function next() { for (let i = Math.max(0, list.currentIndex); i < list.count; i++) { const r = books.press.corrections.at(i); if (!r.head && !r.done && !r.gone) { list.currentIndex = i; list.positionViewAtIndex(i, ListView.Contain); return } } }
    Keys.onPressed: event => {
        const r = list.currentIndex >= 0 ? books.press.corrections.at(list.currentIndex) : null, k = event.key
        // from the list or from a button of it
        if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier)) return
        if (k === Qt.Key_J || k === Qt.Key_Down) back.step(1); else if (k === Qt.Key_K || k === Qt.Key_Up) back.step(-1); else if (k === Qt.Key_Escape) back.leave()
        else if (r && !r.done && !back.ro && k === Qt.Key_A && !r.gone) { books.press.decide(r.key, true); back.next() } else if (r && !r.done && !back.ro && k === Qt.Key_R) { books.press.decide(r.key, false); back.next() } else return
        event.accepted = true
    }
    onVisibleChanged: if (visible) { list.currentIndex = -1; list.forceActiveFocus(); Qt.callLater(next) }
    ColumnLayout {
        anchors.fill: parent; spacing: 0
        ColumnLayout {
            Layout.fillWidth: true; Layout.leftMargin: 22; Layout.rightMargin: 22; Layout.topMargin: 16; Layout.bottomMargin: 12; spacing: 10
            RowLayout {
                Layout.fillWidth: true; spacing: 10
                OButton { kind: "quiet"; implicitWidth: 36; iconName: "chevronLeft"; iconSize: 15; tip: books.t.bkLeave; onClicked: back.leave() }
                Column { Layout.fillWidth: true; Say { width: parent.width; text: back.d.name || ""; size: 20; font.weight: Font.ExtraBold; elide: Text.ElideMiddle } Say { width: parent.width; text: back.d.sub || ""; muted: true; size: 13.5; wrapMode: Text.WordWrap } }
                OButton { kind: back.d.left ? "quiet" : "primary"; iconName: back.d.left ? "" : "check"; iconSize: 14; text: books.t.bkClose; onClicked: back.finish() }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 6; radius: 3; color: theme.c.hover; Rectangle { height: 6; radius: 3; width: parent.width * (back.d.part || 0); color: theme.c.ok; Behavior on width { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 220 } } } }
            Flow {
                Layout.fillWidth: true; spacing: 6
                Repeater { model: back.d.kinds || []; OButton { required property var modelData; height_: 32; font.pixelSize: 13; kind: back.d.only === modelData.value ? "accent" : "secondary"; text: modelData.text; onClicked: { books.press.onlyKind(modelData.value); list.currentIndex = -1; list.positionViewAtBeginning(); books.press.reviewed() } } }
                OButton { visible: !back.ro && (back.d.many || 0) > 1; height_: 32; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: back.d.all || ""; onClicked: back.many() }
            }
            Repeater { model: back.d.warn || []; RowLayout { required property string modelData; Layout.fillWidth: true; spacing: 8; Icon { name: "info"; size: 15; color: theme.c.muted } Say { Layout.fillWidth: true; text: modelData; size: 13.5; muted: true; wrapMode: Text.WordWrap } } }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.c.line }
        ListView {
            id: list
            objectName: "corrections"
            Layout.fillWidth: true; Layout.fillHeight: true
            topMargin: 14; bottomMargin: 60; spacing: 10; clip: true; boundsBehavior: Flickable.StopAtBounds
            cacheBuffer: 900; reuseItems: false; keyNavigationEnabled: false
            model: books.press.corrections
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            footer: Say { width: list.width; topPadding: 16; horizontalAlignment: Text.AlignHCenter; visible: !back.ro; text: books.t.bkKeys; size: 12.5; muted: true; wrapMode: Text.WordWrap }
            delegate: Item {
                id: line_
                required property var row
                required property int index
                width: list.width; height: held.height
                Loader { id: held; width: Math.min(820, parent.width - 36); anchors.horizontalCenter: parent.horizontalCenter; sourceComponent: line_.row.head ? scene_ : one_; onLoaded: { item.r = Qt.binding(() => line_.row); if (item.at !== undefined) item.at = Qt.binding(() => line_.index === list.currentIndex) } }
            }
        }
    }
    Component {
        id: scene_
        Item {
            property var r: ({})
            property var at
            implicitHeight: 52
            Column { y: 12; width: parent.width - 190; Say { width: parent.width; text: parent.parent.r.head || ""; size: 15; font.weight: Font.Bold; elide: Text.ElideRight } Say { width: parent.width; text: parent.parent.r.sub || ""; size: 13; muted: true; elide: Text.ElideRight } }
            OButton { visible: !back.ro && !!parent.r.many; anchors.right: parent.right; y: 14; kind: "quiet"; height_: 30; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: parent.r.many || ""; onClicked: { list.forceActiveFocus(); books.press.takeMany(parent.r.scene) } }
        }
    }
    Component {
        id: one_
        Surface {
            id: card
            property var r: ({ html: "", kind: "", done: 0 })
            property bool at: false
            implicitHeight: inside.implicitHeight + 28; radius: 10; opacity: r.done ? 0.72 : 1
            Rectangle { anchors.fill: parent; radius: 10; color: "transparent"; border.width: card.at ? 2 : 1; border.color: card.at ? theme.c.action : theme.c.line }
            Column {
                id: inside
                x: 16; y: 14; width: parent.width - 32; spacing: 8
                Say { visible: !!card.r.note; text: card.r.note || ""; size: 12.5; font.weight: Font.DemiBold; muted: true }
                RowLayout { visible: card.r.kind === "say"; width: parent.width; spacing: 10; Say { text: card.r.who || ""; size: 14; font.weight: Font.Bold } Say { Layout.fillWidth: true; text: card.r.when || ""; size: 12.5; muted: true; elide: Text.ElideRight } }
                Text { visible: !!card.r.quote; width: parent.width; textFormat: Text.PlainText; text: "« " + (card.r.quote || "") + " »"; font.family: "Literata"; font.pixelSize: 15; color: theme.c.muted; wrapMode: Text.Wrap }
                Say { visible: card.r.kind === "say"; width: parent.width; text: card.r.text || ""; size: 14.5; wrapMode: Text.Wrap; lineHeight: 1.15 }
                Text { visible: !!card.r.html; width: parent.width; textFormat: Text.StyledText; text: card.r.html || ""; font.family: "Literata"; font.pixelSize: 16; lineHeight: 1.22; color: theme.c.text; wrapMode: Text.Wrap }
                Flow {
                    width: parent.width; spacing: 6
                    component Act: OButton { height_: 30; font.pixelSize: 13 }
                    Say { visible: !!card.r.done; height: 30; verticalAlignment: Text.AlignVCenter; rightPadding: 8; text: (card.r.done > 0 ? "✓  " : "") + (card.r.said || ""); size: 13.5; muted: card.r.done < 0; color: card.r.done > 0 ? theme.c.okInk : theme.c.muted }
                    Act { visible: !!card.r.done && card.r.undo === true && !back.ro; kind: "quiet"; text: books.t.bkBack; onClicked: { const k = card.r.key; list.forceActiveFocus(); books.press.takeBack(k) } }
                    Column { visible: !card.r.done && card.r.gone === true; rightPadding: 8; Say { text: books.t.bkGone; size: 13.5; font.weight: Font.DemiBold } Say { text: books.t.bkGone_s; size: 12.5; muted: true } }
                    Act { visible: !card.r.done && card.r.gone === true && !!card.r.copy; iconName: "copy"; iconSize: 14; text: books.t.copy; onClicked: { books.copyText(card.r.copy); win.toast.show(app.t.copied) } }
                    Act { visible: !card.r.done && card.r.gone !== true && !back.ro; kind: "primary"; text: card.r.kind === "say" ? books.t.bkToMargin : books.t.bkYes; onClicked: { books.press.decide(card.r.key, true); list.forceActiveFocus(); back.next() } }
                    Act { visible: !card.r.done && !back.ro; text: card.r.kind === "say" || card.r.gone === true ? books.t.bkDrop : books.t.bkNo; onClicked: { books.press.decide(card.r.key, false); list.forceActiveFocus(); back.next() } }
                    Act { visible: !card.r.done && card.r.kind !== "title"; kind: "quiet"; text: books.t.toText; onClicked: book.go("write", card.r.scene, card.r.find ? { find: card.r.find } : { at: "start" }) }
                }
            }
        }
    }
}
