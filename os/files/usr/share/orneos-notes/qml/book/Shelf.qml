// The shelf: every book as its cover, the last one written first
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: shelf
    property var list: []
    readonly property bool blank: !list.length
    function read() { if (visible) list = books.shelf() }
    onVisibleChanged: { read(); if (visible) books.share.look() }
    Component.onCompleted: { read(); if (visible) books.share.look() }
    Connections { target: books; function onShelfChanged() { shelf.read() } function onEnabledChanged() { shelf.read() } }
    Flickable {
        anchors.fill: parent
        contentHeight: all.height + 90
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Column {
            id: all
            readonly property real side: book.compact ? 18 : 40
            x: Math.max(side, (parent.width - 1180) / 2); y: 26
            width: Math.min(1180, parent.width - 2 * side)
            spacing: 26
            RowLayout {
                width: parent.width; spacing: 8
                OButton { visible: book.compact; kind: "quiet"; implicitWidth: 36; iconName: "sidebar"; tip: app.t.folders; onClicked: book.foldersRequested() }
                Say { Layout.fillWidth: true; text: books.t.yourBooks; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; elide: Text.ElideRight }
                OButton { height_: 38; iconName: "upload"; iconSize: 16; text: all.width > 560 ? books.t.importBook : ""; tip: text ? "" : books.t.importBook; onClicked: book.importInto("") }
                OButton { height_: 38; kind: "primary"; iconName: "plus"; iconSize: 16; text: all.width > 420 ? books.t.newBook : ""; tip: text ? "" : books.t.newBook; onClicked: book.newBook() }
            }
            // the books others invite one to write in
            Column {
                visible: books.share.invites.length > 0
                width: parent.width; spacing: 12
                Repeater {
                    model: books.share.invites
                    Panel {
                        id: asked
                        required property var modelData
                        width: Math.min(640, parent.width)
                        RowLayout {
                            width: parent.width; spacing: 18
                            Cover { Layout.alignment: Qt.AlignTop; implicitWidth: 74; width: 74; small: true; book: asked.modelData.cover }
                            Column {
                                Layout.fillWidth: true; spacing: 5
                                Say { width: parent.width; text: asked.modelData.title; size: 17; font.weight: Font.Bold; wrapMode: Text.WordWrap }
                                Say { width: parent.width; text: asked.modelData.sub; size: 14; muted: true; wrapMode: Text.WordWrap }
                                Flow { width: parent.width; topPadding: 8; spacing: 6; OButton { kind: "primary"; height_: 34; text: books.t.invitedYes; onClicked: books.share.accept(asked.modelData.id) } OButton { kind: "quiet"; height_: 34; text: books.t.invitedNo; onClicked: books.share.refuse(asked.modelData.id) } }
                            }
                        }
                    }
                }
            }
            Row {
                visible: shelf.blank
                width: parent.width; spacing: 40
                Column { width: Math.min(420, parent.width - (all.width > 640 ? 220 : 0)); spacing: 12; topPadding: 30; Say { width: parent.width; text: books.t.shelfEmpty; size: 24; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { width: parent.width; text: books.t.shelfEmpty_s; size: 16; muted: true; lineHeight: 1.35; wrapMode: Text.WordWrap } }
                Blank { visible: all.width > 640; width: 170 }
            }
            Grid {
                id: grid
                visible: !shelf.blank
                width: parent.width
                readonly property int across: Math.max(2, Math.floor((width + 26) / 200))
                columns: across; columnSpacing: 26; rowSpacing: 34
                readonly property real cell: (width - 26 * (across - 1)) / across
                Repeater {
                    model: shelf.list
                    AbstractButton {
                        id: one
                        required property var modelData
                        width: grid.cell; height: under.y + under.height
                        hoverEnabled: true
                        Accessible.name: modelData.title + ", " + modelData.sub
                        onClicked: book.open(modelData.key, "today")
                        contentItem: Item {
                            Cover { id: cover; width: parent.width; y: one.hovered && Qt.styleHints.reduceMotion !== true ? -5 : 0; book: one.modelData.cover; Behavior on y { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } } }
                            Rectangle { visible: one.visualFocus; width: cover.width + 8; height: cover.height + 8; x: -4; y: -4; radius: 7; color: "transparent"; border.width: 2; border.color: theme.c.saffron }
                            Column {
                                id: under
                                y: cover.width * 1.5 + 14; width: parent.width; spacing: 2
                                Say { width: parent.width - 34; text: one.modelData.title; size: 16; font.weight: Font.Bold; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight }
                                Say { width: parent.width; text: one.modelData.sub; size: 13.5; muted: true; wrapMode: Text.WordWrap }
                                Item { visible: one.modelData.part >= 0; width: parent.width; height: 13; Rectangle { y: 7; width: parent.width; height: 4; radius: 2; color: theme.c.line; Rectangle { width: parent.width * Math.max(0, one.modelData.part); height: 4; radius: 2; color: theme.c.action } } }
                            }
                            OButton { id: dots; anchors.right: parent.right; y: under.y - 5; opacity: one.hovered || hovered || visualFocus ? 1 : 0; kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "more"; tip: books.t.more; onClicked: book.menuOf(dots, one.modelData.key, one.modelData.readonly) }
                        }
                    }
                }
                Blank { width: grid.cell }
            }
        }
    }
    component Blank: AbstractButton {
        id: blank
        height: width * 1.5
        hoverEnabled: true
        Accessible.name: books.t.newBook
        onClicked: book.newBook()
        background: Canvas {
            property color k: blank.hovered || blank.visualFocus ? theme.c.action : theme.c.line
            onKChanged: requestPaint(); onWidthChanged: requestPaint()
            onPaint: { const x = getContext("2d"); x.reset(); x.strokeStyle = k; x.lineWidth = 1.5; x.setLineDash([5, 4]); x.beginPath(); x.roundedRect(1, 1, width - 2, height - 2, 5, 5); x.stroke() }
        }
        contentItem: Item { Column { anchors.centerIn: parent; spacing: 8; Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "plus"; size: 22; color: blank.hovered ? theme.c.action : theme.c.muted } Say { text: books.t.newBook; size: 14; font.weight: Font.DemiBold; color: blank.hovered ? theme.c.action : theme.c.muted } } }
    }
}
