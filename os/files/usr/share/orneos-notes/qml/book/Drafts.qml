// The drafts: the book kept as it was one day, read again, compared scene by scene with another state, put back in part or whole; and the cuttings beside them
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: drafts
    property var d: ({ rows: [], now: "" })
    property var states: []
    property string a: ""                            // compared: from, to (« »: the book as it is)
    property string b: ""
    property var diff: ({ sum: "", rows: [] })
    property var open_: ({})
    property var cuts: []
    property string reading: ""                      // the key of the one being read
    property var chap: ({ chapters: [], scenes: [] })
    readonly property bool ro: !!d.ro
    readonly property bool wide: width > 1020
    function read() {
        if (!books.key) return
        d = books.drafts.page(); states = books.drafts.states(); cuts = books.cuts()
        if (a && !d.rows.some(r => r.key === a)) a = ""
        if (b && !d.rows.some(r => r.key === b)) b = ""
        if (!a && !b && d.rows.length) a = d.rows[0].key
        if (reading && !d.rows.some(r => r.key === reading)) reading = ""
        if (!reading) compare(); else turn(chap.at || 0)
    }
    function compare() {
        if (!d.rows.length) { diff = { sum: "", rows: [] }; return }
        diff = books.drafts.compare(a, b)
        if (!diff.rows.some(r => open_[r.key])) { const first = diff.rows.find(r => r.state === "changed") || diff.rows[0]; if (first) { const o = {}; o[first.key] = true; open_ = o } }
    }
    function choose(key) { a = key; b = ""; open_ = ({}); compare(); Qt.callLater(() => page.contentY = Math.max(0, Math.min(page.contentHeight - page.height, changes.mapToItem(page.contentItem, 0, 0).y - 16))) }
    function turn(i) { chap = books.drafts.chapter(reading, Math.max(0, i)); }
    function show(key) { reading = key; turn(0); page.contentY = 0 }
    function shut() { reading = ""; read(); page.contentY = 0 }
    function key(event) {
        if (!reading) return false
        if (event.key === Qt.Key_Escape) { shut(); return true }
        return false
    }
    function keep() { book.ask(books.t.drKeep, books.drafts.nextName(), books.t.drName, v => books.drafts.keep(v), true) }
    Component.onCompleted: { books.flush(); read(); books.readers.load(false) }
    Connections { target: books; function onChanged() { soon.restart() } }
    Connections { target: books.readers; function onChanged() { soon.restart() } }
    Timer { id: soon; interval: 150; onTriggered: drafts.read() }
    Shortcut { sequence: "Left"; enabled: drafts.visible && drafts.reading !== "" && (drafts.chap.at || 0) > 0; onActivated: { drafts.turn(drafts.chap.at - 1); page.contentY = 0 } }
    Shortcut { sequence: "Right"; enabled: drafts.visible && drafts.reading !== "" && (drafts.chap.at || 0) < drafts.chap.chapters.length - 1; onActivated: { drafts.turn(drafts.chap.at + 1); page.contentY = 0 } }
    FileDialog { id: saver; property string of; fileMode: FileDialog.SaveFile; defaultSuffix: "md"; onAccepted: books.drafts.export(of, String(selectedFile)) }
    function menu(item, r) {
        chooser.show(item, [{ icon: "book", text: books.t.drRead, run: () => show(r.key) }, { icon: "split", text: books.t.drCompare, run: () => choose(r.key) }, ro ? null : { icon: "people", text: books.t.drInvite, run: () => book.invite(0, r.key) },
            { icon: "download", text: books.t.export, run: () => { saver.of = r.key; saver.currentFile = "file:" + encodeURIComponent(books.drafts.fileName(r.key)); saver.open() } }, ro ? null : { line: true }, ro ? null : { icon: "edit", text: books.t.drRename, run: () => book.ask(books.t.drRename, r.name, books.t.drName, v => books.drafts.rename(r.key, v)) },
            ro ? null : { icon: "undo", text: books.t.drTakeAll, sub: books.t.drTakeAll_s, run: () => book.confirmDo(books.say("drAllAsk", { t: r.name }), books.t.drAllSay, books.t.drTakeAll, () => books.drafts.takeAll(r.key)) },
            ro ? null : { icon: "trash", text: books.t.drDelete, danger: true, run: () => { if (r.given) book.confirm(books.t.drDelete, books.t.drUsed, books.t["delete"], () => books.drafts.drop(r.key)); else books.drafts.drop(r.key) } }])
    }
    Choose { id: chooser; implicitWidth: 320 }

    Flickable {
        id: page
        objectName: "draftsPage"
        anchors.fill: parent
        contentHeight: body.height + 90; clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Column {
            id: body
            readonly property real side: page.width < 700 ? 16 : 36
            x: Math.max(side, (page.width - 1120) / 2); y: 24
            width: Math.min(1120, page.width - 2 * side)
            spacing: 18
            RowLayout {
                visible: !drafts.reading
                width: parent.width
                Say { Layout.fillWidth: true; text: books.t.drTitle; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6 }
                OButton { visible: !drafts.ro && drafts.d.rows.length > 0; kind: "primary"; iconName: "flag"; iconSize: 15; text: books.t.drKeep; onClicked: drafts.keep() }
            }
            GridLayout {
                visible: !drafts.reading
                width: parent.width
                columns: drafts.wide ? 2 : 1; columnSpacing: 20; rowSpacing: 18
                ColumnLayout {
                    Layout.fillWidth: true; Layout.preferredWidth: 700; Layout.alignment: Qt.AlignTop; spacing: 18
                    Panel {
                        visible: !drafts.d.rows.length
                        Layout.fillWidth: true; implicitHeight: height; title: books.t.drNone
                        Say { width: parent.width; text: books.t.drNone_s; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.25 }
                        OButton { visible: !drafts.ro; kind: "primary"; iconName: "flag"; iconSize: 15; text: books.t.drKeep; onClicked: drafts.keep() }
                    }
                    // a line in time: the book as it is, then each draft
                    Panel {
                        visible: drafts.d.rows.length > 0
                        Layout.fillWidth: true; implicitHeight: height; gap: 0
                        Repeater {
                            model: drafts.d.rows.length ? [{ key: "", name: books.t.drNow, sub: drafts.d.now }].concat(drafts.d.rows) : []
                            Item {
                                id: line
                                required property var modelData
                                required property int index
                                width: parent.width; height: Math.max(60, said.implicitHeight + 24)
                                Rectangle { x: 6; y: line.index ? 0 : 26; width: 2; height: line.index === drafts.d.rows.length ? 26 : parent.height; color: theme.c.line }
                                Rectangle { y: 19; width: 14; height: 14; radius: 7; color: line.index ? theme.c.card : theme.c.saffron; border.width: 2.5; border.color: line.index ? line.modelData.key === drafts.a && !drafts.b ? theme.c.action : theme.c.muted : theme.c.saffron }
                                Column { id: said; x: 30; y: 13; width: parent.width - 30 - acts.width - 12; spacing: 1; Say { width: parent.width; text: line.modelData.name; size: 15; font.weight: Font.Bold; elide: Text.ElideRight } Say { width: parent.width; text: line.modelData.sub; size: 13; muted: true; wrapMode: Text.WordWrap } }
                                Row { id: acts; visible: line.modelData.key !== ""; anchors.right: parent.right; y: 14; spacing: 4; OButton { visible: body.width > 620; kind: "quiet"; height_: 30; font.pixelSize: 13; text: books.t.drRead; onClicked: drafts.show(line.modelData.key) } OButton { visible: body.width > 620; kind: line.modelData.key === drafts.a && !drafts.b ? "accent" : "secondary"; height_: 30; font.pixelSize: 13; text: books.t.drCompare; onClicked: drafts.choose(line.modelData.key) } OButton { id: dots; kind: "quiet"; height_: 30; implicitWidth: 32; iconName: "more"; iconSize: 15; tip: books.t.more; onClicked: drafts.menu(dots, line.modelData) } }
                            }
                        }
                    }
                    // what has changed
                    Column {
                        id: changes
                        visible: drafts.d.rows.length > 0
                        Layout.fillWidth: true; spacing: 12
                        Flow {
                            width: parent.width; spacing: 10
                            Say { text: books.t.drChanged; size: 19; font.weight: Font.Bold; height: 38; verticalAlignment: Text.AlignVCenter; rightPadding: 10 }
                            Say { text: books.t.drFrom; muted: true; height: 38; verticalAlignment: Text.AlignVCenter }
                            OComboBox { width: 170; model: drafts.states; currentIndex: drafts.states.findIndex(s => s.value === drafts.a); Accessible.name: books.t.drFrom; onActivated: i => { drafts.a = drafts.states[i].value; drafts.compare() } }
                            Say { text: books.t.drTo; muted: true; height: 38; verticalAlignment: Text.AlignVCenter }
                            OComboBox { width: 170; model: drafts.states; currentIndex: drafts.states.findIndex(s => s.value === drafts.b); Accessible.name: books.t.drTo; onActivated: i => { drafts.b = drafts.states[i].value; drafts.compare() } }
                        }
                        Say { width: parent.width; text: drafts.diff.sum; muted: true; wrapMode: Text.WordWrap }
                        Repeater {
                            model: drafts.diff.rows
                            Panel {
                                id: one
                                required property var modelData
                                readonly property bool on: !!drafts.open_[modelData.key]
                                width: changes.width; gap: 10
                                AbstractButton {
                                    id: head
                                    width: parent.width; height: names.implicitHeight + 6
                                    hoverEnabled: true
                                    Accessible.name: one.modelData.tagSaid + ", " + one.modelData.name
                                    onClicked: { const o = Object.assign({}, drafts.open_); o[one.modelData.key] = !one.on; drafts.open_ = o }
                                    background: Rectangle { visible: head.visualFocus; anchors.fill: parent; anchors.margins: -5; radius: 7; color: "transparent"; border.width: 2; border.color: theme.c.saffron }
                                    contentItem: Item {
                                        Rectangle { id: tag; y: 3; width: word.implicitWidth + 16; height: 24; radius: 6; readonly property string ink: ({ changed: "safran", "new": "vdg", gone: "prune", moved: "teal" })[one.modelData.tag]; color: Ink.tint(theme, ink); Say { id: word; anchors.centerIn: parent; text: one.modelData.tagSaid; size: 12.5; font.weight: Font.DemiBold; color: Ink.ink(theme, tag.ink) } }
                                        Column { id: names; x: tag.width + 12; width: parent.width - x - 100; Say { width: parent.width; text: one.modelData.name; size: 15; font.weight: Font.DemiBold; elide: Text.ElideRight; font.underline: head.hovered } Say { width: parent.width; text: one.modelData.where; size: 12.5; muted: true; elide: Text.ElideRight } }
                                        Say { anchors.right: arrow.left; anchors.rightMargin: 12; y: 6; text: one.modelData.delta; mono: true; size: 12.5; muted: true }
                                        Icon { id: arrow; anchors.right: parent.right; y: 8; name: one.on ? "chevronDown" : "chevronRight"; size: 14; color: theme.c.muted }
                                    }
                                }
                                Loader {
                                    width: parent.width; active: one.on; visible: active
                                    sourceComponent: Column {
                                        spacing: 10
                                        readonly property var parts: one.modelData.state === "same" ? [] : books.drafts.changes(drafts.a, drafts.b, one.modelData.key)
                                        Say { visible: !parent.parts.length; width: parent.width; text: books.t.drOnlyMoved; muted: true; wrapMode: Text.WordWrap }
                                        Repeater {
                                            model: parent.parts
                                            Rectangle {
                                                required property var modelData
                                                readonly property bool gone: modelData.kind === "gone"
                                                readonly property bool fresh: modelData.kind === "new"
                                                width: parent.width; height: p.implicitHeight + (gone || fresh ? 12 : 0); radius: 5
                                                color: gone ? Qt.alpha(theme.c.danger, 0.1) : fresh ? Qt.alpha(theme.c.ok, 0.13) : "transparent"
                                                Text { id: p; x: parent.gone || parent.fresh ? 10 : 0; y: parent.gone || parent.fresh ? 6 : 0; width: parent.width - 2 * x; wrapMode: Text.Wrap; textFormat: parent.modelData.kind === "skip" ? Text.PlainText : Text.StyledText; text: parent.modelData.text; font.family: parent.modelData.kind === "skip" ? "Schibsted Grotesk" : "Literata"; font.pixelSize: parent.modelData.kind === "skip" ? 13 : 16; font.strikeout: parent.gone; lineHeight: 1.2; color: parent.modelData.kind === "skip" ? theme.c.muted : theme.c.text }
                                            }
                                        }
                                        Flow { width: parent.width; spacing: 6; OButton { visible: one.modelData.take; height_: 30; font.pixelSize: 13; iconName: "undo"; iconSize: 14; text: books.t.drTake; onClicked: books.drafts.take(drafts.a, one.modelData.key) } OButton { visible: one.modelData.open; kind: "quiet"; height_: 30; font.pixelSize: 13; text: books.t.drOpen; onClicked: book.go("write", one.modelData.key, { at: "start" }) } }
                                    }
                                }
                            }
                        }
                    }
                }
                // the cuttings
                Panel {
                    Layout.fillWidth: true; Layout.preferredWidth: 380; Layout.alignment: Qt.AlignTop; implicitHeight: height
                    title: books.t.bookCuts
                    Say { width: parent.width; text: drafts.cuts.length ? books.t.drCuts_s : books.t.cutsEmpty; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                    Repeater {
                        model: drafts.cuts
                        Column {
                            id: cut
                            required property var modelData
                            width: parent.width; spacing: 6; topPadding: 6
                            Rectangle { width: parent.width; height: 1; color: theme.c.line }
                            Say { width: parent.width; topPadding: 6; text: cut.modelData.text.replace(/[*_~]/g, ""); serif: true; size: 15; lineHeight: 1.25; wrapMode: Text.Wrap; maximumLineCount: 6; elide: Text.ElideRight }
                            Say { width: parent.width; text: cut.modelData.sub; size: 12.5; muted: true; wrapMode: Text.WordWrap }
                            Flow { visible: !drafts.ro; width: parent.width; spacing: 5; OButton { visible: cut.modelData.there; height_: 28; font.pixelSize: 13; text: books.t.drBackAt; onClicked: books.putIn(cut.modelData.key, cut.modelData.scene) } OButton { id: where; kind: cut.modelData.there ? "quiet" : "secondary"; height_: 28; font.pixelSize: 13; text: books.t.drBackIn; onClicked: chooser.show(where, books.scenes().map(s => ({ text: s.text, run: () => books.putIn(cut.modelData.key, s.key) }))) } OButton { kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "trash"; iconSize: 14; tip: books.t["delete"]; onClicked: books.dropCut(cut.modelData.key) } }
                        }
                    }
                }
            }
            // ---- one of them, read
            Column {
                visible: drafts.reading !== ""
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(820, parent.width); spacing: 16
                Flow {
                    width: parent.width; spacing: 10
                    OButton { kind: "quiet"; iconName: "chevronLeft"; iconSize: 14; text: books.t.drBackTo; onClicked: drafts.shut() }
                    Say { height: 38; verticalAlignment: Text.AlignVCenter; text: drafts.chap.name || ""; size: 15; font.weight: Font.Bold }
                    OComboBox { visible: drafts.chap.chapters.length > 1; width: 280; model: drafts.chap.chapters; currentIndex: drafts.chap.at || 0; Accessible.name: books.t.drChapters; onActivated: i => { drafts.turn(i); page.contentY = 0 } }
                }
                Surface {
                    width: parent.width; height: sheet.implicitHeight + 88; radius: 10
                    Column {
                        id: sheet
                        readonly property real inset: parent.width < 560 ? 22 : 64
                        x: inset; y: 44; width: parent.width - 2 * inset; spacing: 12
                        Say { visible: text !== ""; text: drafts.chap.part || ""; mono: true; size: 13; muted: true }
                        Say { visible: text !== ""; text: drafts.chap.number || ""; mono: true; size: 13; muted: true }
                        Say { visible: text !== ""; width: parent.width; text: drafts.chap.title || ""; serif: true; size: 31; font.weight: Font.DemiBold; wrapMode: Text.Wrap; bottomPadding: 12 }
                        Say { visible: !drafts.chap.scenes.length; width: parent.width; text: books.t.drEmptyCh; muted: true; wrapMode: Text.WordWrap }
                        Repeater {
                            model: drafts.chap.scenes
                            Column {
                                id: scene
                                required property var modelData
                                required property int index
                                width: sheet.width; spacing: 10
                                Say { visible: scene.index > 0; width: parent.width; horizontalAlignment: Text.AlignHCenter; text: "* * *"; serif: true; size: 17; muted: true; topPadding: 8; bottomPadding: 8 }
                                Repeater { model: scene.modelData; Column { id: piece; required property var modelData; width: scene.width; TextEdit { visible: !!piece.modelData.text; width: parent.width; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.MarkdownText; text: visible ? piece.modelData.text : ""; font.family: "Literata"; font.pixelSize: 18; color: theme.c.body; selectionColor: theme.c.tint; selectedTextColor: theme.c.text } Image { visible: !!piece.modelData.image; width: Math.min(parent.width, implicitWidth); fillMode: Image.PreserveAspectFit; source: piece.modelData.image; asynchronous: true } } }
                            }
                        }
                    }
                }
                RowLayout { visible: drafts.chap.chapters.length > 1; width: parent.width; OButton { visible: (drafts.chap.at || 0) > 0; iconName: "chevronLeft"; iconSize: 13; text: books.t.drPrev; onClicked: { drafts.turn(drafts.chap.at - 1); page.contentY = 0 } } Item { Layout.fillWidth: true } OButton { visible: (drafts.chap.at || 0) < drafts.chap.chapters.length - 1; iconName: "chevronRight"; iconSize: 13; text: books.t.drNext; onClicked: { drafts.turn(drafts.chap.at + 1); page.contentY = 0 } } }
            }
        }
    }
}
