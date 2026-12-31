// The versions the cloud kept of one scene, read and put back without leaving the book
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: old
    property string scene; property string note
    property var list: null
    property string at: ""
    property string said: ""
    property string raw: ""
    width: Math.min(820, parent ? parent.width - 48 : 820)
    function start(key) { books.flush(); const c = books.card(key); scene = key; note = c.note; title = books.say("versionsOf", { t: c.shown }); list = null; at = ""; raw = ""; said = ""; open(); notes.loadVersions(note) }
    Connections {
        target: notes; enabled: old.opened
        function onVersionsReady(key, rows) { if (key === old.note) old.list = rows }
        function onVersionReady(key, href, text) { if (key === old.note && href === old.at) { old.raw = text; const v = books.version(text); old.said = v.text; words.text = v.words } }
    }
    RowLayout {
        Layout.fillWidth: true; Layout.preferredHeight: Math.min(460, (old.parent ? old.parent.height : 700) - 230)
        spacing: 18
        ListView {
            Layout.preferredWidth: 210; Layout.fillHeight: true
            clip: true; model: old.list || []
            delegate: AbstractButton { id: one; required property var modelData; width: ListView.view.width; height: 42; hoverEnabled: true; Accessible.name: modelData.when; onClicked: { old.at = modelData.href; old.raw = ""; old.said = ""; words.text = ""; notes.loadVersion(old.note, modelData.href) } background: Rectangle { radius: 7; color: old.at === one.modelData.href ? theme.c.tint : one.hovered ? theme.c.hover : "transparent"; border.width: one.visualFocus ? 2 : 0; border.color: theme.c.saffron } contentItem: Say { leftPadding: 10; text: one.modelData.when; size: 13.5; font.weight: Font.Medium; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight } }
            Say { visible: old.list !== null && !old.list.length; width: parent.width; text: books.t.versionsEmpty; muted: true; wrapMode: Text.WordWrap }
            OrnisThinking { visible: false }
            Skeleton { visible: old.list === null; width: parent.width; height: 120; rows: 3 }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: theme.c.line }
        Flickable {
            Layout.fillWidth: true; Layout.fillHeight: true
            contentHeight: read.height + 20; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column { id: read; width: parent.width - 14; spacing: 10; Say { visible: old.at === ""; width: parent.width; text: books.t.versionPick; muted: true; wrapMode: Text.WordWrap } Say { id: words; size: 13; muted: true } Say { width: parent.width; text: old.said; serif: true; size: 16.5; lineHeight: 1.35; wrapMode: Text.Wrap } }
        }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.close; onClicked: old.close() }, OButton { visible: !book.ro; kind: "primary"; enabled: old.raw !== ""; text: books.t.versionBack; onClicked: { old.close(); books.versionBack(old.scene, old.raw) } }]
}
