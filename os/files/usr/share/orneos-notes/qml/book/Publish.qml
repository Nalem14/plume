// « Publier »: the formats at the left with the pages around the text and the publisher's file; the book as it will come out in the middle; how it is made, what to look at before it
// goes, and the file at the right
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: press
    readonly property var formats: [["print", "book"], ["epub", "books"], ["ms", "text"], ["word", "edit"], ["files", "folder"]]
    readonly property var file: [["synopsis", "text"], ["back", "book"], ["letter", "mail"], ["sending", "send"]]
    property string fmt: { const v = books.view.pub || "print"; return ["print", "epub", "ms", "word", "files", "around", "synopsis", "back", "letter", "sending"].indexOf(v) >= 0 ? v : "print" }
    readonly property bool sided: ["print", "epub", "ms", "word", "files"].indexOf(fmt) >= 0
    readonly property bool narrow: width < 1060       // the settings under the pages
    readonly property bool slim: width < 760          // the formats as a line above
    readonly property bool ro: !!books.head.readonly
    readonly property bool reviewing: !!books.press.review.name
    property var said: ({})
    property var checks: []
    property var info: null                           // of the pages: {count, sheets}
    property string making: ""
    property string waiting: ""
    property bool more: false
    function choose(k) { fmt = k; books.setView("pub", k === "print" ? null : k); read() }
    function read() { said = books.press.left(); checks = books.press.checks(); waiting = books.press.waiting() }
    function again() { read(); if (stage.item && stage.item.set) stage.item.set(); if (stage.item && stage.item.read) stage.item.read() }
    function key(event) { if (reviewing && event.key === Qt.Key_Escape) { corrections.leave(); return true } return false }
    function save(which) { saver.which = which; saver.currentFile = "file:" + encodeURIComponent(books.press.fileName(which)); saver.open() }
    // the drawn cover becomes a picture first
    function make(which, path) {
        making = which + (path ? "" : ":drive")
        const drawn = which === "epub" || which === "cover" ? books.press.coverPath() : ""
        if (!drawn) { books.press.make(which, path, which === "epub" || which === "cover" ? books.press.ownCover() : ""); return }
        big.active = true
        big.item.grabToImage(r => { r.saveToFile(drawn); big.active = false; books.press.make(which, path, "file:" + drawn) }, Qt.size(1600, 2400))
    }
    Loader { id: big; active: false; x: -5000; sourceComponent: Component { Cover { width: 800; height: 1200; small: true; flat: true; book: books.head.cover || ({}) } } }
    FileDialog { id: saver; property string which; fileMode: FileDialog.SaveFile; defaultSuffix: currentFile.toString().split(".").pop(); onAccepted: press.make(which, String(selectedFile)) }
    FileDialog { id: opener; nameFilters: ["Word (*.docx)"]; onAccepted: books.press.openWord(String(selectedFile)) }
    Component.onCompleted: { books.flush(); read() }
    Component.onDestruction: if (reviewing) books.press.leaveReview(false)
    Connections { target: books.press; function onChanged() { press.said = books.press.left(); if (stage.item && stage.item.set) stage.item.set(); if (stage.item && stage.item.read) stage.item.read() } function onLaid(r) { press.info = r } function onMade(which, ok, path) { press.making = "" } function onReviewed() { if (press.reviewing) win.toast.drop(books.t.bkReading); press.waiting = books.press.waiting() } }
    Connections { target: books; function onChanged() { if (!press.reviewing) soon.restart() } }
    Timer { id: soon; interval: 900; onTriggered: press.again() }

    component FormatLine: AbstractButton {
        id: f
        property string which
        property string iconName
        readonly property bool on: press.fmt === which
        width: parent ? parent.width : 0; height: 52; hoverEnabled: true
        text: books.t["fmt_" + which] || books.t["pg_" + which] || ""
        Accessible.selected: on
        onClicked: press.choose(which)
        background: Item { Surface { anchors.fill: parent; radius: 8; visible: f.on } Rectangle { anchors.fill: parent; radius: 8; visible: !f.on; color: f.hovered ? Qt.alpha(theme.c.text, 0.05) : "transparent" } Rectangle { visible: f.visualFocus; anchors.fill: parent; radius: 8; color: "transparent"; border.width: 2; border.color: theme.c.saffron } }
        contentItem: Item { Rectangle { x: 8; anchors.verticalCenter: parent.verticalCenter; width: 34; height: 34; radius: 8; color: Ink.tint(theme, "klein"); Icon { anchors.centerIn: parent; name: f.iconName; size: 17; color: Ink.ink(theme, "klein") } } Column { x: 52; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 60; Say { width: parent.width; text: f.text; size: 14.5; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: press.said[f.which] || ""; size: 12.5; muted: true; elide: Text.ElideRight } } }
    }
    component Pick: Column {
        id: pick
        property string name
        property string label
        readonly property var list: { books.press.options; return books.press.choices(name) }
        width: parent ? parent.width : 0; spacing: 4
        Say { width: parent.width; text: pick.label; size: 13; font.weight: Font.DemiBold; muted: true; elide: Text.ElideRight }
        OComboBox { width: parent.width; height: 36; enabled: !press.ro; model: pick.list; currentIndex: { const v = String(pick.name === "body" ? books.press.options.pt : books.press.options[pick.name]); return pick.list.findIndex(x => x.value === v) } Accessible.name: pick.label; onActivated: i => books.press.set(pick.name, pick.list[i].value) }
    }
    component Turn: RowLayout {
        id: turn
        property string name
        property string label
        property string on: "1"
        property string off: ""
        width: parent ? parent.width : 0
        Say { Layout.fillWidth: true; text: turn.label; size: 13.5; wrapMode: Text.WordWrap }
        OSwitch { enabled: !press.ro; checked: books.press.options[turn.name] === turn.on; Accessible.name: turn.label; onToggled: books.press.set(turn.name, checked ? turn.on : turn.off) }
    }
    component Make: OButton { property string which; property bool drive: false; readonly property bool mine: press.making === which + (drive ? ":drive" : ""); width: parent ? parent.width : implicitWidth; enabled: press.making === ""; onClicked: if (drive) press.make(which, ""); else press.save(which) }

    RowLayout {
        anchors.fill: parent; spacing: 0
        Flickable {
            visible: !press.slim
            Layout.preferredWidth: 262; Layout.maximumWidth: 262; Layout.fillHeight: true
            contentHeight: list.height + 30; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: list
                x: 8; y: 10; width: parent.width - 16; spacing: 2
                Repeater { model: press.formats; FormatLine { required property var modelData; which: modelData[0]; iconName: modelData[1] } }
                Say { text: books.t.bookAround; size: 13; font.weight: Font.Bold; muted: true; topPadding: 16; bottomPadding: 6; leftPadding: 10 }
                FormatLine { which: "around"; iconName: "note" }
                Say { text: books.t.pubFile; size: 13; font.weight: Font.Bold; muted: true; topPadding: 16; bottomPadding: 6; leftPadding: 10 }
                Repeater { model: press.file; FormatLine { required property var modelData; which: modelData[0]; iconName: modelData[1] } }
            }
        }
        Rectangle { visible: !press.slim; Layout.fillHeight: true; Layout.preferredWidth: 1; color: theme.c.line }
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 0
            OButton { id: all; visible: press.slim; Layout.margins: 10; Layout.fillWidth: true; iconName: "chevronDown"; iconSize: 13; text: books.t["fmt_" + press.fmt] || books.t["pg_" + press.fmt] || ""; onClicked: chooser.show(all, press.formats.concat([["around", "note"]], press.file).map(f => ({ icon: f[1], text: books.t["fmt_" + f[0]] || books.t["pg_" + f[0]], sub: press.said[f[0]] || "", checked: f[0] === press.fmt, run: () => press.choose(f[0]) }))) }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true
                color: press.fmt === "print" || press.fmt === "ms" || press.fmt === "epub" ? theme.dark ? "#0c1220" : "#e4e8f0" : "transparent"
                Loader { id: stage; objectName: "pressStage"; anchors.fill: parent; sourceComponent: press.said.empty === true && ["print", "epub", "ms"].indexOf(press.fmt) >= 0 ? empty_ : ({ print: pages_, ms: pages_, epub: reader_, word: word_, files: files_, sending: sendings_ })[press.fmt] || texts_ }
            }
            // on a small window the settings are one press away
            RowLayout { visible: press.narrow && press.sided; Layout.fillWidth: true; Layout.margins: 10; spacing: 8; OButton { visible: main.which !== ""; Layout.fillWidth: true; kind: "primary"; iconName: "download"; iconSize: 15; text: main.text; enabled: press.making === ""; onClicked: press.save(main.which) } OButton { iconName: "sliders"; iconSize: 16; text: books.t.moreSet; onClicked: drawer.open() } }
        }
        Rectangle { visible: right.visible; Layout.fillHeight: true; Layout.preferredWidth: 1; color: theme.c.line }
        Item { id: right; visible: press.sided && !press.narrow; Layout.preferredWidth: 300; Layout.maximumWidth: 300; Layout.fillHeight: true; Loader { anchors.fill: parent; active: right.visible; sourceComponent: side_ } }
    }
    QtObject { id: main; readonly property string which: ({ print: "print", epub: "epub", ms: "ms", word: "word" })[press.fmt] || ""; readonly property string text: books.t.dl + (press.fmt === "print" ? " (PDF)" : press.fmt === "epub" ? " (ePub)" : press.fmt === "ms" || press.fmt === "word" ? " (Word)" : "") }
    Drawer { id: drawer; edge: Qt.RightEdge; width: Math.min(330, press.width - 40); height: parent ? parent.height : 0; background: Rectangle { color: theme.c.card } Loader { anchors.fill: parent; active: drawer.visible; sourceComponent: side_ } }
    Choose { id: chooser; implicitWidth: 320 }
    Corrections { id: corrections; anchors.fill: parent; visible: press.reviewing; onLeaving: press.read() }

    Component { id: empty_; Item { Panel { anchors.centerIn: parent; width: Math.min(420, parent.width - 40); title: books.t.pubEmpty; Say { width: parent.width; text: books.t.pubEmpty_s; muted: true; wrapMode: Text.WordWrap } } } }
    Component { id: pages_; Pages { kind: press.fmt === "ms" ? "ms" : "book" } }
    Component { id: reader_; Reader {} }
    Component { id: texts_; PressTexts { which: press.fmt; onSaveWanted: w => press.save(w) } }
    Component { id: sendings_; Sendings {} }
    // ---- Word, there and back
    Component {
        id: word_
        Flickable {
            contentHeight: steps.height + 70; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: steps
                x: Math.max(18, (parent.width - 680) / 2); y: 28; width: Math.min(680, parent.width - 36); spacing: 14
                Panel { visible: press.waiting !== ""; width: parent.width; RowLayout { width: parent.width; spacing: 12; Icon { name: "text"; size: 20; color: theme.c.muted } Column { Layout.fillWidth: true; Say { width: parent.width; text: books.t.wordGo; size: 15; font.weight: Font.Bold } Say { width: parent.width; text: press.waiting; size: 13; muted: true; elide: Text.ElideRight } } OButton { kind: "primary"; height_: 34; text: books.t.see; Accessible.name: books.t.wordGo; onClicked: books.press.resumeWord() } } }
                Panel {
                    width: parent.width; gap: 18
                    Repeater {
                        model: 3
                        RowLayout {
                            required property int index
                            width: parent.width; spacing: 16
                            Rectangle { Layout.alignment: Qt.AlignTop; implicitWidth: 30; implicitHeight: 30; radius: 15; color: Ink.tint(theme, "klein"); Say { anchors.centerIn: parent; text: parent.parent.index + 1; size: 14; font.weight: Font.Bold; color: Ink.ink(theme, "klein") } }
                            Column { Layout.fillWidth: true; spacing: 2; Say { width: parent.width; text: books.t["wordStep" + (parent.parent.index + 1)]; size: 15.5; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { width: parent.width; text: books.t["wordStep" + (parent.parent.index + 1) + "_s"]; size: 14; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.15 } }
                            OButton { visible: parent.index === 0; kind: "primary"; height_: 34; iconName: "download"; iconSize: 15; text: press.making === "word" ? books.t.making : books.t.dl; enabled: press.making === ""; onClicked: press.save("word") }
                        }
                    }
                }
                Rectangle {
                    visible: !press.ro
                    width: parent.width; height: 170; radius: 10; color: drop.containsDrag ? theme.c.tint : theme.c.card; border.width: drop.containsDrag ? 2 : 1; border.color: drop.containsDrag ? theme.c.action : theme.c.line
                    DropArea { id: drop; objectName: "wordDrop"; anchors.fill: parent; keys: ["text/uri-list"]; onDropped: event => { const u = String(event.urls[0]); event.accept(); Qt.callLater(() => books.press.openWord(u)) } }
                    Column { anchors.centerIn: parent; spacing: 7; Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "upload"; size: 24; color: theme.c.muted } Say { anchors.horizontalCenter: parent.horizontalCenter; text: books.t.wordBack; size: 16; font.weight: Font.Bold } Say { anchors.horizontalCenter: parent.horizontalCenter; text: books.t.wordDrop; size: 13.5; muted: true } OButton { anchors.horizontalCenter: parent.horizontalCenter; kind: "primary"; height_: 34; text: books.t.chooseFile; onClicked: opener.open() } }
                }
            }
        }
    }
    // ---- one's own files
    Component {
        id: files_
        Flickable {
            contentHeight: cards.height + 70; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: cards
                x: Math.max(18, (parent.width - 680) / 2); y: 28; width: Math.min(680, parent.width - 36); spacing: 12
                Repeater {
                    model: [["md", "asMd", "folder"], ["text", "asText", "text"], ["web", "asWeb", "globe"], ["cover", "asCover", "image"]]
                    Panel {
                        id: one
                        required property var modelData
                        width: cards.width
                        RowLayout {
                            width: parent.width; spacing: 14
                            Rectangle { implicitWidth: 40; implicitHeight: 40; radius: 9; color: Ink.tint(theme, "klein"); Icon { anchors.centerIn: parent; name: one.modelData[2]; size: 19; color: Ink.ink(theme, "klein") } }
                            Column { Layout.fillWidth: true; Say { width: parent.width; text: books.t[one.modelData[1]]; size: 15; font.weight: Font.Bold; elide: Text.ElideRight } Say { width: parent.width; text: books.t[one.modelData[1] + "_s"]; size: 13.5; muted: true; wrapMode: Text.WordWrap } }
                            OButton { height_: 34; iconName: "download"; iconSize: 14; font.pixelSize: 13; text: cards.width > 560 ? books.t.dl : ""; tip: text ? "" : books.t.dl; enabled: press.making === ""; onClicked: press.save(one.modelData[0]) }
                            OButton { visible: !books.head.local; kind: "quiet"; height_: 34; iconName: "folder"; iconSize: 14; font.pixelSize: 13; text: cards.width > 560 ? books.t.toDrive : ""; tip: text ? "" : books.t.toDrive; enabled: press.making === ""; onClicked: press.make(one.modelData[0], "") }
                        }
                    }
                }
            }
        }
    }
    // ---- how it is made, what to look at, the file
    Component {
        id: side_
        Flickable {
            contentHeight: col.height + 40; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: col
                x: 18; y: 18; width: parent.width - 36; spacing: 13
                Say { width: parent.width; text: books.t["fmt_" + press.fmt] || ""; size: 19; font.weight: Font.ExtraBold; wrapMode: Text.WordWrap }
                Say { visible: (press.fmt === "print" || press.fmt === "ms") && text !== ""; width: parent.width; text: press.info ? press.info.count + (press.fmt === "ms" ? "\n" + press.info.sheets : "") : ""; muted: true; size: 13.5; wrapMode: Text.WordWrap }
                Say { visible: text !== ""; width: parent.width; text: ({ epub: books.t.epubHow, ms: books.t.msHow, word: books.t.wordHow, files: books.t.filesHow })[press.fmt] || ""; muted: true; size: 13.5; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                // paper
                Pick { visible: press.fmt === "print"; name: "size"; label: books.t.pageSize }
                RowLayout { visible: press.fmt === "print"; width: parent.width; spacing: 10; Item { Layout.fillWidth: true; Layout.preferredWidth: 10; implicitHeight: a.implicitHeight; Pick { id: a; name: "font"; label: books.t.letters } } Item { Layout.fillWidth: true; Layout.preferredWidth: 10; implicitHeight: b.implicitHeight; Pick { id: b; name: "body"; label: books.t.lettersSize } } }
                // e-book
                RowLayout { visible: press.fmt === "epub"; width: parent.width; spacing: 14; Cover { implicitWidth: 62; width: 62; book: books.head.cover || ({}) } Column { Layout.fillWidth: true; spacing: 7; Say { text: books.t.coverIs; size: 14; font.weight: Font.Bold } OButton { visible: !press.ro; height_: 30; font.pixelSize: 13; text: books.t.coverChange; onClicked: book.settings() } } }
                Pick { visible: press.fmt === "print" || press.fmt === "epub"; name: "sep"; label: books.t.sepIs }
                Pick { visible: press.fmt === "epub" || press.fmt === "print" && press.more; name: "num"; label: books.t.numIs }
                Column {
                    visible: press.fmt === "epub"
                    width: parent.width; spacing: 4
                    Say { width: parent.width; text: books.t.isbn + "  (" + books.t.isbn_s.toLowerCase() + ")"; size: 13; font.weight: Font.DemiBold; muted: true }
                    OTextField { id: isbn; width: parent.width; readOnly: press.ro; placeholderText: "978-…"; maximumLength: 20; Accessible.name: books.t.isbn; Component.onCompleted: text = books.press.isbn(); onEditingFinished: books.press.set("isbn", text) }
                    Say { visible: !books.press.isbnRight(isbn.text); width: parent.width; text: books.t.isbnBad; color: theme.c.danger; size: 13; wrapMode: Text.WordWrap }
                }
                OButton { visible: press.fmt === "print"; kind: "quiet"; leading: true; width: parent.width; height_: 34; iconName: press.more ? "chevronDown" : "chevronRight"; iconSize: 13; text: books.t.moreSet; onClicked: press.more = !press.more }
                Column {
                    visible: press.fmt === "print" && press.more
                    width: parent.width; spacing: 12
                    Pick { name: "lead"; label: books.t.lead }
                    Pick { name: "margin"; label: books.t.margins }
                    Pick { name: "head"; label: books.t.headIs }
                    Pick { name: "folio"; label: books.t.folioIs }
                    Pick { name: "toc"; label: books.t.tocIs }
                    Turn { name: "start"; label: books.t.startRight; on: "right"; off: "any" }
                    Turn { name: "drop"; label: books.t.dropCap; on: "2" }
                    Turn { name: "half"; label: books.t.halfTitle }
                    Turn { name: "hyph"; label: books.t.cutWords }
                }
                // typescript
                Column { visible: press.fmt === "ms"; width: parent.width; spacing: 4; Say { text: books.t.pg_contact; size: 13; font.weight: Font.DemiBold; muted: true } Rectangle { width: parent.width; height: contact.height + 16; radius: 8; color: theme.c.field; border.width: contact.activeFocus ? 2 : 1; border.color: contact.activeFocus ? theme.c.action : theme.c.line; PageField { id: contact; which: "contact"; x: 11; y: 8; width: parent.width - 22; least: 58; font.family: "Schibsted Grotesk"; font.pixelSize: 14; placeholderText: books.t.contactPh } } }
                Pick { visible: press.fmt === "ms"; name: "ms"; label: books.t.msPage }
                Pick { visible: press.fmt === "ms" && books.press.options.ms !== "sheet"; name: "msl"; label: books.t.msLead }
                // before it goes
                Say { text: books.t.before; size: 15; font.weight: Font.Bold; topPadding: 4 }
                Repeater {
                    model: press.checks
                    RowLayout { required property var modelData; width: col.width; spacing: 9; Icon { Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; name: modelData.ok ? "check" : "info"; size: 15; color: modelData.ok ? theme.c.ok : theme.c.muted } Say { Layout.fillWidth: true; text: modelData.text; size: 13.5; wrapMode: Text.WordWrap } OButton { visible: modelData.label !== ""; Layout.alignment: Qt.AlignTop; kind: "quiet"; height_: 26; font.pixelSize: 13; text: modelData.label; onClicked: { if (modelData.fix) books.press.fixTypo(); else if (modelData.page === "settings") book.settings(); else book.go(modelData.page, modelData.scene, { at: "start" }) } } }
                }
                // the file
                Make { visible: main.which !== ""; which: main.which; kind: "primary"; iconName: "download"; iconSize: 15; text: mine ? books.t.making : main.text }
                Make { visible: press.fmt === "ms"; which: "ms-pdf"; iconName: "download"; iconSize: 15; text: mine ? books.t.making : books.t.dl + " (PDF)" }
                Make { visible: main.which !== "" && !books.head.local; which: main.which; drive: true; iconName: "folder"; iconSize: 15; text: mine ? books.t.making : books.t.toDrive }
                // what the machine did
                Say { text: books.t.aiPart; size: 15; font.weight: Font.Bold; topPadding: 6 }
                Say { width: parent.width; text: { books.head; return books.press.part() } muted: true; size: 13; wrapMode: Text.WordWrap; lineHeight: 1.2 }
            }
        }
    }
}
