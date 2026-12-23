// The journal: one page a day, in the folder and under the name the web gives them. The month at the left, the page one writes
// in first, the days before it under it as on paper; in the margin of a day, its events and the notes written that day.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/safe.js" as Safe

Item {
    id: journal
    readonly property var c: theme.c
    property bool compact: false
    property string iso: ""                          // the day one writes in
    property string key: ""                          // its page, "" as long as nothing is written
    property int year: 2026
    property int month: 1
    property var weeks: []
    property var before: []                          // the days under it
    property int shown: 8
    readonly property string now: Qt.formatDate(new Date(), "yyyy-MM-dd")
    signal picked(string key)
    signal foldersRequested()

    function open(day) {
        text.flush()
        iso = day || now
        year = parseInt(iso.slice(0, 4)); month = parseInt(iso.slice(5, 7))
        shown = 8
        read()
        text.contentY = 0
        load()
    }
    function load() {
        const page = desk.journal(iso)[0] || {}
        const other = page.key || ""
        if (text.key !== other) text.flush()
        text.key = other; key = other
        text.load(other ? notes.detail(other).content : "")
        notes.setOpen(other)
        if (iso === now && !other) Qt.callLater(() => first.forceActiveFocus())
    }
    function read() {
        if (!iso) return
        weeks = desk.month(year, month)
        const pages = desk.journal(iso)
        before = pages.slice(1)
    }
    // the first word of a blank day makes its page
    function begin(words) {
        const k = desk.openDay(iso)
        if (!k) return
        const content = notes.detail(k).content
        notes.setContent(k, content + words, content)
        first.clear()
        load()
        text.area.forceActiveFocus()
        text.area.cursorPosition = text.area.length
        read()
    }
    function flush() { text.flush() }
    function openMonth(b) { const p = b.mapToItem(journal, b.width, b.height + 6); monthMenu.x = p.x - monthMenu.width; monthMenu.y = p.y; monthMenu.open() }
    function shift(by) { let m = month + by; if (m < 1) { m = 12; year-- } if (m > 12) { m = 1; year++ } month = m; weeks = desk.month(year, month) }
    onVisibleChanged: if (!visible) text.flush(); else if (iso) { read(); load() }
    Timer { id: later; interval: 250; onTriggered: { journal.read(); if (!journal.key && desk.journal(journal.iso)[0].key) journal.load() } }
    Connections { target: desk; enabled: journal.visible; function onHomeChanged() { later.restart() } }
    Connections { target: notes; enabled: journal.visible; function onNoteUpdated(k) { if (k === journal.key) text.takeRemote(notes.detail(k).content) } }

    Rectangle { anchors.fill: parent; color: journal.c.bg }

    // ---- the month
    MonthPane { id: month_; x: 20; y: 20; width: 248; visible: !journal.compact }
    // the window narrow: the month opens from its button
    Popup {
        id: monthMenu
        width: 288; padding: 18; margins: 8
        background: Rectangle { radius: 12; color: journal.c.overlay; border.width: 1; border.color: journal.c.overlayLine }
        MonthPane { anchors.fill: parent }
    }
    component MonthPane: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            spacing: 0
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.leftMargin: 6; text: desk.monthName(journal.year, journal.month); font.family: "Schibsted Grotesk"; font.pixelSize: 17; font.weight: Font.Bold; color: journal.c.text }
            OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronLeft"; tip: app.t.month_before; onClicked: journal.shift(-1) }
            OButton { kind: "quiet"; implicitWidth: 32; height_: 32; iconName: "chevronRight"; tip: app.t.month_after; onClicked: journal.shift(1) }
        }
        Grid {
            id: grid
            Layout.fillWidth: true
            columns: 7
            readonly property real side: width / 7
            Repeater {
                model: app.t.weekdays.split(",")
                Text { required property string modelData; textFormat: Text.PlainText; width: grid.side; height: 24; text: modelData[0].toUpperCase(); horizontalAlignment: Text.AlignHCenter; font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.Medium; color: journal.c.muted }
            }
            Repeater {
                model: journal.weeks
                AbstractButton {
                    id: day
                    required property var modelData
                    readonly property bool on: modelData.iso === journal.iso
                    width: grid.side; height: 38
                    hoverEnabled: true
                    Accessible.name: desk.dayTitle(modelData.iso)
                    onClicked: { journal.open(modelData.iso); monthMenu.close() }
                    background: Rectangle {
                        anchors.fill: parent; anchors.margins: 1
                        radius: 8
                        color: day.on ? journal.c.action : day.hovered ? journal.c.hover : "transparent"
                        border.width: day.visualFocus ? 2 : day.modelData.today && !day.on ? 1.5 : 0
                        border.color: day.visualFocus ? journal.c.saffron : journal.c.action
                    }
                    contentItem: Item {
                        Text { textFormat: Text.PlainText; anchors.horizontalCenter: parent.horizontalCenter; y: 7; text: day.modelData.day; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: day.modelData.page || day.on ? Font.Bold : Font.Normal; color: day.on ? journal.c.actionText : day.modelData.other ? journal.c.faint : journal.c.text }
                        Rectangle { visible: day.modelData.n > 0; anchors.horizontalCenter: parent.horizontalCenter; y: 28; width: 3 + day.modelData.n * 3; height: 2.5; radius: 1; color: journal.c.saffron }
                    }
                }
            }
        }
        OButton { text: app.t.today; enabled: journal.iso !== journal.now; onClicked: { journal.open(journal.now); monthMenu.close() } }
    }

    component SideTitle: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: journal.c.muted; bottomPadding: 2 }
    component SideTime: Text { textFormat: Text.PlainText; width: 58; font.family: "JetBrains Mono"; font.pixelSize: 11; color: journal.c.muted; topPadding: 2 }
    // the events of a day and what was written that day
    component DaySide: Column {
        id: side
        property string day
        property var events: []
        property var written: []
        function read() { if (day) { events = desk.events(day); written = desk.notesOf(day) } }
        width: parent ? parent.width : 0
        topPadding: 22; leftPadding: 18; rightPadding: 14; bottomPadding: 20
        spacing: 6
        onDayChanged: read()
        Component.onCompleted: read()
        Connections { target: desk; function onEventsReady(iso, found) { if (iso === side.day) side.events = found } }
        SideTitle { visible: side.events.length > 0; text: app.t.agenda_of_day }
        Repeater {
            model: side.events
            Row {
                required property var modelData
                spacing: 4
                SideTime { text: modelData.time; color: modelData.now ? journal.c.saffronInk : journal.c.muted }
                Column {
                    width: side.width - side.leftPadding - side.rightPadding - 62
                    Text { textFormat: Text.PlainText; width: parent.width; text: modelData.title; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: journal.c.text }
                    Text { textFormat: Text.PlainText; visible: text !== ""; width: parent.width; text: modelData.now ? app.t.now : modelData.place || ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: journal.c.muted }
                }
            }
        }
        SideTitle { visible: side.written.length > 0; topPadding: side.events.length ? 10 : 0; text: app.t.notes_of_day }
        Repeater {
            model: side.written
            Row {
                required property var modelData
                spacing: 4
                SideTime { text: modelData.time; topPadding: 6 }
                OButton { height_: 28; kind: "quiet"; leading: true; width: Math.min(implicitWidth, side.width - side.leftPadding - side.rightPadding - 62); clip: true; text: modelData.title; onClicked: journal.picked(modelData.key) }
            }
        }
    }

    // ---- the pages
    Surface {
        id: leaf
        anchors { left: journal.compact ? parent.left : month_.right; right: parent.right; top: parent.top; bottom: parent.bottom; margins: 16; leftMargin: journal.compact ? 16 : 20 }
        clip: true
        NoteText {
            id: text
            anchors.fill: parent
            helper: journalHelper
            look: { looks; return desk.look(journal.key) }
            property int looks: 0
            Connections { target: desk; function onLooksChanged() { text.looks++ } function onPrefsChanged() { text.looks++ } }
            readOnly: journal.key === ""
            area.visible: journal.key !== ""
            asideWidth: leaf.width > 720 ? 260 : 0
            aside: Item {
                implicitHeight: today.implicitHeight
                Rectangle { width: 1; height: parent.height; color: journal.c.saffron }
                DaySide { id: today; day: journal.iso }
            }
            onContentYChanged: if (journal.shown < journal.before.length && contentY + height > contentHeight - 600) journal.shown += 8
            header: Column {
                width: parent ? parent.width : 0
                topPadding: journal.compact ? 8 : 16
                RowLayout {
                    visible: journal.compact
                    x: 12; width: parent.width - 24
                    spacing: 2
                    OButton { kind: "quiet"; implicitWidth: 36; iconName: "sidebar"; tip: app.t.folders; onClicked: journal.foldersRequested() }
                    Item { Layout.fillWidth: true }
                    OButton { visible: journal.iso !== journal.now; kind: "quiet"; text: app.t.today; onClicked: journal.open(journal.now) }
                    OButton {
                        id: monthButton
                        kind: "quiet"; implicitWidth: 36; iconName: "calendar"; tip: desk.monthName(journal.year, journal.month)
                        onClicked: journal.openMonth(monthButton)
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    visible: journal.key === ""
                    x: text.area ? text.area.side : 28; width: parent.width - 2 * x
                    topPadding: 12
                    text: journal.iso ? desk.dayTitle(journal.iso) : ""
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 29; font.weight: Font.Bold
                    color: journal.c.text
                }
                Item { width: 1; height: first.visible ? 10 : 0 }
                TextArea {
                    id: blank
                    visible: journal.key === ""
                    x: (text.area ? text.area.side : 28) - 6; width: parent.width - 2 * x
                    height: visible ? Math.max(120, implicitHeight) : 0
                    placeholderText: journal.iso === journal.now ? app.t.journal_ph : app.t.journal_empty
                    Accessible.name: placeholderText
                    placeholderTextColor: journal.c.muted
                    wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText
                    font.family: "Schibsted Grotesk"; font.pixelSize: 17
                    color: journal.c.text
                    leftPadding: 6; rightPadding: 6
                    background: null
                    onTextChanged: if (blank.text.trim() && journal.key === "") { const words = blank.text; Qt.callLater(() => journal.begin(words)) }
                    Component.onCompleted: first.target = blank
                }
            }
            footer: Column {
                id: past
                width: parent ? parent.width : 0
                bottomPadding: 60
                Repeater {
                    model: journal.before.slice(0, journal.shown)
                    Item {
                        id: page
                        required property var modelData
                        width: past.width
                        height: said.implicitHeight + 34
                        Rectangle { width: parent.width; height: 1; color: journal.c.hairline }
                        HoverHandler { id: over }
                        Rectangle { anchors.fill: parent; anchors.topMargin: 1; color: over.hovered ? Qt.alpha(journal.c.hover, 0.5) : "transparent" }
                        Column {
                            id: said
                            x: text.area.side; y: 20
                            width: parent.width - 2 * x
                            spacing: 8
                            Text { textFormat: Text.PlainText; width: parent.width; text: page.modelData.title; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 22; font.weight: Font.Bold; color: journal.c.text }
                            Text { width: parent.width; textFormat: Text.MarkdownText; linkColor: journal.c.accent; text: Safe.noPictures(page.modelData.content.replace(/\[\^comment-[\w-]+\]/g, "")); wrapMode: Text.Wrap; lineHeight: 1.3; font.family: "Schibsted Grotesk"; font.pixelSize: 16; color: journal.c.body; onLinkActivated: link => notes.openLink(link) }
                        }
                        TapHandler { onTapped: journal.open(page.modelData.iso) }
                    }
                }
            }
        }
    }
    QtObject {
        id: first
        property var target: null
        readonly property bool visible: journal.key === ""
        function forceActiveFocus() { if (target && target.visible) target.forceActiveFocus() }
        function clear() { if (target) target.clear() }
    }
}
