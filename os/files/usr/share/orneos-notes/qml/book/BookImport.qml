// A manuscript becomes a book: the files are read here, the chapters and the scenes shown before anything is made
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"

ODialog {
    id: imp
    property string into: ""
    property string step: "drop"                      // drop | reading | see
    property string why: ""
    property var d: ({ rows: [], chapters: [], scenes: [] })
    property var tree: ({ rows: [] })
    title: into ? books.t.impInto : books.t.importBook
    width: Math.min(660, parent ? parent.width - 48 : 660)
    function start(key, paths) { into = key; why = ""; step = "drop"; open(); if (paths && paths.length) take(paths) }
    function take(paths) { step = "reading"; books.read(paths.map(String)) }
    function recut() { tree = books.recut(d.chapters[chapters.currentIndex].value, d.scenes[scenes.currentIndex].value) }
    function make() {
        const made = books.bring(d.chapters[chapters.currentIndex].value, d.scenes[scenes.currentIndex].value, name.text, author.text, into)
        close()
        if (made.scene) book.open(made.key, "write", made.scene, { at: "start", focus: false }); else book.open(made.key, "today")
    }
    Connections {
        target: books; enabled: imp.visible
        function onReadDone(found) {
            imp.d = found; imp.tree = found; imp.step = "see"
            name.text = found.title; author.text = found.author
            chapters.currentIndex = Math.max(0, found.chapters.findIndex(x => x.value === found.chapter)); scenes.currentIndex = Math.max(0, found.scenes.findIndex(x => x.value === found.scene))
        }
        function onReadFailed(message) { imp.why = message; imp.step = "drop" }
    }
    FileDialog { id: files; fileMode: FileDialog.OpenFiles; nameFilters: ["Word, OpenDocument, RTF, ePub, Markdown, HTML, zip (*.docx *.docm *.odt *.rtf *.epub *.md *.markdown *.txt *.html *.htm *.zip)"]; onAccepted: imp.take(selectedFiles) }
    FolderDialog { id: folder; onAccepted: imp.take([selectedFolder]) }
    Say { visible: imp.step === "drop" && imp.why !== ""; Layout.fillWidth: true; text: imp.why; color: theme.c.danger; size: 14; wrapMode: Text.WordWrap }
    Rectangle {
        visible: imp.step === "drop"
        Layout.fillWidth: true; Layout.preferredHeight: 210
        radius: 10; color: drop.containsDrag ? theme.c.tint : theme.c.hover; border.width: drop.containsDrag ? 2 : 1; border.color: drop.containsDrag ? theme.c.action : theme.c.line
        DropArea { id: drop; anchors.fill: parent; keys: ["text/uri-list"]; onDropped: event => { const list = event.urls.map(String); event.accept(); Qt.callLater(() => imp.take(list)) } }
        Column {
            anchors.centerIn: parent; width: parent.width - 40; spacing: 8
            Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "upload"; size: 26; color: theme.c.muted }
            Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: books.t.impDrop; size: 16; font.weight: Font.Bold; wrapMode: Text.WordWrap }
            Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: books.t.impDrop_s; size: 13.5; muted: true; wrapMode: Text.WordWrap }
            Flow { anchors.horizontalCenter: parent.horizontalCenter; width: Math.min(parent.width, a.width + b.width + 8); spacing: 8; topPadding: 6; OButton { id: a; kind: "primary"; text: books.t.chooseFile; onClicked: files.open() } OButton { id: b; text: books.t.impScriv; onClicked: folder.open() } }
        }
    }
    Say { visible: imp.step === "drop"; Layout.fillWidth: true; text: books.t.impKept; muted: true; size: 13.5; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    RowLayout { visible: imp.step === "reading"; Layout.fillWidth: true; Layout.preferredHeight: 120; spacing: 12; BusyIndicator { running: imp.step === "reading"; implicitWidth: 28; implicitHeight: 28 } Say { Layout.fillWidth: true; text: books.t.reading; muted: true } }
    ColumnLayout {
        visible: imp.step === "see"
        Layout.fillWidth: true; spacing: 12
        RowLayout {
            visible: !imp.into
            Layout.fillWidth: true; spacing: 14
            ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 5; Say { text: books.t.title; size: 13; font.weight: Font.DemiBold; muted: true } OTextField { id: name; Layout.fillWidth: true; placeholderText: books.t.titlePhBook; Accessible.name: books.t.title; maximumLength: 200 } }
            ColumnLayout { Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 5; Say { text: books.t.author; size: 13; font.weight: Font.DemiBold; muted: true } OTextField { id: author; Layout.fillWidth: true; Accessible.name: books.t.author; maximumLength: 150 } }
        }
        Row { spacing: 0; Say { text: imp.tree.words || ""; size: 15; font.weight: Font.Bold } Say { text: imp.tree.sum ? ", " + imp.tree.sum : ""; size: 15 } }
        GridLayout {
            Layout.fillWidth: true; columns: 2; columnSpacing: 12; rowSpacing: 8
            Say { text: books.t.impChapters; size: 14.5; font.weight: Font.DemiBold }
            OComboBox { id: chapters; Layout.fillWidth: true; Layout.maximumWidth: 340; Layout.alignment: Qt.AlignRight; model: imp.d.chapters; Accessible.name: books.t.impChapters; onActivated: imp.recut() }
            Say { text: books.t.impScenes; size: 14.5; font.weight: Font.DemiBold }
            OComboBox { id: scenes; Layout.fillWidth: true; Layout.maximumWidth: 340; Layout.alignment: Qt.AlignRight; model: imp.d.scenes; Accessible.name: books.t.impScenes; onActivated: imp.recut() }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 250
            radius: 8; color: "transparent"; border.width: 1; border.color: theme.c.line
            ListView {
                anchors.fill: parent; anchors.margins: 1; leftMargin: 14; rightMargin: 14; topMargin: 4; bottomMargin: 8
                clip: true; boundsBehavior: Flickable.StopAtBounds
                model: imp.tree.rows
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                delegate: Item {
                    id: row
                    required property var modelData
                    required property int index
                    width: ListView.view.width - 28; height: modelData.part ? 34 : modelData.said ? 52 : 36
                    Say { visible: !!row.modelData.part; y: 13; width: parent.width; text: row.modelData.part; size: 13; font.weight: Font.Bold; muted: true; elide: Text.ElideRight }
                    Rectangle { visible: !row.modelData.part && row.index > 0; width: parent.width; height: 1; color: theme.c.line }
                    Say { visible: !row.modelData.part; y: 10; text: row.modelData.n || ""; mono: true; size: 12; muted: true }
                    Column { visible: !row.modelData.part; x: 32; y: 6; width: parent.width - 32 - n.width - 10; Say { width: parent.width; text: row.modelData.title; size: 15; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: row.modelData.said; size: 13.5; muted: true; elide: Text.ElideRight } }
                    Say { id: n; visible: !row.modelData.part; anchors.right: parent.right; y: 10; text: row.modelData.words; mono: true; size: 12; muted: true }
                }
            }
        }
        Say { visible: text !== ""; Layout.fillWidth: true; text: imp.tree.left || ""; muted: true; size: 13.5; wrapMode: Text.WordWrap }
    }
    footer: [OButton { visible: imp.step === "see"; kind: "quiet"; text: books.t.back; onClicked: { imp.why = ""; imp.step = "drop" } }, Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: imp.close() }, OButton { visible: imp.step === "see"; kind: "primary"; iconName: "book"; iconSize: 16; enabled: !!imp.tree.ok; text: imp.into ? books.t.impAdd : books.t.impMake; onClicked: imp.make() }]
}
