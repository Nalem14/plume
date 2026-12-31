// The readers: where each one is, what several of them say, their remarks by passage of the text of today, their answers
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Item {
    id: readers
    property var d: ({ who: [], back: [], rows: [], tabs: [], answers: [], some: false, off: "" })
    property int only: 0
    property string show_: "open"
    property string lit: ""
    property int replying: 0                          // the remark one answers
    readonly property bool ro: !!d.ro
    readonly property var head: books.readers.head
    function read() { if (books.key) d = books.readers.page(only, show_) }
    onVisibleChanged: books.readers.watch(visible)
    Component.onCompleted: { books.flush(); read(); books.readers.watch(true) }
    Component.onDestruction: books.readers.watch(false)
    Connections { target: books.readers; function onChanged() { soon.restart() } }
    Timer { id: soon; interval: 120; onTriggered: if (!readers.replying) readers.read() }
    Timer { id: fade; interval: 1700; onTriggered: readers.lit = "" }
    onReplyingChanged: if (!replying) soon.restart()
    function see(item) { const open_ = d.who.filter(r => !r.closed); if (open_.length > 1) chooser.show(item, open_.map(r => ({ text: r.name, sub: r.draft, run: () => peek(r.id) }))); else if (open_.length) peek(open_[0].id) }
    function peek(id) { app.openUrl(books.readers.address(id) + "#look") }
    function copyLink(id) { books.copyText(books.readers.address(id)); win.toast.show(books.t.rdLinkDone) }
    function menu(item, r) {
        const ds = books.drafts.states().filter(s => s.value && s.text !== r.draft)
        chooser.show(item, [{ icon: "link", text: books.t.rdLink, run: () => copyLink(r.id) }, { icon: "mail", text: r.seen ? books.t.rdNudge : books.t.rdMail, run: () => book.mail(books.readers.letter(r.id)) }, { icon: "eye", text: books.t.rdSee, off: r.closed, run: () => peek(r.id) }, ro ? null : { line: true },
            ro ? null : { icon: "edit", text: books.t.rdEdit, run: () => book.invite(r.id, "") }, !ro && ds.length ? { icon: "history", text: books.t.rdDraft, menu: () => ds.map(s => ({ text: s.text, run: () => books.readers.change(r.id, { draft: s.value }, "") })) } : null,
            ro ? null : { icon: r.closed ? "link" : "lock", text: r.closed ? books.t.rdOpen : books.t.rdClose, run: () => books.readers.change(r.id, { closed: !r.closed }, r.closed ? books.t.rdOpened : books.t.rdClosed) },
            ro ? null : { icon: "trash", text: books.t.rdDrop, danger: true, run: () => sure.ask(books.say("rdDropAsk", { n: r.name }), books.t.rdDropSay, [{ id: "cancel", text: books.t.cancel }, { id: "yes", text: books.t.rdDrop, kind: "danger" }], () => books.readers.drop(r.id)) }])
    }
    Choose { id: chooser }
    ChoiceDialog { id: sure }
    component Face: Rectangle {
        property string name
        readonly property string ink: ["klein", "vdg", "safran", "prune", "teal"][Array.from(name).reduce((a, c) => a + c.charCodeAt(0), 0) % 5]
        implicitWidth: 34; implicitHeight: 34; width: implicitWidth; height: implicitHeight; radius: height / 2; color: Ink.tint(theme, ink)
        border.width: 2; border.color: theme.c.card
        Say { anchors.centerIn: parent; text: parent.name.slice(0, 1).toUpperCase(); size: parent.height * 0.42; font.weight: Font.Bold; color: Ink.ink(theme, parent.ink) }
    }

    Flickable {
        id: page
        objectName: "readersPage"
        anchors.fill: parent
        contentHeight: body.height + 90; clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        Column {
            id: body
            readonly property real side: page.width < 700 ? 16 : 36
            x: Math.max(side, (page.width - 900) / 2); y: 24
            width: Math.min(900, page.width - 2 * side)
            spacing: 18
            RowLayout {
                width: parent.width; spacing: 8
                Say { Layout.fillWidth: true; text: books.t.rdTitle; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6 }
                OButton { id: look; visible: readers.d.who.some(r => !r.closed); iconName: "eye"; iconSize: 16; text: body.width > 560 ? books.t.rdSee : ""; tip: text ? "" : books.t.rdSee; onClicked: readers.see(look) }
                OButton { visible: !readers.ro && readers.d.who.length > 0; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.rdInvite; onClicked: book.invite(0, "") }
            }
            Say { visible: text !== ""; width: parent.width; text: readers.d.off || ""; muted: true; wrapMode: Text.WordWrap }
            Panel {
                visible: !readers.d.who.length && !readers.head.shut
                width: parent.width; title: books.t.rdNone
                Say { width: parent.width; text: books.t.rdNone_s; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.25 }
                OButton { visible: !readers.ro; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.rdInvite; onClicked: book.invite(0, "") }
            }
            // where each one is
            Panel {
                visible: readers.d.who.length > 0
                width: parent.width; gap: 0
                Repeater {
                    model: readers.d.who
                    Item {
                        id: who
                        required property var modelData
                        required property int index
                        readonly property bool two: width > 620
                        width: parent.width; height: two ? 62 : 96; opacity: modelData.closed ? 0.6 : 1
                        Rectangle { visible: who.index > 0; width: parent.width; height: 1; color: theme.c.line }
                        Face { y: 13; name: who.modelData.name }
                        Column { x: 46; y: 12; width: (who.two ? parent.width * 0.42 : parent.width - 46) - 46; Say { width: parent.width; text: who.modelData.name; size: 15; font.weight: Font.Bold; elide: Text.ElideRight } Say { width: parent.width; text: who.modelData.said; size: 13; muted: !who.modelData.late; color: who.modelData.late ? theme.c.danger : theme.c.muted; elide: Text.ElideRight } }
                        // its chapters, as they are read
                        Row {
                            id: band
                            readonly property var parts: who.modelData.band
                            readonly property real sum: parts.reduce((a, p) => a + p.wide, 0)
                            readonly property real gap: parts.length > 40 ? 1 : 2
                            x: who.two ? who.width * 0.42 : 46; y: who.two ? 24 : 66; width: who.width - x - 46; height: 14; spacing: gap
                            Accessible.role: Accessible.ProgressBar; Accessible.name: who.modelData.tip
                            Repeater { model: band.parts; Rectangle { id: part; required property var modelData; width: Math.max(1, (band.width - band.gap * (band.parts.length - 1)) * modelData.wide / Math.max(1, band.sum)); height: 14; radius: 2; color: theme.c.hover; Rectangle { height: parent.height; radius: 2; width: parent.width * part.modelData.part; color: theme.c.action } Rectangle { visible: part.modelData.said > 0; anchors.horizontalCenter: parent.horizontalCenter; y: -9; width: 6; height: 6; radius: 3; color: theme.c.saffron } HoverHandler { id: over } ToolTip.text: modelData.tip; ToolTip.visible: over.hovered; ToolTip.delay: 250 } }
                        }
                        OButton { id: dots; anchors.right: parent.right; y: 14; kind: "quiet"; height_: 32; implicitWidth: 34; iconName: "more"; tip: books.t.more; onClicked: readers.menu(dots, who.modelData) }
                    }
                }
            }
            // what several say
            Panel {
                visible: readers.d.back.length > 0
                width: parent.width; title: books.t.rdBack; gap: 2
                Repeater {
                    model: readers.d.back
                    AbstractButton {
                        id: again
                        required property var modelData
                        width: parent.width; height: told.implicitHeight + 16; enabled: modelData.group !== ""; hoverEnabled: true
                        Accessible.name: modelData.text
                        onClicked: { readers.show_ = "open"; readers.only = 0; readers.read(); readers.lit = modelData.group; fade.restart(); Qt.callLater(() => { for (let i = 0; i < groups.count; i++) { const g = groups.itemAt(i); if (g && g.modelData.id === readers.lit) page.contentY = Math.max(0, Math.min(page.contentHeight - page.height, g.mapToItem(page.contentItem, 0, 0).y - 80)) } }) }
                        background: Rectangle { x: -8; width: parent.width + 16; radius: 7; color: again.hovered && again.enabled ? theme.c.hover : "transparent"; border.width: again.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                        contentItem: Item { Rectangle { y: 13; width: 9; height: 9; radius: 4.5; color: again.modelData.bad ? Ink.ink(theme, "safran") : theme.c.ok } Say { id: told; x: 22; y: 8; width: parent.width - 22; text: again.modelData.text; size: 14.5; wrapMode: Text.WordWrap } }
                    }
                }
            }
            // by passage
            Flow {
                visible: readers.d.who.length > 0
                width: parent.width; spacing: 8
                Say { text: books.t.rdByPassage; size: 19; font.weight: Font.Bold; height: 36; verticalAlignment: Text.AlignVCenter; rightPadding: 10 }
                Segments { visible: readers.d.some; value: readers.show_; model: readers.d.tabs; onPicked: v => { readers.show_ = v; readers.read() } }
                OButton { id: pick; visible: readers.d.some && readers.d.who.length > 1; kind: "quiet"; height_: 34; font.pixelSize: 13; iconName: "chevronDown"; iconSize: 12; text: readers.d.only ? books.say("rdOnly", { n: readers.d.only }) : books.t.rdEveryone; onClicked: chooser.show(pick, [{ text: books.t.rdEveryone, checked: !readers.only, run: () => { readers.only = 0; readers.read() } }].concat(readers.d.who.map(r => ({ text: r.name, checked: readers.only === r.id, run: () => { readers.only = r.id; readers.read() } })))) }
                OButton { visible: readers.d.digest === true; kind: "quiet"; height_: 34; font.pixelSize: 13; iconName: "ornis"; iconSize: 15; text: books.t.rdDigest; onClicked: books.readers.ask() }
            }
            Panel { visible: readers.d.who.length > 0 && !readers.d.some; width: parent.width; Say { width: parent.width; text: books.t.rdWaiting; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
            Say { visible: readers.d.some && !readers.d.rows.length; width: parent.width; text: readers.d.none || ""; muted: true; wrapMode: Text.WordWrap }
            Repeater {
                id: groups
                model: readers.d.rows
                Panel {
                    id: g
                    required property var modelData
                    width: body.width; gap: 10
                    Rectangle { parent: g; anchors.fill: parent; radius: 12; color: "transparent"; border.width: 2; border.color: theme.c.saffron; opacity: readers.lit === g.modelData.id ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 250 } } }
                    RowLayout {
                        width: parent.width; spacing: 10
                        Row { spacing: -9; Repeater { model: g.modelData.who.slice(0, 5); Face { required property string modelData; name: modelData; implicitWidth: 30; implicitHeight: 30 } } }
                        Say { Layout.fillWidth: true; text: g.modelData.head + ", " + g.modelData.count; size: 15.5; font.weight: Font.Bold; wrapMode: Text.WordWrap }
                        Source { of: g.modelData.source || null }
                    }
                    Text { visible: g.modelData.quote !== ""; width: parent.width; text: "« " + g.modelData.quote + " »"; textFormat: Text.PlainText; wrapMode: Text.Wrap; font.family: "Literata"; font.pixelSize: 16; lineHeight: 1.2; color: theme.c.text }
                    Say { visible: g.modelData.quote === ""; text: g.modelData.where; muted: true }
                    Row { visible: g.modelData.warn !== ""; width: parent.width; spacing: 8; Icon { name: "info"; size: 15; color: theme.c.muted } Say { width: parent.width - 23; text: g.modelData.warn; size: 13; muted: true; wrapMode: Text.WordWrap } }
                    Repeater {
                        model: g.modelData.remarks
                        Column {
                            id: one
                            required property var modelData
                            width: parent.width; spacing: 5
                            RowLayout {
                                width: parent.width; spacing: 8
                                Text { Layout.fillWidth: true; textFormat: Text.StyledText; wrapMode: Text.Wrap; lineHeight: 1.15; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.body; function esc(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/\n/g, "<br>") } text: "<b>" + esc(one.modelData.name) + "</b>" + (one.modelData.mood ? "  <i>" + esc(one.modelData.mood) + "</i>" : "") + (one.modelData.text ? "  " + esc(one.modelData.text) : "") }
                                OButton { visible: !readers.ro; Layout.alignment: Qt.AlignTop; kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "chat"; iconSize: 15; tip: books.t.rdReply + ", " + one.modelData.name; onClicked: readers.replying = readers.replying === one.modelData.id ? 0 : one.modelData.id }
                            }
                            Say { visible: one.modelData.reply !== "" && readers.replying !== one.modelData.id; x: 16; width: parent.width - 16; text: books.t.rdYou + "  " + one.modelData.reply; size: 14; muted: true; wrapMode: Text.Wrap }
                            Loader {
                                x: 16; width: parent.width - 16; active: readers.replying === one.modelData.id; visible: active
                                sourceComponent: Column {
                                    spacing: 7
                                    function send() { const s = answer.text.trim(), id = one.modelData.id; readers.replying = 0; books.readers.reply(id, s) }
                                    OTextArea { id: answer; width: parent.width; height: Math.max(66, implicitHeight); padding: 10; font.pixelSize: 14; text: one.modelData.reply; placeholderText: books.t.rdReplyPh; Accessible.name: books.t.rdReply; Component.onCompleted: Qt.callLater(() => { answer.forceActiveFocus(); answer.cursorPosition = answer.length }); Keys.onPressed: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) { parent.send(); event.accepted = true } else if (event.key === Qt.Key_Escape) { readers.replying = 0; event.accepted = true } } }
                                    Row { spacing: 6; OButton { kind: "primary"; height_: 30; font.pixelSize: 13; text: books.t.rdReply; onClicked: parent.parent.send() } OButton { kind: "quiet"; height_: 30; font.pixelSize: 13; text: books.t.cancel; onClicked: readers.replying = 0 } }
                                }
                            }
                        }
                    }
                    Flow {
                        visible: !readers.ro
                        width: parent.width; spacing: 6
                        component Act: OButton { height_: 30; font.pixelSize: 13 }
                        Say { visible: text !== ""; height: 30; verticalAlignment: Text.AlignVCenter; rightPadding: 8; text: g.modelData.said; muted: true; size: 13.5 }
                        Act { visible: g.modelData.state === "todo"; iconName: "check"; iconSize: 14; text: books.t.rdFixed; onClicked: books.readers.settle(g.modelData.id, "fixed") }
                        Act { visible: g.modelData.state !== ""; kind: "quiet"; text: books.t.rdAgain; onClicked: books.readers.settle(g.modelData.id, "") }
                        Act { visible: g.modelData.state === "" && g.modelData.good; text: books.t.rdLeave; onClicked: books.readers.settle(g.modelData.id, "kept") }
                        Act { visible: g.modelData.state === "" && !g.modelData.good; text: books.t.rdTodo; onClicked: books.readers.settle(g.modelData.id, "todo") }
                        Act { visible: g.modelData.state === "" && !g.modelData.good; text: books.t.rdFixed; onClicked: books.readers.settle(g.modelData.id, "fixed") }
                        Act { visible: g.modelData.state === "" && !g.modelData.good; kind: "quiet"; text: books.t.rdKept; onClicked: books.readers.settle(g.modelData.id, "kept") }
                        Act { visible: !g.modelData.good && !!g.modelData.source && (g.modelData.state === "" || g.modelData.state === "todo"); kind: "quiet"; iconName: "checklist"; iconSize: 14; text: books.t.rdTask; onClicked: books.readers.task(g.modelData.id) }
                    }
                }
            }
            // their answers
            Say { visible: readers.d.answers.length > 0; text: books.t.rdAnswers; size: 19; font.weight: Font.Bold; topPadding: 6 }
            Repeater { model: readers.d.answers; Panel { id: qa; required property var modelData; width: body.width; title: modelData.question; Repeater { model: qa.modelData.rows; RowLayout { required property var modelData; width: parent.width; spacing: 10; Say { Layout.alignment: Qt.AlignTop; text: modelData.name; size: 14; font.weight: Font.Bold } Say { Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; text: modelData.where; mono: true; size: 11.5; muted: true } Say { Layout.fillWidth: true; text: modelData.text; size: 14; wrapMode: Text.Wrap; lineHeight: 1.15 } } } } }
        }
    }
}
