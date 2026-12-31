// On the home: the book being written, one click from its last sentence
import QtQuick
import QtQuick.Controls
import "../components"

Item {
    id: resume
    property var d: null
    readonly property bool there: !!d               // without a book, what comes from Python may be undefined as well as null: never compare it to null
    signal chosen(string key, string scene)
    function read() { d = books.enabled && books.resume() || null }
    Component.onCompleted: read()
    onVisibleChanged: if (visible) Qt.callLater(read)      // a moment later: read() decides of visible
    Connections { target: books; function onEnabledChanged() { resume.read() } function onShelfChanged() { if (resume.visible || !resume.d) resume.read() } }
    height: there ? title.height + 10 + card.height : 0
    visible: there
    Say { id: title; text: books.t.bookNow; size: 20; font.weight: Font.Bold; font.letterSpacing: -0.4 }
    AbstractButton {
        id: card
        y: title.height + 10; width: parent.width; height: Math.max(118, words.implicitHeight + 32)
        hoverEnabled: true
        Accessible.name: books.t.bookNow + ", " + (resume.d ? resume.d.title : "")
        onClicked: resume.chosen(resume.d.key, resume.d.scene)
        background: Surface { Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.width: card.visualFocus ? 2 : 1; border.color: card.visualFocus ? theme.c.saffron : card.hovered ? theme.c.action : theme.c.line } }
        contentItem: Item {
            Cover { x: 14; anchors.verticalCenter: parent.verticalCenter; width: 60; small: true; book: resume.d ? resume.d.cover : ({}) }
            Column {
                id: words
                x: 94; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 114 - (go.visible ? go.width + 16 : 0)
                spacing: 2
                Say { width: parent.width; text: resume.d ? resume.d.title : ""; serif: true; size: 20; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Say { width: parent.width; text: resume.d ? resume.d.sub : ""; size: 13.5; muted: true; elide: Text.ElideRight }
                Say { visible: text !== ""; width: parent.width; topPadding: 5; text: resume.d ? resume.d.said : ""; serif: true; size: 16; lineHeight: 1.25; wrapMode: Text.WordWrap; maximumLineCount: 3; elide: Text.ElideRight }
            }
            OButton { id: go; visible: resume.width > 560; anchors.right: parent.right; anchors.rightMargin: 20; anchors.verticalCenter: parent.verticalCenter; height_: 38; iconName: "edit"; iconSize: 16; text: resume.d && resume.d.scene ? books.t.resume : books.t.open; onClicked: card.clicked() }
        }
    }
}
