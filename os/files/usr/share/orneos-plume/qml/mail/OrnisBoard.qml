// Above the messages of an inbox: who waits for the person, who has not answered them, what is worth knowing now, each in
// one line with the one thing to do (OrnisWaiting; js/inbox-board.js in the browser). Folded, it stays so.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../contacts"

Item {
    id: board
    readonly property var c: theme.c
    property bool shown: true            // the folder is an inbox, nothing is searched nor picked
    property string box                  // its mailbox, "": all of them
    property var dateOf: stamp => ""
    property var more: ({})              // the groups shown whole
    readonly property bool folded: plume.prefs.mail_board_folded === true
    readonly property var groups: [["reply", "boardReply"], ["wait", "boardWait"], ["know", "boardKnow"]]
        .map(g => { const all = (g[0] === "know" ? OrnisWaiting.meets : []).concat(OrnisWaiting.lines(g[0], box)), some = more[g[0]] ? all : all.slice(0, 3); return { key: g[0], title: OrnisMail.t(g[1]), all: all.length, lines: some } }).filter(g => g.all)
    // the newsletters, a folded row under the rest (OrnisWaiting.letters)
    readonly property var letters: { OrnisWaiting.letterRows; OrnisWaiting.letterStay; OrnisWaiting.letterRare; return shown && OrnisWaiting.on ? OrnisWaiting.letters(box) : [] }
    readonly property bool lettersOpen: plume.prefs.mail_letters_open === true
    readonly property var neverOpened: letters.find(x => x.never) || null
    readonly property bool lettersShown: letters.length > 0 && !(folded && groups.length > 0)
    readonly property bool reading: shown && lettersShown && lettersOpen
    function readLetters() { if (reading) { OrnisWaiting.whoIsRare(); OrnisWaiting.readLetters(letters) } }
    onReadingChanged: Qt.callLater(readLetters)
    onLettersChanged: if (reading) Qt.callLater(() => OrnisWaiting.readLetters(letters))
    readonly property bool any: shown && (groups.length > 0 || letters.length > 0)
    signal openRequested(var line)
    signal answerRequested(var line)              // read by Ornis, then its answers
    signal presetRequested(var line, var known)   // the answer known already: prefilled
    signal attachRequested(var line, var files)
    signal followRequested(var line)
    signal prepareRequested(var event, var people)
    signal leaveRequested(var letter)             // the sender of letters never opened
    function show(line) { line.kind === "meet" ? prepareRequested(line.event, line.people) : openRequested(line) }

    objectName: "ornisBoard"
    visible: any
    height: any ? sheet.implicitHeight + 16 : 0
    Accessible.role: Accessible.Grouping
    Accessible.name: OrnisMail.t("boardLabel")
    onBoxChanged: more = ({})

    Rectangle {
        id: sheet
        x: 8; y: 8
        width: parent.width - 16
        implicitHeight: body.implicitHeight
        radius: 12
        color: board.c.card
        border.width: 1; border.color: board.c.line
        ColumnLayout {
            id: body
            width: parent.width
            spacing: 0
            AbstractButton {
                id: head
                objectName: "boardHead"
                visible: board.groups.length > 0
                Layout.fillWidth: true
                implicitHeight: 44
                hoverEnabled: true
                Accessible.name: label.text
                Accessible.description: OrnisMail.t("boardLabel")
                onClicked: plume.setPref("mail_board_folded", !board.folded)
                background: Rectangle {
                    // round at the top like the sheet, square where the lines begin
                    radius: 11
                    color: head.hovered ? Qt.tint(board.c.tint, Qt.alpha(board.c.accent, 0.07)) : board.c.tint
                    anchors { fill: parent; margins: 1 }
                    border.width: head.visualFocus ? 2 : 0; border.color: board.c.saffron
                    Rectangle { visible: !board.folded; anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 11; color: parent.color }
                }
                contentItem: RowLayout {
                    spacing: 10
                    Icon { Layout.leftMargin: 14; name: "ornis"; size: 17; color: board.c.accent }
                    Text {
                        id: label
                        readonly property int people: OrnisWaiting.lines("reply", board.box).length
                        readonly property int late: OrnisWaiting.lines("wait", board.box).length
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: people ? OrnisMail.n("boardTitle", people) : late ? OrnisMail.n("boardTitleWait", late) : OrnisMail.t("boardKnow")
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Bold
                        color: board.c.text
                    }
                    Icon { Layout.rightMargin: 14; name: board.folded ? "chevronDown" : "chevronUp"; size: 15; color: board.c.muted }
                }
            }
            Repeater {
                model: board.folded ? [] : board.groups
                ColumnLayout {
                    id: group
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: 0
                    Rectangle { visible: group.index > 0; Layout.fillWidth: true; implicitHeight: 1; color: board.c.hairline }
                    Text {
                        textFormat: Text.PlainText
                        visible: board.groups.length > 1
                        Layout.leftMargin: 14; Layout.topMargin: 12
                        text: group.modelData.title
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                        color: board.c.muted
                        Accessible.role: Accessible.Heading
                    }
                    Repeater {
                        model: group.modelData.lines
                        Rectangle {
                            id: line
                            required property var modelData
                            required property int index
                            readonly property string kind: modelData.kind
                            readonly property bool first: index + group.index === 0      // one button stands out: the first thing to do
                            readonly property var files: OrnisWaiting.filesOf(modelData)
                            readonly property var known: { OrnisMail.readRevision; const k = OrnisMail.readingOf[modelData.mid.toLowerCase()]
                                                           return kind === "reply" && k && OrnisMail.aid("reply") && k.reading.presets.length ? k : null }
                            objectName: "boardLine"
                            Layout.fillWidth: true
                            implicitHeight: grid.implicitHeight + 22
                            color: "transparent"
                            // inside the frame, whose sides it would cover
                            Rectangle { anchors { fill: parent; leftMargin: 6; rightMargin: 6; topMargin: 4; bottomMargin: 4 } radius: 8; color: over.hovered && !acts.hovered ? board.c.bg : "transparent" }
                            Rectangle { visible: line.index > 0; width: parent.width; height: 1; color: board.c.hairline }
                            HoverHandler { id: over; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: board.show(line.modelData) }
                            RowLayout {
                                id: grid
                                anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 14; rightMargin: 12; topMargin: 11 }
                                spacing: 10
                                Avatar { Layout.alignment: Qt.AlignTop; size: 32; initials: line.modelData.initials; tint: line.modelData.tint }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    RowLayout {
                                        Layout.fillWidth: true
                                        spacing: 8
                                        AbstractButton {
                                            id: name
                                            Layout.fillWidth: true
                                            Accessible.name: line.modelData.name
                                            onClicked: board.show(line.modelData)
                                            background: Rectangle { color: "transparent"; radius: 4; border.width: name.visualFocus ? 2 : 0; border.color: board.c.saffron }
                                            contentItem: Text { textFormat: Text.PlainText; text: line.modelData.name; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: board.c.text }
                                        }
                                        Text {
                                            textFormat: Text.PlainText
                                            text: line.kind === "wait" ? OrnisMail.n("boardDays", Math.max(1, Math.floor((OrnisMail.now() - line.modelData.at) / 86400))) : line.kind === "meet" ? OrnisMail.hour(line.modelData.event.start) : board.dateOf(line.modelData.at)
                                            font.family: "JetBrains Mono"; font.pixelSize: 12
                                            color: board.c.muted
                                        }
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: OrnisMail.whole(line.modelData.line)
                                        wrapMode: Text.Wrap
                                        lineHeight: 1.15
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                        color: board.c.text
                                    }
                                    RowLayout {
                                        visible: line.files.length > 0
                                        Layout.fillWidth: true
                                        spacing: 6
                                        Icon { name: "document"; size: 14; color: board.c.famDocs }
                                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: line.files.length ? OrnisMail.t("noteFileFound", { f: line.files[0].name }) : ""; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: board.c.muted }
                                    }
                                    Flow {
                                        id: acts
                                        readonly property bool hovered: touch.hovered
                                        visible: line.kind !== "know"
                                        Layout.fillWidth: true
                                        Layout.topMargin: 5
                                        spacing: 6
                                        HoverHandler { id: touch }
                                        OButton {
                                            objectName: "boardMain"
                                            height_: 30; iconSize: 15
                                            kind: line.first ? "primary" : "secondary"
                                            iconName: line.kind === "meet" ? "calendar" : line.kind === "do" ? "checklist" : line.kind === "reply" && line.files.length ? "clip" : "edit"
                                            text: line.kind === "meet" ? OrnisMail.t("prepare") : line.kind === "wait" ? OrnisMail.t("boardFollow") : line.kind === "do" ? OrnisMail.t("boardTask")
                                                : line.files.length ? OrnisMail.t("boardAttach") : line.known ? line.known.reading.presets[0].label : OrnisMail.t("boardAnswer")
                                            onClicked: line.kind === "meet" ? board.show(line.modelData) : line.kind === "wait" ? board.followRequested(line.modelData)
                                                     : line.kind === "do" ? plume.addTaskFromPassage(line.modelData.line, line.modelData.due, line.modelData.subject, line.modelData.mid)
                                                     : line.files.length ? board.attachRequested(line.modelData, line.files)
                                                     : line.known ? board.presetRequested(line.modelData, line.known) : board.answerRequested(line.modelData)
                                        }
                                        OButton {
                                            visible: line.kind === "reply" && (line.files.length > 0 || !!line.known) || line.kind === "do" && line.files.length > 0
                                            height_: 30; iconSize: 15
                                            iconName: line.kind === "do" ? "clip" : ""
                                            text: OrnisMail.t(line.kind === "do" ? "boardAttach" : line.files.length ? "boardAnswer" : "boardChoose")
                                            onClicked: line.kind === "do" ? board.attachRequested(line.modelData, line.files) : board.answerRequested(line.modelData)
                                        }
                                        OButton {
                                            objectName: "boardDone"
                                            visible: line.kind !== "meet"
                                            height_: 30; iconSize: 14
                                            kind: "quiet"; iconName: "check"
                                            text: OrnisMail.t(line.kind === "wait" ? "followDone" : "boardDone")
                                            onClicked: board.settle(line.modelData)
                                        }
                                    }
                                }
                                OButton {
                                    visible: line.kind === "know" || line.kind === "meet"
                                    Layout.alignment: Qt.AlignTop
                                    kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11
                                    tip: OrnisMail.t("boardDone")
                                    onClicked: board.settle(line.modelData)
                                }
                            }
                        }
                    }
                    OButton {
                        visible: group.modelData.all > group.modelData.lines.length
                        Layout.leftMargin: 46; Layout.bottomMargin: 10
                        kind: "quiet"; height_: 30
                        text: OrnisMail.n("boardMore", group.modelData.all - group.modelData.lines.length)
                        onClicked: { const next = Object.assign({}, board.more); next[group.modelData.key] = true; board.more = next }
                    }
                }
            }
            Rectangle { visible: board.lettersShown && board.groups.length > 0; Layout.fillWidth: true; implicitHeight: 1; color: board.c.hairline }
            AbstractButton {
                id: lettersHead
                objectName: "lettersHead"
                visible: board.lettersShown
                Layout.fillWidth: true
                implicitHeight: 44
                hoverEnabled: true
                Accessible.name: OrnisMail.t("letters") + ", " + lettersCount.text
                Accessible.checkable: true
                Accessible.checked: board.lettersOpen
                onClicked: { OrnisWaiting.letterProblem = null; plume.setPref("mail_letters_open", !board.lettersOpen) }
                background: Rectangle {
                    anchors { fill: parent; margins: 1 }
                    radius: 11
                    color: lettersHead.hovered ? board.c.bg : "transparent"
                    border.width: lettersHead.visualFocus ? 2 : 0; border.color: board.c.saffron
                }
                contentItem: RowLayout {
                    spacing: 10
                    Icon { Layout.leftMargin: 14; name: "mail"; size: 16; color: board.c.muted }
                    Text { textFormat: Text.PlainText; text: OrnisMail.t("letters"); font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: board.c.text }
                    Text {
                        id: lettersCount
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: board.letters.reduce((n, x) => n + x.ids.length, 0)
                        font.family: "JetBrains Mono"; font.pixelSize: 12
                        color: board.c.muted
                    }
                    Icon { Layout.rightMargin: 14; name: board.lettersOpen ? "chevronUp" : "chevronDown"; size: 15; color: board.c.muted }
                }
            }
            ColumnLayout {
                visible: board.lettersShown && board.lettersOpen
                Layout.fillWidth: true
                Layout.bottomMargin: 10
                spacing: 0
                OrnisProblem { Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 12; Layout.bottomMargin: 6; problem: OrnisWaiting.letterProblem; retriable: false; onClosed: OrnisWaiting.letterProblem = null }
                Repeater {
                    model: board.lettersShown && board.lettersOpen ? board.letters : []
                    AbstractButton {
                        id: letter
                        required property var modelData
                        objectName: "letterLine"
                        Layout.fillWidth: true
                        implicitHeight: letterRow.implicitHeight + 14
                        hoverEnabled: true
                        Accessible.name: modelData.name + ", " + letterText.plain
                        onClicked: { OrnisWaiting.keepLetter(modelData.first.row); board.openRequested(modelData.first.row) }
                        background: Rectangle { anchors { fill: parent; leftMargin: 6; rightMargin: 6 } radius: 8; color: letter.hovered ? board.c.bg : "transparent"; border.width: letter.visualFocus ? 2 : 0; border.color: board.c.saffron }
                        contentItem: Item {
                            RowLayout {
                                id: letterRow
                                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 14; rightMargin: 14 }
                                spacing: 10
                                Text {
                                    id: letterText
                                    readonly property string plain: letter.modelData.line || letter.modelData.first.row.subject || OrnisMail.t("noSubject")
                                    Layout.fillWidth: true
                                    textFormat: Text.StyledText
                                    text: "<b>" + OrnisMail.esc(letter.modelData.name + (letter.modelData.ids.length > 1 ? " (" + letter.modelData.ids.length + ")" : "")) + "</b>&nbsp; " + OrnisMail.esc(OrnisMail.whole(plain))
                                    wrapMode: Text.Wrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                                    color: board.c.text
                                }
                                Text { textFormat: Text.PlainText; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2; text: OrnisMail.shortDate(letter.modelData.at); font.family: "JetBrains Mono"; font.pixelSize: 12; color: board.c.muted }
                            }
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    Layout.leftMargin: 14; Layout.rightMargin: 12; Layout.topMargin: 6
                    spacing: 6
                    OButton { objectName: "lettersArchive"; height_: 30; iconSize: 15; iconName: "archive"; text: OrnisMail.t("cleanArchiveAll"); onClicked: mail.moveTo([].concat(...board.letters.map(x => x.ids)), "archive") }
                    OButton {
                        objectName: "lettersLeave"
                        visible: !!board.neverOpened
                        height_: 30; iconSize: 14; kind: "quiet"; iconName: "close"
                        text: board.neverOpened ? OrnisMail.t("lettersLeave", { s: board.neverOpened.name.length > 28 ? board.neverOpened.name.slice(0, 27) + "…" : board.neverOpened.name }) : ""
                        tip: OrnisMail.t("cleanNever")
                        onClicked: board.leaveRequested(board.neverOpened)
                    }
                }
            }
        }
    }
    signal settled(string text, var undo)
    function settle(line) {
        OrnisWaiting.settle(line, true)
        if (line.kind !== "wait" && line.kind !== "meet") settled(OrnisMail.t("boardSettled"), () => OrnisWaiting.settle(line, false))
    }
}
