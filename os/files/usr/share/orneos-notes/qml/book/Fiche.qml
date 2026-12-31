// A card of the world, whole: where it is in the book, what the text says of it, what the writer alone knows
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Column {
    id: fiche
    property string card
    property var d: ({})
    readonly property bool ro: !!d.readonly
    readonly property bool two: width > 640
    spacing: 16
    function read() { const x = card ? books.fiche(card) : {}; if (x.key) d = x }
    onCardChanged: { books.flush(); read() }
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { fiche.read() } }
    Choose { id: chooser }
    FileDialog { id: photos; fileMode: FileDialog.OpenFiles; nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.gif)"]; onAccepted: books.addPhotos(fiche.card, selectedFiles.map(String)) }
    function more(item) {
        chooser.show(item, [d.kind === "research" ? null : { icon: "tag", text: books.t.color, menu: () => books.choices.colors.map(c => ({ dot: c.value, text: c.text, run: () => books.setFiche(fiche.card, "color", c.value) })) }, d.kind === "research" ? null : { icon: "image", text: books.t.addPhoto, run: () => photos.open() },
            { icon: "note", text: books.t.openNote, sub: books.t.openNote_s, run: () => book.noteRequested(d.note) }, { line: true }, { icon: "trash", text: books.t.cardDelete, danger: true, run: () => { const k = fiche.card; world.at = ""; books.dropCard(k); world.read() } }])
    }
    RowLayout {
        width: parent.width; spacing: 16
        Rectangle {
            implicitWidth: 72; implicitHeight: 72; radius: 12; clip: true
            color: fiche.d.face && fiche.d.face.color ? Ink.tint(theme, fiche.d.face.color) : theme.c.hover
            Say { visible: !!fiche.d.face && !fiche.d.face.photo && !fiche.d.face.icon; anchors.centerIn: parent; text: fiche.d.face ? fiche.d.face.letter : ""; serif: true; size: 33; font.weight: Font.DemiBold; color: Ink.ink(theme, fiche.d.face ? fiche.d.face.color : "") }
            Icon { visible: !!fiche.d.face && !!fiche.d.face.icon; anchors.centerIn: parent; name: "folder"; size: 28; color: theme.c.muted }
            Image { visible: !!fiche.d.face && !!fiche.d.face.photo; anchors.fill: parent; source: visible ? fiche.d.face.photo : ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 220 }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.leftMargin: 8; spacing: 0
            Field { Layout.fillWidth: true; label: books.t.name; compact: true; line: true; size: 26; weight: Font.ExtraBold; value: fiche.d.name || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "name", v) }
            Field { visible: fiche.d.kind !== "research"; Layout.fillWidth: true; label: books.t.inAWord; compact: true; line: true; size: 16; value: fiche.d.role || ""; hint: ({ person: books.t.rolePh, place: books.t.placePh, thread: books.t.threadPh2 })[fiche.d.kind] || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "role", v) }
        }
        OButton { visible: fiche.d.kind === "person" && books.ornis.on; Layout.alignment: Qt.AlignTop; iconName: "chat"; iconSize: 16; text: fiche.width > 560 ? books.t.talkTo : ""; tip: text ? "" : books.t.talkTo; onClicked: book.talkTo(fiche.card) }
        OButton { id: dots; visible: !fiche.ro; Layout.alignment: Qt.AlignTop; kind: "quiet"; implicitWidth: 38; iconName: "more"; tip: books.t.more; onClicked: fiche.more(dots) }
    }
    // a paper of the research
    Panel {
        visible: fiche.d.kind === "research"
        width: parent.width
        Text { width: parent.width; textFormat: Text.MarkdownText; text: (fiche.d.text || "").replace(/\n/g, "\n\n"); visible: text !== ""; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; lineHeight: 1.25; color: theme.c.body; linkColor: theme.c.accent; onLinkActivated: url => notes.openLink(url) }
        Say { visible: !fiche.d.text; width: parent.width; text: books.t.researchEmpty; muted: true; wrapMode: Text.WordWrap }
        OButton { iconName: "edit"; iconSize: 15; text: books.t.openNote; onClicked: book.noteRequested(fiche.d.note) }
    }
    Panel {
        visible: fiche.d.kind !== "research"
        width: parent.width; gap: 6
        Say { width: parent.width; text: fiche.d.line || ""; size: 15; font.weight: Font.Bold; wrapMode: Text.WordWrap }
        Edge { width: parent.width; height: 44; bare: true; lineHeight: 24; shows: fiche.d.kind ? "who:" + fiche.card : "state"; onChosen: key => book.go("write", key, { at: "start" }) }
    }
    Flow {
        visible: (fiche.d.photos || []).length > (fiche.d.kind === "person" ? 1 : 0)
        width: parent.width; spacing: 10
        Repeater {
            model: fiche.d.photos || []
            Rectangle {
                id: photo
                required property var modelData
                width: 132; height: 132; radius: 10; color: theme.c.hover; clip: true
                Image { anchors.fill: parent; source: photo.modelData.url; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 400 }
                HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: notes.openImage(fiche.d.note, photo.modelData.ref) }
                Rectangle { visible: over.hovered && !fiche.ro; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 6; width: 28; height: 28; radius: 8; color: theme.c.overlay; OButton { anchors.fill: parent; kind: "quiet"; iconName: "close"; iconSize: 12; tip: books.t.remove; onClicked: books.dropPhoto(fiche.card, photo.modelData.ref) } }
            }
        }
    }
    Grid {
        visible: fiche.d.kind !== "research"
        width: parent.width
        columns: fiche.two ? 2 : 1; columnSpacing: 16; rowSpacing: 16
        Panel {
            width: fiche.two ? (fiche.width - 16) * 0.545 : fiche.width
            title: fiche.d.kind === "thread" ? books.t.threadGoes : books.t.textSays
            // a thread: where it goes
            Repeater { model: fiche.d.kind === "thread" ? fiche.d.goes : []; Item { id: step; required property var modelData; width: parent.width; height: Math.max(30, sw.implicitHeight + 8); Column { id: sw; width: parent.width - so.width - 10; Say { width: parent.width; text: step.modelData.title; size: 14; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: step.modelData.summary; size: 13; muted: true; wrapMode: Text.WordWrap } } Source { id: so; anchors.right: parent.right; of: step.modelData.source } } }
            Say { visible: fiche.d.kind === "thread" && !fiche.d.goes.length; width: parent.width; text: books.t.threadsNone_s; muted: true; wrapMode: Text.WordWrap }
            // someone, a place: each detail with its scene
            Say { visible: fiche.d.kind !== "thread"; width: parent.width; text: books.t.textSays_s; muted: true; size: 13.5; wrapMode: Text.WordWrap; lineHeight: 1.2 }
            Repeater {
                model: fiche.d.kind !== "thread" ? fiche.d.facts || [] : []
                RowLayout {
                    id: fact
                    required property var modelData
                    width: parent.width; spacing: 8
                    Say { Layout.fillWidth: true; text: fact.modelData.text; size: 14.5; wrapMode: Text.WordWrap }
                    Source { of: fact.modelData.source }
                    OButton { visible: !fiche.ro; kind: "quiet"; height_: 26; implicitWidth: 26; iconName: "close"; iconSize: 11; tip: books.t.remove; onClicked: books.dropFact(fiche.card, fact.modelData.raw) }
                }
            }
            Say { visible: fiche.d.kind !== "thread" && !(fiche.d.facts || []).length; text: books.t.factsNone; muted: true }
            OTextField { id: fact_; objectName: "factField"; visible: fiche.d.kind !== "thread" && !fiche.ro; width: parent.width; placeholderText: books.t.factPh; Accessible.name: books.t.factPh; maximumLength: 300; function put() { if (text.trim()) { const v = text; text = ""; books.addFact(fiche.card, v) } } onAccepted: put(); onActiveFocusChanged: if (!activeFocus) put() }
            FromText { width: parent.width; card: fiche.card }
            Say { visible: fiche.d.kind === "person"; topPadding: 8; text: books.t.ties; size: 15; font.weight: Font.Bold }
            Repeater { model: fiche.d.kind === "person" ? fiche.d.ties : []; RowLayout { id: tie; required property var modelData; width: parent.width; Say { Layout.fillWidth: true; textFormat: Text.PlainText; text: tie.modelData.other + (tie.modelData.text ? ", " + tie.modelData.text : ""); size: 14.5; wrapMode: Text.WordWrap } OButton { visible: !fiche.ro; kind: "quiet"; height_: 26; implicitWidth: 28; iconName: "edit"; iconSize: 14; tip: books.t.edit; onClicked: tying.start(tie.modelData) } } }
            OButton { visible: fiche.d.kind === "person" && !fiche.ro; height_: 30; font.pixelSize: 13; iconName: "plus"; iconSize: 14; text: books.t.newTie; onClicked: tying.start({ a: fiche.card }) }
        }
        Panel {
            width: fiche.two ? fiche.width - 16 - (fiche.width - 16) * 0.545 : fiche.width
            title: books.t.youKnow
            gap: 12
            Repeater { model: fiche.d.fields || []; Field { required property var modelData; width: parent.width; label: modelData.label; hint: books.t.toDefine; value: modelData.value; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, modelData.name, v) } }
            Row { visible: fiche.d.kind === "person"; width: parent.width; spacing: 22; Field { width: (parent.width - 22) / 2; label: books.t.f_born; hint: books.t.birthPh; line: true; value: fiche.d.born || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "born", v) } Field { width: (parent.width - 22) / 2; label: books.t.f_died; hint: books.t.datePh; line: true; value: fiche.d.died || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "died", v) } }
            Field { visible: fiche.d.kind === "person" || fiche.d.kind === "place"; width: parent.width; label: books.t.aliases; hint: books.t.aliasesPh; value: fiche.d.aliases || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "aliases", v.replace(/\s+/g, " ")) }
            Field { width: parent.width; label: books.t.yourNotes; hint: books.t.cardPh; least: 2; value: fiche.d.notes || ""; readOnly: fiche.ro; onChanged: v => books.setFiche(fiche.card, "notes", v) }
        }
    }
    Panel {
        visible: (fiche.d.missing || []).length > 0
        width: parent.width
        title: books.say("unnoted", { n: fiche.d.name || "" })
        Say { width: parent.width; text: books.t.unnoted_s; muted: true; size: 13.5; wrapMode: Text.WordWrap }
        Repeater {
            model: fiche.d.missing || []
            RowLayout {
                id: miss
                required property var modelData
                width: parent.width; spacing: 8
                Column { Layout.fillWidth: true; Say { width: parent.width; text: miss.modelData.title; size: 14; font.weight: Font.Bold; elide: Text.ElideRight } Say { width: parent.width; text: miss.modelData.quote; serif: true; size: 14; muted: true; wrapMode: Text.WordWrap } }
                Source { of: miss.modelData.source }
                OButton { height_: 30; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: books.t.noteThere; onClicked: books.noteThere(fiche.card, miss.modelData.scene) }
                OButton { kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11; tip: books.t.notHere; onClicked: books.notThere(fiche.card, miss.modelData.scene) }
            }
        }
        OButton { visible: (fiche.d.missing || []).length > 1 && fiche.d.kind !== "place"; height_: 30; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: books.say("noteAll", { n: (fiche.d.missing || []).length }); onClicked: books.noteThere(fiche.card, "") }
    }
    TieDialog { id: tying }
}
