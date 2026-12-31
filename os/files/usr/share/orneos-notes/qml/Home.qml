// The home, as on the web: the day on its blue field, the sheet where one writes at once, the ruler of the last weeks, then
// the notes of the folder as cards (or lines), pinned first. The cards keep their place from one change to the next: only
// what is new moves, and only what is near the window is built.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "book"
import "components"
import "palette.js" as Palette

Item {
    id: home
    readonly property var c: theme.c
    readonly property var p: theme.dark ? Palette.dark : Palette.light
    property bool compact: false                 // the window narrow: the folders open from a button of the field
    readonly property bool bare: notes.query !== "" || notes.folder === "shared"
    readonly property bool asCards: desk.prefs.view !== "rows"
    property int shown: 60
    property var chosen: []
    property int anchor: -1
    signal picked(string key)
    signal newNote()
    signal newFrom(string template)
    signal journalRequested(string iso)
    signal voiceRequested()
    signal photoRequested()
    signal drawingRequested()
    signal tidyRequested()
    signal deleteRequested(var keys)
    signal moveRequested(var keys)
    signal tasksRequested(string key)
    signal shareRequested(string key)
    signal foldersRequested()
    signal noted(string key)

    function focusCards() { const it = items.itemAt(0); if (it && it.item) it.item.forceActiveFocus(); else page.forceActiveFocus() }
    function focusCapture() { page.contentY = 0; sheet.forceActiveFocus() }

    // ---- the notes: the same card for the same note
    property var cards: []
    property var byKey: ({})
    readonly property string place: notes.folder + "|" + notes.query
    onPlaceChanged: { shown = 60; chosen = []; anchor = -1; page.contentY = 0 }
    function read() {
        if (!visible) return
        cards = desk.cards
        const map = {}
        cards.forEach(r => map[r.key] = r)
        byKey = map
        fill()
        chosen = chosen.filter(k => map[k])
    }
    onVisibleChanged: read()
    Component.onCompleted: read()
    Connections { target: desk; function onHomeChanged() { home.read() } function onLooksChanged() { home.read() } }
    ListModel { id: model_ }
    function fill() {
        const next = cards.slice(0, shown)
        for (let i = 0; i < next.length; i++) {
            const row = { key: next[i].key, group: next[i][asCards ? "group" : "sectionLabel"] || "" }
            if (i >= model_.count) { model_.append(row); continue }
            const had = model_.get(i)
            if (had.key === row.key) { if (had.group !== row.group) model_.setProperty(i, "group", row.group); continue }
            let at = -1
            for (let j = i + 1; j < Math.min(model_.count, i + 40); j++) if (model_.get(j).key === row.key) { at = j; break }
            if (at > 0) { model_.move(at, i, 1); model_.setProperty(i, "group", row.group) }
            else model_.insert(i, row)
        }
        if (model_.count > next.length) model_.remove(next.length, model_.count - next.length)
        Qt.callLater(arrange)
    }
    onAsCardsChanged: { model_.clear(); fill() }
    onShownChanged: fill()
    property var headings: []
    function arrange() {
        const w = shelf.width, gap = asCards ? 14 : 0
        if (w <= 0) return
        const n = asCards ? Math.max(w < 330 ? 1 : 2, Math.min(5, Math.floor((w + gap) / 276))) : 1
        const cw = (w - gap * (n - 1)) / n
        let y = 0, tops = Array(n).fill(0), group = null
        const said = [], several = model_.count > 0 && (model_.get(0).group !== model_.get(model_.count - 1).group || model_.get(0).group !== app.t.recent)
        for (let i = 0; i < model_.count; i++) {
            const it = items.itemAt(i)
            if (!it) continue
            const g = model_.get(i).group
            if (g !== group) {
                group = g
                y = Math.max.apply(null, tops)
                if (several && g) { said.push({ text: g, y: y + (said.length ? 14 : 0) }); y += said.length > 1 ? 46 : 32 }
                tops = Array(n).fill(y)
            }
            const col = tops.indexOf(Math.min.apply(null, tops))
            it.width = cw
            it.x = col * (cw + gap)
            it.y = tops[col]
            tops[col] += it.height + gap
            it.settled = true
        }
        headings = said
        shelf.height = Math.max.apply(null, tops)
    }

    function pick(key, mod) {
        const keys = cards.map(r => r.key), at = keys.indexOf(key)
        if (mod === "" && !chosen.length) { picked(key); return }
        if (mod === "shift" && anchor >= 0) chosen = Array.from(new Set(chosen.concat(keys.slice(Math.min(anchor, at), Math.max(anchor, at) + 1))))
        else { const out = chosen.slice(), i = out.indexOf(key); if (i >= 0) out.splice(i, 1); else out.push(key); chosen = out; anchor = at }
    }

    Rectangle { anchors.fill: parent; color: home.c.bg }

    Flickable {
        id: page
        anchors.fill: parent
        contentHeight: field.height + below.height
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        onContentYChanged: if (home.shown < home.cards.length && contentY + height > contentHeight - 900) home.shown += 40
        focus: true
        Keys.onEscapePressed: event => { event.accepted = home.chosen.length > 0; home.chosen = [] }
        Keys.onDeletePressed: if (home.chosen.length) home.deleteRequested(home.chosen)
        Keys.onPressed: event => {
            if (event.key === Qt.Key_A && (event.modifiers & Qt.ControlModifier)) { home.chosen = home.cards.map(r => r.key); event.accepted = true }
        }

        // ---- the field
        Rectangle {
            id: field
            width: page.width
            height: inside.implicitHeight + (home.bare ? 44 : 30)
            color: home.p.field
            clip: true
            Repeater { model: Math.ceil(field.width / 48); Rectangle { required property int index; x: index * 48 + 47; width: 1; height: field.height; color: home.p.grid } }
            Repeater { model: Math.ceil(field.height / 48); Rectangle { required property int index; y: index * 48 + 47; width: field.width; height: 1; color: home.p.grid } }
            ColumnLayout {
                id: inside
                y: home.bare ? 22 : 30
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(1160, parent.width - (home.compact ? 40 : 80))
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    OButton { visible: home.compact; Layout.leftMargin: -8; kind: "quiet"; onDark: true; implicitWidth: 36; iconName: "sidebar"; tip: app.t.folders; onClicked: home.foldersRequested() }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: desk.today
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: home.compact ? 26 : 34; font.weight: Font.ExtraBold; font.letterSpacing: -1
                        color: "#FFFFFF"
                        Accessible.role: Accessible.Heading
                    }
                }
                Surface {
                    visible: !home.bare
                    Layout.fillWidth: true
                    Layout.topMargin: 18
                    implicitHeight: writing.implicitHeight
                    radius: 12
                    color: home.c.card
                    ColumnLayout {
                        id: writing
                        width: parent.width
                        spacing: 0
                        ScrollView {
                            Layout.fillWidth: true
                            Layout.preferredHeight: Math.min(sheet.implicitHeight, home.height * 0.5)
                            contentWidth: availableWidth
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                            TextArea {
                                id: sheet
                                leftPadding: 20; rightPadding: 20; topPadding: 19; bottomPadding: 8
                                placeholderText: notes.folder.indexOf("folder:") === 0 && notes.folder !== "folder:" || notes.folder.indexOf("tag:") === 0 ? app.t.capture_in.replace("%1", notes.heading) : app.t.capture_ph
                                Accessible.name: app.t.new_note
                                wrapMode: TextEdit.Wrap
                                textFormat: TextEdit.PlainText
                                font.family: "Schibsted Grotesk"; font.pixelSize: 18
                                color: home.c.text
                                placeholderTextColor: home.c.muted
                                selectionColor: home.c.tint; selectedTextColor: home.c.text
                                selectByMouse: true
                                background: null
                                // what is typed stays there, on this computer, until « Noter »
                                Component.onCompleted: text = app.prefs.capture || ""
                                onTextChanged: keep.restart()
                                Timer { id: keep; interval: 400; onTriggered: app.setPref("capture", sheet.text) }
                                readonly property bool listing: /^\s*- \[/.test(text)
                                function toList() {
                                    text = listing ? text.replace(/^- \[[ x]\] ?/gm, "") : text.split("\n").map(l => /^\s*- \[/.test(l) ? l : "- [ ] " + l).join("\n")
                                    cursorPosition = length
                                    forceActiveFocus()
                                }
                                function save() {
                                    const key = desk.capture(text)
                                    if (!key) { forceActiveFocus(); return }
                                    clear()
                                    keep.stop(); app.setPref("capture", "")
                                    home.noted(key)
                                }
                                Keys.onEscapePressed: page.forceActiveFocus()
                                Keys.onPressed: event => {
                                    if (event.key !== Qt.Key_Return && event.key !== Qt.Key_Enter) return
                                    if (event.modifiers & Qt.ControlModifier) { save(); event.accepted = true; return }
                                    if (event.modifiers & Qt.ShiftModifier) return
                                    const from = text.lastIndexOf("\n", cursorPosition - 1) + 1
                                    const m = /^(\s*)(- \[[ x]\] |[-*] |(\d+)\. )(.*)$/.exec(text.slice(from, cursorPosition))
                                    if (!m) return
                                    event.accepted = true
                                    if (!m[4]) remove(from, cursorPosition)
                                    else insert(cursorPosition, "\n" + m[1] + (m[3] ? (parseInt(m[3]) + 1) + ". " : m[2].replace("x", " ")))
                                }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.bottomMargin: 10
                            spacing: 2
                            readonly property bool words: width > 620
                            component Tool: OButton { property string label; kind: "quiet"; height_: 36; text: parent.words ? label : ""; tip: parent.words ? "" : label; implicitWidth: parent.words ? implicitContentWidth + 24 : 40 }
                            Tool { iconName: "checklist"; label: app.t.list; onClicked: sheet.toList() }
                            Tool { visible: ornis.canDictate; iconName: "mic"; label: app.t.dictate; onClicked: home.voiceRequested() }
                            Tool { iconName: "scan"; label: app.t.photo_text; onClicked: home.photoRequested() }
                            Tool { iconName: "edit"; label: app.t.drawing; onClicked: home.drawingRequested() }
                            Tool {
                                id: template
                                iconName: "document"; label: app.t.template
                                onClicked: templates.open()
                                OMenu {
                                    id: templates
                                    y: template.height + 6; implicitWidth: 280
                                    Repeater {
                                        model: notes.templates
                                        OMenuItem { required property var modelData; text: modelData.title; iconName: modelData.own ? "note" : "sparkle"; onTriggered: home.newFrom(modelData.id) }
                                    }
                                }
                            }
                            Item { Layout.fillWidth: true }
                            OButton { kind: "primary"; height_: 36; implicitWidth: implicitContentWidth + 30; text: app.t.note_it; tip: "Ctrl+Entrée"; onClicked: sheet.save() }
                        }
                    }
                }
                // the ruler: seven weeks and today, one mark a note written that day
                Row {
                    id: ruler
                    visible: !home.bare
                    Layout.fillWidth: true
                    Layout.topMargin: 14
                    Layout.preferredHeight: 74
                    Accessible.role: Accessible.Grouping
                    Accessible.name: app.t.by_day
                    readonly property var days: desk.ruler
                    Repeater {
                        model: ruler.days
                        AbstractButton {
                            id: day
                            required property var modelData
                            required property int index
                            width: ruler.width / Math.max(1, ruler.days.length); height: 74
                            hoverEnabled: true
                            Accessible.name: modelData.tip
                            ToolTip.text: modelData.tip; ToolTip.visible: hovered; ToolTip.delay: 250
                            onClicked: home.journalRequested(modelData.iso)
                            Rectangle {
                                anchors.bottom: parent.bottom; anchors.horizontalCenter: parent.horizontalCenter
                                width: 1; height: day.modelData.monday ? 12 : 7
                                color: Qt.rgba(1, 1, 1, day.modelData.monday ? 0.75 : 0.4)
                            }
                            Rectangle {
                                anchors.bottom: parent.bottom; anchors.horizontalCenter: parent.horizontalCenter
                                width: 5; height: day.modelData.n * 9 * (day.hovered ? 1.12 : 1)
                                color: day.modelData.today || day.hovered || day.visualFocus ? "#F0A202" : Qt.rgba(1, 1, 1, 0.92)
                                Behavior on height { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                            }
                            Text {
                                textFormat: Text.PlainText
                                visible: day.modelData.label !== "" && (day.modelData.today || (!home.compact || Math.floor(day.index / 7) % 2 === 0) && day.index < ruler.days.length - 13)
                                y: 8
                                x: day.modelData.today ? parent.width / 2 + 4 - width : parent.width / 2
                                text: day.modelData.label
                                font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: day.modelData.today ? Font.Bold : Font.Medium
                                color: day.modelData.today ? "#FFFFFF" : "#D3DCF6"
                            }
                        }
                    }
                }
            }
        }

        // ---- the notes
        Item {
            id: below
            y: field.height
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(1160, page.width - (home.compact ? 40 : 80))
            height: bar.y - 20 + bar.height + 22 + Math.max(shelf.height, empty.visible ? empty.height : 0) + 70
            // the book being written
            Resume { id: resume; y: 24; width: parent.width; visible: d !== null && notes.folder === "all" && !home.bare; onChosen: (key, scene) => win.resumeBook(key, scene) }
            RowLayout {
                id: bar
                y: resume.visible ? resume.y + resume.height + 24 : 20
                width: parent.width
                height: 40
                spacing: 4
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: home.chosen.length ? app.plural("selected_count", home.chosen.length) : notes.heading
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 22; font.weight: Font.Bold; font.letterSpacing: -0.4
                    color: home.c.text
                    Accessible.role: Accessible.Heading
                }
                // several notes at once
                OButton {
                    readonly property bool allPinned: home.chosen.length > 0 && home.chosen.every(k => (home.byKey[k] || {}).pinned)
                    visible: home.chosen.length > 0; kind: "quiet"; implicitWidth: 36; iconName: "pushpin"; tip: allPinned ? app.t.unpin : app.t.pin
                    onClicked: { notes.pinMany(home.chosen, !allPinned); home.chosen = [] }
                }
                OButton { visible: home.chosen.length > 0; kind: "quiet"; implicitWidth: 36; iconName: "move"; tip: app.t.move_to; onClicked: home.moveRequested(home.chosen) }
                OButton { visible: home.chosen.length > 0; kind: "quiet"; implicitWidth: 36; iconName: "link"; tip: app.t.link_copy; onClicked: notes.copyLinks(home.chosen) }
                OButton { visible: home.chosen.length > 0; kind: "quiet"; implicitWidth: 36; iconName: "trash"; danger: true; tip: app.t.delete_note; onClicked: home.deleteRequested(home.chosen) }
                OButton { visible: home.chosen.length > 0; kind: "quiet"; implicitWidth: 36; iconName: "close"; iconSize: 15; tip: app.t.select_clear; onClicked: home.chosen = [] }
                OButton {
                    visible: !home.chosen.length && !home.bare && desk.untidy > 0
                    kind: "quiet"; iconName: "ornis"; text: home.compact ? "" : app.t.tidy_home; tip: home.compact ? app.t.tidy_home : ""
                    onClicked: home.tidyRequested()
                }
                OButton {
                    id: sortB
                    visible: !home.chosen.length
                    kind: "quiet"; implicitWidth: 36; iconName: "sort"; tip: app.t.view_options
                    onClicked: sortMenu.open()
                    OMenu {
                        id: sortMenu
                        y: sortB.height + 6; x: sortB.width - width
                        Repeater {
                            model: ["modified", "created", "title"]
                            OMenuItem { required property string modelData; text: app.t["sort_" + modelData]; iconName: desk.prefs.sort === modelData ? "check" : ""; onTriggered: desk.setPref("sort", modelData) }
                        }
                        Rectangle { width: parent.width; height: 1; color: home.c.hairline }
                        OMenuItem { text: app.t.group_dates; switchable: true; on: !!desk.prefs.group; onTriggered: desk.setPref("group", !desk.prefs.group) }
                        OMenuItem { text: app.t.checked_last; switchable: true; on: !!desk.prefs.checkedLast; onTriggered: desk.setPref("checkedLast", !desk.prefs.checkedLast) }
                    }
                }
                Rectangle {
                    visible: !home.chosen.length
                    implicitWidth: 86; implicitHeight: 36; radius: 8
                    color: home.c.hover
                    Row {
                        anchors.centerIn: parent
                        Repeater {
                            model: [{ id: "cards", icon: "grid", text: app.t.view_cards }, { id: "rows", icon: "listBullet", text: app.t.view_rows }]
                            AbstractButton {
                                id: way
                                required property var modelData
                                readonly property bool on: home.asCards === (modelData.id === "cards")
                                width: 40; height: 30
                                hoverEnabled: true
                                Accessible.role: Accessible.RadioButton
                                Accessible.name: modelData.text; Accessible.checked: on
                                ToolTip.text: modelData.text; ToolTip.visible: hovered; ToolTip.delay: 450
                                onClicked: desk.setPref("view", modelData.id)
                                background: Rectangle { radius: 6; color: way.on ? home.c.card : "transparent"; border.width: way.visualFocus ? 2 : 0; border.color: home.c.saffron }
                                contentItem: Item { Icon { anchors.centerIn: parent; name: way.modelData.icon; size: 17; color: way.on ? home.c.text : home.c.muted } }
                            }
                        }
                    }
                }
            }
            Item {
                id: shelf
                y: bar.y + bar.height + 14
                width: parent.width
                onWidthChanged: Qt.callLater(home.arrange)
                Repeater {
                    model: home.headings
                    Text {
                        required property var modelData
                        textFormat: Text.PlainText
                        y: modelData.y
                        text: modelData.text
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold
                        color: home.c.muted
                    }
                }
                Repeater {
                    id: items
                    model: model_
                    onItemAdded: Qt.callLater(home.arrange)
                    onItemRemoved: Qt.callLater(home.arrange)
                    Loader {
                        id: cell
                        required property string key
                        property bool settled: false
                        readonly property var r: home.byKey[key] || ({ key: key, title: "", text: "", preview: "", boxes: [] })
                        visible: settled
                        sourceComponent: home.asCards ? card_ : line_
                        onHeightChanged: Qt.callLater(home.arrange)
                        height: item ? item.implicitHeight : 0
                        Behavior on x { enabled: cell.settled && !resizing.running; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                        Behavior on y { enabled: cell.settled && !resizing.running; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                        Component {
                            id: card_
                            NoteCard {
                                r: cell.r
                                chosen: home.chosen.indexOf(cell.key) >= 0
                                dragKeys: chosen ? home.chosen : [cell.key]
                                showFolder: notes.folder.indexOf("folder:") !== 0 || notes.query !== ""
                                onPicked: mod => home.pick(cell.key, mod)
                                onMenuWanted: item => menu.openFor(cell.r, item)
                            }
                        }
                        Component { id: line_; NoteLine { r: cell.r; chosen: home.chosen.indexOf(cell.key) >= 0; dragKeys: chosen ? home.chosen : [cell.key]; onPicked: mod => home.pick(cell.key, mod); onMenuWanted: item => menu.openFor(cell.r, item) } }
                    }
                }
                Timer { id: resizing; interval: 250 }
                Connections { target: home; function onWidthChanged() { resizing.restart() } function onPlaceChanged() { resizing.restart() } }
            }
            ColumnLayout {
                id: empty
                visible: notes.state === "ready" && home.cards.length === 0
                y: shelf.y + 30
                width: Math.min(480, parent.width)
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 10
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: notes.query !== "" ? app.t.empty_search : app.t.no_note_title
                    wrapMode: Text.WordWrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 19; font.weight: Font.Bold
                    color: home.c.text
                }
                Text {
                    textFormat: Text.PlainText
                    visible: notes.query === ""
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: app.t.no_note_lead
                    wrapMode: Text.WordWrap; lineHeight: 1.25
                    font.family: "Schibsted Grotesk"; font.pixelSize: 15
                    color: home.c.muted
                }
                OButton { visible: notes.query === ""; Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 6; kind: "primary"; iconName: "plus"; text: app.t.new_note; onClicked: home.newNote() }
            }
        }
    }
    // files dropped on the home: a note that holds them
    DropArea {
        anchors.fill: parent
        keys: ["text/uri-list"]
        onDropped: drop => { const key = notes.from_files(drop.urls.map(String)); if (key) { home.picked(key); drop.accept() } }
    }
    NoteMenu {
        id: menu
        chosen: home.chosen
        function openFor(r, item) {
            row = r
            const at = item.mapToItem(home, item.width > 60 ? Math.min(item.width - 280, 60) : item.width - implicitWidth, item.width > 60 ? Math.min(item.height, 60) : item.height + 4)
            x = at.x; y = at.y
            open()
        }
        onOpened_: key => home.picked(key)
        onDeleteRequested: keys => home.deleteRequested(keys)
        onMoveRequested: keys => home.moveRequested(keys)
        onTasksRequested: key => home.tasksRequested(key)
        onShareRequested: key => home.shareRequested(key)
        onCleared: home.chosen = []
    }
}
