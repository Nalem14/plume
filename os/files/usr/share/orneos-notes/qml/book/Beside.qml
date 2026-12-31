// The card of a scene beside the plan or the time
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: beside
    property string scene: ""
    property var d: ({})
    signal closed()
    visible: scene !== "" && books.key !== ""
    function show(key, name) { books.flush(); scene = key; if (name) Qt.callLater(card.focusName) }
    Rectangle { anchors.fill: parent; color: theme.c.card }
    Rectangle { width: 1; height: parent.height; color: theme.c.line }
    ColumnLayout {
        anchors.fill: parent; anchors.leftMargin: 1
        spacing: 0
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 20; Layout.rightMargin: 10; Layout.preferredHeight: 56
            Say { Layout.fillWidth: true; text: card.d.number ? books.say("chapterN", { n: card.d.number }) : ""; mono: true; size: 13; muted: true; elide: Text.ElideRight }
            OButton { height_: 30; iconName: "edit"; iconSize: 15; font.pixelSize: 13; text: books.t.openText; onClicked: book.go("write", beside.scene, { at: "start" }) }
            OButton { kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "close"; iconSize: 13; tip: books.t.close; onClicked: { beside.scene = ""; beside.closed() } }
        }
        Flickable {
            Layout.fillWidth: true; Layout.fillHeight: true
            contentHeight: card.implicitHeight + 40
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            SceneCard { id: card; x: 20; width: parent.width - 40; scene: beside.scene }
        }
    }
}
