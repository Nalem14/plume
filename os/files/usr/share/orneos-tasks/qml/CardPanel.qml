// The card of a task: its title, when, the timer, everything it holds (each line opens what changes it), its steps, its note, what it
// is linked to. All is written at once, nothing to save.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "look.js" as Look

Rectangle {
    id: panel
    readonly property var k: tasks.card
    property string shown                          // the task written in the fields
    property bool noteOpen: false
    property string fieldOpen                      // « location » or « url » being typed
    property bool floating: false
    color: theme.c.card
    function take() {                              // another task, or the same one changed elsewhere: never over what is being typed
        const fresh = k.key !== shown
        if (fresh) { shown = k.key || ""; noteOpen = false; fieldOpen = ""; sub.text = ""; flick.contentY = 0 }
        if (fresh || !title.activeFocus) title.text = k.title || ""
    }
    onKChanged: take()
    Component.onCompleted: take()
    function editTitle() { title.forceActiveFocus(); title.selectAll() }
    function keepTitle() { if (k.key === shown && k.edit && title.text.trim() && title.text.trim() !== k.title) tasks.act("text", [shown, "title", title.text.trim()]); else if (k.key === shown && !title.text.trim()) title.text = k.title || "" }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onPressed: panel.forceActiveFocus() }
    RectangularShadow { visible: panel.floating; z: -1; anchors.fill: parent; blur: 40; color: theme.c.shadow }
    Rectangle { width: 1; height: parent.height; color: theme.c.line }

    RowLayout {
        id: bar
        x: 16; y: 8; width: parent.width - 26; height: 38
        spacing: 2
        Chip { id: listChip; text: panel.k.list || ""; tint: Look.ink(panel.k.color, theme.c); most: 180; trail: panel.k.edit ? "chevronDown" : ""; enabled: !!panel.k.edit; tip: app.words.moveToList; onClicked: win.menu("lists", [[panel.k.key]], listChip) }
        Item { Layout.fillWidth: true }
        IconBtn { visible: !!panel.k.edit && !panel.k.closed; iconName: "target"; tip: app.words.focus + "  (F)"; onClicked: tasks.act("focus", [panel.k.key]) }
        IconBtn { visible: !!panel.k.edit; iconName: "star"; filled: !!panel.k.star; tone: panel.k.star ? theme.c.saffron : hovered ? theme.c.text : theme.c.muted; tip: app.words.important + "  (S)"; onClicked: tasks.act("star", [[panel.k.key]]) }
        IconBtn { id: more; iconName: "more"; tip: app.words.more; onClicked: win.menu("task", [panel.k.key], more) }
        IconBtn { iconName: "close"; tip: app.words.close; onClicked: tasks.act("close", []) }
    }
    Flickable {
        id: flick
        anchors.fill: parent; anchors.topMargin: 48; anchors.leftMargin: 1
        contentHeight: col.height + 40
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        DropArea {                                 // a mail, a note, a file, another task held above the card: linked to it
            id: linkDrop
            width: flick.width; height: Math.max(flick.height, flick.contentHeight)
            enabled: !!panel.k.edit
            onEntered: drag => { drag.accepted = win.takes(drag) && win.dragged.indexOf(panel.k.key) < 0 }
            onDropped: drop => { if (drop.formats.indexOf("application/x-orneos-link") >= 0) { tasks.addLinks(panel.k.key, String(drop.getDataAsString("application/x-orneos-link"))); drop.accept(Qt.LinkAction) } else win.dropped(drop, "into:" + panel.k.key, null) }
        }
        Column {
            id: col
            x: 18; y: 6; width: flick.width - 36
            spacing: 0

            Notice { visible: !!panel.k.failed; width: parent.width; bad: true; icon: "warning"; text: panel.k.failed || ""; button: app.words.retry; button2: app.words.discard; onPressed: tasks.act("resend", [panel.k.key]); onPressed2: tasks.act("askGiveUp", [panel.k.key]) }
            Item { visible: !!panel.k.failed; width: 1; height: 10 }
            Repeater {
                model: panel.k.clash || []
                Column {
                    id: clash
                    required property var modelData
                    width: col.width; bottomPadding: 10
                    Notice {
                        width: parent.width; icon: "people"; text: clash.modelData.text
                        button: clash.modelData.mine + "  (" + app.words.yours + ")"; button2: clash.modelData.theirs + "  (" + app.words.theirs + ")"
                        onPressed: tasks.act("clash", [panel.k.key, clash.modelData.i, true]); onPressed2: tasks.act("clash", [panel.k.key, clash.modelData.i, false])
                    }
                }
            }
            Notice { visible: !!panel.k.note; width: parent.width; icon: panel.k.board ? "kanban" : "lock"; text: panel.k.note || ""; button: panel.k.board ? app.words.open : ""; onPressed: tasks.act("openCard", [panel.k.key]) }
            Item { visible: !!panel.k.note; width: 1; height: 10 }

            AbstractButton {
                id: up
                visible: !!panel.k.up
                hoverEnabled: true; focusPolicy: Qt.TabFocus
                height: visible ? 26 : 0; width: Math.min(col.width, upRow.implicitWidth)
                Accessible.name: panel.k.up ? panel.k.up.title : ""
                onClicked: tasks.act("open", [panel.k.up.key])
                background: null
                contentItem: Row { id: upRow; spacing: 6; Icon { anchors.verticalCenter: parent.verticalCenter; name: "subtask"; size: 15; color: up.hovered ? theme.c.action : theme.c.muted } Say { text: panel.k.up ? panel.k.up.title : ""; font.pixelSize: 13; width: Math.min(implicitWidth, col.width - 22); color: up.hovered ? theme.c.action : theme.c.muted } }
            }
            Item {
                width: parent.width; height: Math.max(32, title.implicitHeight) + 20
                Tick { x: 0; y: 8; size: 27; row: panel.k.row || ({}) }
                TextArea {
                    id: title
                    objectName: "title"
                    x: 40; y: 6; width: parent.width - 40
                    padding: 0
                    readOnly: !panel.k.edit
                    wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText
                    font.family: "Schibsted Grotesk"; font.pixelSize: 22; font.weight: Font.DemiBold; font.letterSpacing: -0.4
                    color: theme.c.text; selectionColor: theme.c.tint; selectedTextColor: theme.c.text
                    background: null
                    Accessible.name: app.words.title
                    onActiveFocusChanged: if (!activeFocus) panel.keepTitle()
                    Keys.onReturnPressed: { panel.keepTitle(); win.takeFocus() }
                    Keys.onEnterPressed: { panel.keepTitle(); win.takeFocus() }
                    Keys.onEscapePressed: { text = panel.k.title || ""; win.takeFocus() }
                }
            }
            Flow {
                visible: (panel.k.days || []).length > 0
                width: parent.width; spacing: 6; bottomPadding: 14
                Repeater {
                    model: panel.k.days || []
                    DayButton { required property var modelData; text: modelData.label; on: !!modelData.on; onClicked: tasks.act("day", [[panel.k.key], modelData.day]) }
                }
            }

            WorkBox { visible: !!panel.k.work; width: parent.width; w: panel.k.work || ({}); taskKey: panel.k.key || "" }
            Item { visible: !!panel.k.work; width: 1; height: 14 }

            // everything it holds, one line each
            Rectangle { width: parent.width; height: 1; color: theme.c.line }
            Repeater {
                model: panel.k.rows || []
                CardLine {
                    required property var modelData
                    width: col.width; r: modelData; edit: !!panel.k.edit; taskKey: panel.k.key || ""
                    typing: panel.fieldOpen === modelData.id
                    onTyped: open => { panel.fieldOpen = open ? modelData.id : ""; if (!open) win.takeFocus() }
                }
            }

            // its steps
            RowLayout {
                width: parent.width; height: 54
                spacing: 8
                Say { Layout.topMargin: 14; text: app.words.subtasks; font.pixelSize: 15; font.weight: Font.DemiBold }
                Say { Layout.topMargin: 14; text: panel.k.kidsText || ""; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                Item { Layout.fillWidth: true }
                IconBtn { Layout.topMargin: 14; visible: !!panel.k.anyDone; size: 30; iconName: panel.k.hideDone ? "eyeOff" : "eye"; tip: app.words[panel.k.hideDone ? "showDoneSubs" : "hideDoneSubs"]; onClicked: tasks.act("hideDone", [panel.k.key]) }
                OButton { Layout.topMargin: 14; visible: !!panel.k.canSplit && !panel.k.ghosts; height_: 30; iconName: "ornis"; iconSize: 17; text: app.words.split; onClicked: tasks.act("split", [panel.k.key]) }
            }
            Repeater {
                model: panel.k.kids || []
                Column {
                    id: kid
                    required property var modelData
                    width: col.width
                    TaskRow { width: parent.width; height: implicitHeight; row: kid.modelData; inCard: true }
                    Rectangle { width: parent.width; height: 1; color: theme.c.line }
                }
            }
            // proposed by Ornis from a menu: the card goes down to them
            Ghosts {
                id: ghosts
                visible: !!panel.k.ghosts; width: parent.width; g: panel.k.ghosts || ({ items: [] })
                onVisibleChanged: if (visible) goDown.restart()
                Timer {
                    id: goDown
                    interval: 80
                    onTriggered: { const y = ghosts.mapToItem(flick.contentItem, 0, 0).y; if (y + 160 > flick.contentY + flick.height) flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, y - 90)) }
                }
            }
            RowLayout {
                visible: !!panel.k.edit
                width: parent.width; height: 40
                spacing: 10
                Icon { name: "plus"; size: 19; color: sub.activeFocus ? theme.c.action : theme.c.muted }
                TextField {
                    id: sub
                    Layout.fillWidth: true
                    objectName: "addSub"
                    padding: 0; background: null; maximumLength: 500
                    placeholderText: app.words.addSub; placeholderTextColor: theme.c.muted
                    font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text; selectionColor: theme.c.tint; selectedTextColor: theme.c.text
                    onAccepted: if (text.trim()) { tasks.act("addSub", [panel.k.key, text.trim()]); text = "" }
                    Keys.onEscapePressed: { text = ""; win.takeFocus() }
                    Accessible.name: app.words.addSub
                }
            }
            Rectangle { visible: !!panel.k.edit; width: parent.width; height: sub.activeFocus ? 2 : 1; color: sub.activeFocus ? theme.c.action : "transparent" }

            // its note
            RowLayout {
                width: parent.width; height: 54
                Say { Layout.topMargin: 14; Layout.fillWidth: true; text: app.words.notes; font.pixelSize: 15; font.weight: Font.DemiBold }
                IconBtn { Layout.topMargin: 14; visible: !!panel.k.edit && !panel.noteOpen && !!panel.k.notes; size: 30; iconName: "edit"; iconSize: 16; tip: app.words.edit; onClicked: panel.noteOpen = true }
            }
            Loader {
                width: parent.width
                active: panel.noteOpen
                visible: active
                sourceComponent: OTextArea {
                    id: note
                    readonly property string of: panel.shown
                    width: col.width; implicitHeight: Math.max(120, textArea.implicitHeight + 4)
                    placeholderText: app.words.notesPh
                    Accessible.name: app.words.notes
                    property string task
                    function keep() { if (task && text !== was) tasks.act("text", [task, "notes", text]); was = text }
                    property string was
                    Component.onCompleted: { task = panel.k.key; was = panel.k.notes || ""; text = was; forceActiveFocus(); cursorPosition = length }
                    Component.onDestruction: keep()
                    onActiveFocusChanged: if (!activeFocus) { keep(); panel.noteOpen = false }
                    Keys.onEscapePressed: { keep(); panel.noteOpen = false; win.takeFocus() }
                }
            }
            NoteText { visible: !panel.noteOpen; width: parent.width; blocks: panel.k.blocks || []; edit: !!panel.k.edit; taskKey: panel.k.key || ""; onAsked: if (panel.k.edit) panel.noteOpen = true }

            // what it is linked to
            RowLayout {
                width: parent.width; height: 54
                Say { Layout.topMargin: 14; Layout.fillWidth: true; text: app.words.links; font.pixelSize: 15; font.weight: Font.DemiBold }
                OButton { id: linkBtn; Layout.topMargin: 14; visible: !!panel.k.edit; height_: 30; iconName: "plus"; iconSize: 16; text: app.words.linkIt; onClicked: win.menu("link", [panel.k.key], linkBtn) }
            }
            Say { visible: (panel.k.links || []).length === 0; width: parent.width; text: app.words.linksLead; wrapMode: Text.Wrap; color: theme.c.muted }
            Repeater {
                model: panel.k.links || []
                LinkRow { required property var modelData; width: col.width; l: modelData; edit: !!panel.k.edit; taskKey: panel.k.key || "" }
            }
            Say { topPadding: 20; width: parent.width; text: panel.k.history || ""; wrapMode: Text.Wrap; font.pixelSize: 13; lineHeight: 1.25; color: theme.c.muted }
        }
    }
    Rectangle {
        anchors.fill: parent; anchors.margins: 6; radius: 10; visible: linkDrop.containsDrag; color: Qt.alpha(theme.c.tint, 0.85); border.width: 2; border.color: theme.c.action
        Row { anchors.centerIn: parent; spacing: 10; Icon { name: "link"; size: 22; color: theme.c.action } Say { text: app.words.linkTo; font.pixelSize: 16; font.weight: Font.DemiBold; color: theme.c.tintText } }
    }

    component DayButton: AbstractButton {
        id: dayB
        property bool on: false
        implicitHeight: 32; implicitWidth: dayT.implicitWidth + 22
        hoverEnabled: true; focusPolicy: Qt.TabFocus
        Accessible.name: text; Accessible.checked: on
        background: Rectangle { radius: 6; color: dayB.on ? theme.c.tint : "transparent"; border.width: dayB.visualFocus ? 2 : 1; border.color: dayB.visualFocus ? theme.c.saffron : dayB.on || dayB.hovered ? theme.c.action : theme.c.line }
        contentItem: Item { Say { id: dayT; anchors.centerIn: parent; text: dayB.text; font.pixelSize: 13; font.weight: Font.DemiBold; color: dayB.on ? theme.c.action : theme.c.text } }
    }
}
