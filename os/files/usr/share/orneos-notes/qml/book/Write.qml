// Writing: the parts, chapters and scenes at the left, the whole chapter on the sheet, its margin at the right. Every scene of the chapter is written in as if the chapter
// were one text; each is its own note.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: w
    readonly property var c: theme.c
    readonly property bool ro: !!books.head.readonly
    readonly property string cur: books.cur
    readonly property var chapter: books.chapter
    property alias page: page
    property bool thin: width < 980                   // the margin steps aside (it opens over the sheet)
    property bool slim: width < 760                   // the column too
    property bool calm: false
    property bool fresh: false                        // « voir d’un œil neuf »
    property string tab: "margin"                     // margin | scene | card
    readonly property bool wantsMargin: books.view.margin !== "off"
    property bool overMargin: false                   // opened over the sheet, when there is no room beside it
    readonly property bool marginOn: !calm && (thin ? overMargin : wantsMargin)
    readonly property var sizes: [16, 17.5, 18.5, 20, 22, 25]
    readonly property int sizeAt: books.view.size === undefined ? 2 : Number(books.view.size)
    readonly property int size: Math.round(sizes[Math.max(0, Math.min(5, sizeAt))])
    readonly property string family: books.view.font === "sans" ? "Schibsted Grotesk" : books.view.font === "mono" ? "JetBrains Mono" : "Literata"
    readonly property bool air: books.view.para === "air"
    property double typedAt: 0
    property var shown_: null                         // {key, start, end}: words shown (found elsewhere, read aloud)
    property var texts: ({})                          // the scenes on the sheet, by key
    property var wanted: null                         // where to put the cursor once the sheet is drawn: {key, at | place | find, focus}
    property double sprintEnd: 0
    property int sprintFrom: 0

    function blockOf(key) { for (let i = 0; i < sheet.count; i++) { const b = sheet.itemAt(i); if (b && b.key === key) return b } return null }
    function blockAt(i) { return i < sheet.count ? sheet.itemAt(i) : null }
    readonly property var here: { sheet.tick; return blockOf(cur) }
    function offsetOf(s) { sheet.tick; return s ? s.mapToItem(page.contentItem, 0, 0).y : 0 }

    // ---- going to a scene. o: {find, place (kept), at, focus, top, title, calm}
    function show(key, o) {
        o = o || {}
        books.flush()
        if (!books.go(key)) return
        wanted = Object.assign({ key: key }, o)
        Qt.callLater(settle)
        if (o.calm) setCalm(true)
        drawer.close()
    }
    // the keyboard is in a dialog or a menu
    function inDialog() { for (let i = Window.activeFocusItem; i; i = i.parent) if (i === Overlay.overlay) return true; return false }
    function settle() {
        const g = wanted, b = g ? blockOf(g.key) : null
        if (!b || page.height <= 0) { if (g) again.restart(); return }
        // a dialog that closes gives the focus back to what had it: after it
        if (Overlay.overlay && Overlay.overlay.visible && (g.waited || 0) < 12) { g.waited = (g.waited || 0) + 1; again.restart(); return }
        const over = inDialog()
        wanted = null
        if (g.title) { page.contentY = 0; if (!over) title.forceActiveFocus(); return }
        if (g.find) {
            const at = books.locate(b.raw(), g.find)
            if (at.end) { shown_ = { key: b.key, start: at.start, end: at.end }; fade.restart(); see(b, at.start, true); return }
        }
        const first = sheet.itemAt(0) === b
        if (g.top && first) page.contentY = 0
        else page.contentY = bound(offsetOf(b) - (first ? 60 : 12))
        if (over) return                               // what one types is for the dialog
        if (g.waited && b.area.activeFocus && b.area.selectionStart !== b.area.selectionEnd) return        // a passage chosen meanwhile stays chosen
        if (g.place !== undefined) b.backTo(g.place)
        else if (g.focus !== false) b.focusAt(g.at === "start" ? 0 : -1)
    }
    Timer { id: again; interval: 40; onTriggered: w.settle() }
    Timer { id: fade; interval: 6000; onTriggered: if (!w.reading) w.shown_ = null }
    function bound(y) { return Math.max(0, Math.min(y, Math.max(0, page.contentHeight - page.height))) }
    // a place of a scene on screen
    function see(b, pos, middle) {
        const y = offsetOf(b) + b.topOf(pos)
        if (middle || y < page.contentY + 60 || y > page.contentY + page.height - 90) page.contentY = bound(y - page.height * 0.42)
    }
    function follow(b, r) {
        const y = offsetOf(b) + 0 + b.topOf(b.area.cursorPosition)
        if (calm && b.area.selectionStart === b.area.selectionEnd) { page.contentY = bound(y + r.height / 2 - page.height * 0.46); return }
        if (y < page.contentY + 24) page.contentY = bound(y - 24)
        else if (y + r.height > page.contentY + page.height - 40) page.contentY = bound(y + r.height - page.height + 40)
    }
    function setCur(key) { if (books.cur !== key) books.go(key) }
    function caret(b) { shown_ = null; place.key = b.key; place.at = b.place(); place.restart(); bubble.look(b) }
    Timer { id: place; property string key; property int at: 0; interval: 5000; onTriggered: keep(); function keep() { if (key) books.setPlace(key, at); stop() } }
    // the arrows, at the edge of a scene
    function cross(b, by) {
        const to = sheet.itemAt(b.index + by)
        if (!to) { if (by < 0) { title.forceActiveFocus(); return true } return false }
        to.focusAt(by > 0 ? 0 : -1)
        return true
    }
    function step(by) { const key = books.beside(cur, by); if (key) show(key, { at: "start" }) }
    function split(b, pos) { b.save(); const key = books.splitScene(b.key, pos); if (key) show(key, { at: "start" }) }
    function askUnite(b) { win.toast.show(books.t.uniteAsk, books.t.sceneUnite, () => unite(b.key)) }
    function unite(key) { const to = books.uniteScene(key); if (to) show(to, { focus: true }) }
    function addScene(chapter, after) { show(books.addScene(chapter === undefined ? -1 : chapter, after || ""), {}) }
    function addChapter(after) { show(books.addChapter(after), { title: true }) }
    function setCalm(on) {
        calm = on
        if (on) { const b = here; if (b && !b.area.activeFocus) b.focusAt(-1) ; Qt.callLater(() => { if (w.here) w.follow(w.here, w.here.area.cursorRectangle) }) }
        else sprintEnd = 0
    }
    function showMargin(on, which) {
        if (which) tab = which
        if (thin) overMargin = on
        else books.setView("margin", on ? null : "off")
        Qt.callLater(arrange)
    }
    onThinChanged: overMargin = false
    function leave() { hush(); if (place.running) place.keep(); if (title.activeFocus) title.put(); books.flush() }
    Component.onDestruction: leave()

    function key(event) {                             // the keys of the page (BookMode.qml)
        const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
        if (ctrl && shift && event.key === Qt.Key_E) { setCalm(!calm); return true }
        if (ctrl && shift && event.key === Qt.Key_M) { showMargin(!marginOn); return true }
        if (event.key === Qt.Key_Escape) {
            if (reading) { hush(); return true }
            if (calm) { setCalm(false); return true }
            if (overMargin) { overMargin = false; return true }
        }
        return false
    }

    // ---- read aloud, line after line
    property bool reading: false
    property var heard: null                          // {b, at}
    readonly property var voice: ornis.voice
    function listen(b, from) {
        if (reading) { hush(); return }
        b = b || here
        if (!b) return
        if (!voice.canSpeak) { win.toast.show(books.t.noVoice); return }
        heard = { b: b, at: from === undefined ? b.lineStart(b.area.activeFocus ? b.area.cursorPosition : 0) : from }
        reading = true
        say()
    }
    function say() {
        const h = heard
        if (!reading || !h || !h.b) return
        const text = h.b.raw()
        let at = h.at
        while (at < text.length && !text.slice(at, h.b.lineEnd(at)).trim()) at = h.b.lineEnd(at) + 1
        if (at >= text.length) { hush(); return }
        const end = h.b.lineEnd(at)
        shown_ = { key: h.b.key, start: at, end: end }
        see(h.b, at)
        h.at = end + 1
        voice.speak("book", text.slice(at, end))
    }
    function hush() { if (!reading) return; reading = false; heard = null; shown_ = null; voice.stop_speaking() }
    Connections { target: w.reading ? w.voice : null; function onSpeakingChanged() { if (w.voice.speaking === "") Qt.callLater(w.say) } }
    // dictated words go where the cursor is
    QtObject {
        id: dictated
        property string key: w.here ? w.here.row.note : ""
        property var into: null
        function flush() { if (into) into.save() }
        function cursor() { return into ? into.area.cursorPosition : 0 }
        function insertAt(pos, text) { if (into) { into.spoken = true; into.keyAt = Date.now(); into.area.cursorPosition = pos; into.insert(books.pasted(text)) } }
    }

    // ---- the page
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Chapters { id: column; Layout.fillHeight: true; Layout.preferredWidth: 284; visible: !w.slim && !w.calm; write: w }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: w.c.line; visible: column.visible }
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 0
            RowLayout {
                id: bar
                visible: !w.calm
                Layout.fillWidth: true
                Layout.leftMargin: 12; Layout.rightMargin: 12
                Layout.preferredHeight: 50
                spacing: 2
                OButton { visible: w.slim; kind: "quiet"; implicitWidth: 36; iconName: "menu"; Component.onCompleted: iconName = "list"; tip: books.t.chapters; onClicked: drawer.open() }
                AbstractButton {
                    id: goal
                    implicitHeight: 34; implicitWidth: said.implicitWidth + 20
                    hoverEnabled: true
                    Accessible.name: books.day.said + " " + books.day.unit + ". " + books.day.tip
                    ToolTip.text: books.day.tip || ""; ToolTip.visible: hovered; ToolTip.delay: 450
                    onClicked: book.askGoal()
                    background: Rectangle { radius: 6; color: goal.hovered ? w.c.hover : "transparent"; border.width: goal.visualFocus ? 2 : 0; border.color: w.c.saffron }
                    contentItem: Item { Row { id: said; anchors.centerIn: parent; spacing: 9; Loop { part: books.day.part || 0; done: !!books.day.done; anchors.verticalCenter: parent.verticalCenter } Row { spacing: 4; anchors.verticalCenter: parent.verticalCenter; Say { text: books.day.said || "0"; size: 13.5; font.weight: Font.Bold } Say { visible: bar.width > 620; text: books.day.unit || ""; size: 13.5 } } } }
                }
                Row {
                    id: status
                    property var s: ({ kind: "ok", text: "" })
                    function read() { s = books.state(w.cur) }
                    Component.onCompleted: read()
                    Connections { target: notes; function onStateChanged() { status.read() } }
                    Connections { target: books; function onChanged() { status.read() } }
                    spacing: 7; Layout.leftMargin: 8; Layout.fillWidth: true
                    Rectangle { width: 7; height: 7; radius: 3.5; anchors.verticalCenter: parent.verticalCenter; color: status.s.kind === "ok" ? w.c.ok : status.s.kind === "readonly" ? w.c.muted : w.c.saffron }
                    Say { visible: bar.width > 760; text: status.s.text; size: 13; muted: true; anchors.verticalCenter: parent.verticalCenter }
                }
                OButton { visible: !w.ro && bar.width > 560; kind: "quiet"; implicitWidth: 36; iconName: "mic"; tip: books.t.dictation; onClicked: if (w.here) { dictated.into = w.here; voiceDialog.start(dictated) } }
                OButton { kind: "quiet"; implicitWidth: 36; iconName: w.reading ? "stop" : "speaker"; tip: books.t.listen; onClicked: w.listen() }
                OButton { id: aa; kind: "quiet"; implicitWidth: 40; text: "Aa"; tip: books.t.display; Accessible.name: books.t.display; onClicked: display.open() ; Display { id: display; y: parent.height + 4; x: parent.width - width; write: w } }
                OButton { kind: "quiet"; implicitWidth: 36; iconName: "maximize"; tip: books.t.calm + "  (Ctrl+Maj+E)"; onClicked: w.setCalm(true) }
                OButton { kind: "quiet"; implicitWidth: 36; iconName: "sidebar"; tip: books.t.margin + "  (Ctrl+Maj+M)"; Rectangle { z: -1; anchors.fill: parent; radius: 6; color: w.c.tint; visible: w.marginOn } onClicked: w.showMargin(!w.marginOn) }
                OButton { visible: !w.ro; Layout.leftMargin: 6; height_: 32; iconName: "sunset"; iconSize: 16; text: bar.width > 700 ? books.t.endSession : ""; tip: text ? "" : books.t.endSession; onClicked: book.endSession() }
            }
            Item {
                Layout.fillWidth: true; Layout.fillHeight: true
                Layout.leftMargin: w.calm ? 0 : 12; Layout.rightMargin: w.calm ? 0 : 12
                Surface { anchors.fill: parent; radius: w.calm ? 0 : 12; raised: !w.calm; color: w.calm ? w.c.bg : w.c.card; anchors.bottomMargin: w.calm ? 0 : -12 }
                Flickable {
                    id: page
                    anchors.fill: parent
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    contentWidth: width
                    contentHeight: Math.max(column_.height, side.visible && !w.thin ? side.low : 0)
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    Behavior on contentY { enabled: w.calm && Qt.styleHints.reduceMotion !== true && !page.moving; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
                    readonly property real room: width - (side.visible && !w.thin ? side.width : 0)
                    // the blank beside and under the text gives the cursor too
                    TapHandler { enabled: !w.ro; onTapped: point => { let last = null; for (let i = 0; i < sheet.count; i++) { const b = sheet.itemAt(i); if (b && w.offsetOf(b) <= point.position.y) last = b } if (last && point.position.x < page.room && point.position.y > w.offsetOf(last) + last.height) last.focusAt(-1) } }
                    Column {
                        id: column_
                        readonly property real inset: page.room < 560 ? 22 : 46
                        width: Math.min(690, page.room) - 2 * inset
                        x: (page.room - width) / 2
                        topPadding: 48; bottomPadding: Math.max(120, page.height * 0.5)
                        Say { text: w.chapter.said || ""; mono: true; size: 14; muted: true }
                        TextArea {
                            id: title
                            width: parent.width
                            leftPadding: 0; rightPadding: 0; topPadding: 4; bottomPadding: 24
                            property string own: w.chapter.title || ""
                            property int of: -1
                            readOnly: w.ro
                            Component.onCompleted: { text = own; of = w.chapter.at === undefined ? -1 : w.chapter.at }
                            onOwnChanged: if (!activeFocus || of !== w.chapter.at) take()
                            function take() { of = w.chapter.at === undefined ? -1 : w.chapter.at; if (text !== own) text = own }
                            function put() { later.stop(); if (of >= 0) books.renameChapter(of, text.replace(/\s+/g, " ").trim()) }
                            Timer { id: later; interval: 700; onTriggered: title.put() }
                            onTextChanged: if (activeFocus) later.restart()
                            onActiveFocusChanged: if (activeFocus) of = w.chapter.at; else { if (later.running) put(); take() }
                            Connections { target: books; function onFlush() { if (later.running) title.put() } }
                            placeholderText: w.ro ? "" : books.t.chapterNamePh
                            placeholderTextColor: w.c.line
                            Accessible.name: books.t.chapterName
                            wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; selectByMouse: true
                            color: w.c.text; selectionColor: w.c.tint; selectedTextColor: w.c.text
                            font.family: "Literata"; font.pixelSize: page.room < 560 ? 29 : 36; font.weight: Font.DemiBold; font.letterSpacing: -0.7
                            background: null
                            Keys.onPressed: event => { if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Down && cursorPosition === length) { const b = sheet.itemAt(0); if (b) b.focusAt(0); event.accepted = true } }
                        }
                        Repeater {
                            id: sheet
                            property int tick: 0
                            model: books.blocks
                            onItemAdded: { tick++; Qt.callLater(w.settle) }
                            onItemRemoved: tick++
                            SceneText { write: w; onHeightChanged: { sheet.tick++; Qt.callLater(w.arrange) } }
                        }
                        // « pour la prochaine fois »: what one had left for oneself, under the scene one stopped at
                        Item {
                            visible: !!books.day.word && w.here !== null && books.day.last === w.cur
                            width: parent.width; height: visible ? note.height + 26 : 0
                            Rectangle {
                                id: note
                                y: 26; width: parent.width; height: said_.implicitHeight + 24; radius: 3; color: w.c.saffronTint
                                Column { id: said_; x: 15; y: 12; width: parent.width - 60; spacing: 2; Say { text: books.t.nextTime; size: 13; font.weight: Font.Bold } Say { width: parent.width; text: books.day.word || ""; serif: true; size: 16; wrapMode: Text.Wrap; lineHeight: 1.3 } }
                                OButton { anchors.right: parent.right; anchors.rightMargin: 6; y: 6; kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "close"; iconSize: 12; tip: books.t.wordOff; onClicked: books.setWord("") }
                            }
                        }
                        RowLayout {
                            width: parent.width
                            y: 30
                            Item { implicitHeight: 64; implicitWidth: 1 }
                            OButton { visible: !w.ro; kind: "quiet"; iconName: "plus"; iconSize: 15; text: books.t.newScene; onClicked: w.addScene(w.chapter.at, w.chapter.last) }
                            Item { Layout.fillWidth: true }
                            OButton { visible: !!w.chapter.next; Layout.maximumWidth: column_.width * 0.6; clip: true; kind: "quiet"; iconName: "chevronRight"; iconSize: 14; text: w.chapter.nextTitle || ""; onClicked: w.show(w.chapter.next, { top: true, at: "start" }) }
                            OButton { visible: !w.ro && !!w.chapter.isLast; kind: "quiet"; iconName: "plus"; iconSize: 15; text: books.t.newChapter; onClicked: w.addChapter(w.chapter.at) }
                        }
                    }
                    Side { id: side; visible: w.marginOn; write: w; width: w.thin ? Math.min(330, page.width - 30) : 304; x: page.width - width; z: 5 }
                }
                Bubble { id: bubble; write: w }
                // calm: the words of the day, or of the sprint, and the way back
                Rectangle {
                    visible: w.calm
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 18 }
                    width: tools.implicitWidth + 28; height: 46; radius: 23
                    color: w.c.overlay; border.width: 1; border.color: w.c.overlayLine
                    opacity: calmHover.hovered ? 1 : 0.55
                    Behavior on opacity { NumberAnimation { duration: 160 } }
                    HoverHandler { id: calmHover }
                    RowLayout {
                        id: tools
                        anchors.centerIn: parent
                        spacing: 4
                        Say { Layout.rightMargin: 8; text: { const n = w.sprintEnd ? Math.max(0, (books.day.session || 0) - w.sprintFrom) : books.day.words || 0; return books.count("wordsN", n) } size: 14; font.weight: Font.Bold }
                        OButton { kind: "quiet"; height_: 32; text: w.sprintEnd ? clock.left : books.t.sprint; onClicked: { if (w.sprintEnd) w.sprintEnd = 0; else { w.sprintFrom = books.day.session || 0; w.sprintEnd = Date.now() + 25 * 60000; clock.tick() } } }
                        OButton { visible: !w.ro; kind: "quiet"; height_: 32; text: books.t.endSession; onClicked: book.endSession() }
                        OButton { kind: "quiet"; height_: 32; implicitWidth: 34; iconName: "close"; iconSize: 13; tip: books.t.calmOff; onClicked: w.setCalm(false) }
                    }
                    Timer {
                        id: clock
                        property string left: ""
                        interval: 1000; repeat: true; running: w.sprintEnd > 0
                        function tick() { const n = Math.ceil((w.sprintEnd - Date.now()) / 1000); if (n <= 0) { const made = Math.max(0, (books.day.session || 0) - w.sprintFrom); w.sprintEnd = 0; win.toast.show(books.count("sprintDone", made)); return } left = Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0") }
                        onTriggered: tick()
                    }
                }
            }
        }
    }
    function arrange() { side.arrange() }

    // the column over the sheet, when there is no room for it
    Drawer { id: drawer; parent: w; width: Math.min(320, w.width - 40); height: w.height; edge: Qt.LeftEdge; interactive: opened; background: Rectangle { color: w.c.bg } Chapters { anchors.fill: parent; write: w } }

    // ---- the menu of a passage
    Choose { id: menu; implicitWidth: 320 }
    function openMenu(b, at, x, y) {
        const a = b.area, wrong = b.misspelt(at)
        if (a.selectionStart === a.selectionEnd || at < a.selectionStart || at > a.selectionEnd) { a.deselect(); a.cursorPosition = at }
        a.forceActiveFocus()
        const chosen = a.selectionStart !== a.selectionEnd, rows = []
        if (wrong.word) {
            for (const s of wrong.suggestions) rows.push({ icon: "check", text: s, run: () => { b.helper.replace(wrong.start, wrong.start + wrong.length, s); b.dirty = true } })
            if (!wrong.suggestions.length) rows.push({ icon: "info", text: app.t.spell_none, off: true })
            rows.push({ icon: "book", text: app.t.spell_add.replace("%1", wrong.word), run: () => spell.add(wrong.word) }, { icon: "eyeOff", text: app.t.spell_ignore, run: () => spell.ignore(wrong.word) }, { line: true })
        }
        rows.push(chosen ? { icon: "copy", text: app.t.copy, hint: "Ctrl+C", run: () => b.copy() } : null, chosen && !b.readOnly ? { icon: "cut", text: app.t.cut, hint: "Ctrl+X", run: () => b.cut() } : null, b.readOnly ? null : { icon: "import", text: app.t.paste, hint: "Ctrl+V", run: () => b.paste(false) }, { line: true },
            chosen ? { icon: "ornis", text: "Ornis", run: () => passage(b, a, Qt.point(x, y)) } : null, chosen && !b.readOnly ? { icon: "folder", text: books.t.toCuts, run: () => b.cutAway() } : null, chosen ? { icon: "people", text: books.t.keepFact, run: () => keepFact(b) } : null, b.readOnly ? null : { icon: "chat", text: books.t.commentIt, run: () => comment(b) }, b.readOnly ? null : { icon: "split", text: books.t.cutHere, hint: "Ctrl+Entrée", run: () => split(b, a.cursorPosition) }, { icon: "volume", text: books.t.listen, run: () => listen(b, b.lineStart(a.selectionStart)) })
        menu.show(a, rows, Qt.point(x, y))
    }
    // what Ornis can do with the passage chosen
    function passage(b, item, at) { b.save(); book.passage(item, b.key, b.raw().slice(b.area.selectionStart, b.area.selectionEnd), at) }
    function comment(b) {
        const a = b.area
        let at = a.selectionStart !== a.selectionEnd ? a.selectionEnd : b.lineEnd(a.cursorPosition)
        while (at < a.length && at > 0 && /[\wÀ-ɏ]/.test(a.text[at]) && /[\wÀ-ɏ]/.test(a.text[at - 1])) at++         // never inside a word
        showMargin(true, "margin")
        side.compose(b, at)
    }
    function keepFact(b) {
        const said = b.raw().slice(b.area.selectionStart, b.area.selectionEnd).replace(/[*_~]|\[\^[^\]]+\]/g, "").replace(/\s+/g, " ").trim(), rows = []
        for (const g of books.world().slice(0, 2)) for (const r of g.rows) rows.push({ dot: r.face.color, text: r.name, run: () => book.ask(books.say("factFor", { n: r.name }), said.slice(0, 300), books.t.factPh, v => books.keepFact(r.key, b.key, v)) })
        rows.push({ line: true }, { icon: "plus", text: books.t.newPerson, run: () => book.ask(books.t.newPerson, "", books.t.name, v => { const key = books.newCard("person", v).split(" ")[0]; book.ask(books.say("factFor", { n: v }), said.slice(0, 300), books.t.factPh, t => books.keepFact(key, b.key, t)) }) })
        menu.show(b.area, [{ head: books.t.keepOn }].concat(rows), Qt.point(b.area.cursorRectangle.x, b.area.cursorRectangle.y + 26))
    }
    function makeTask(b) {
        const a = b.area, said = a.text.slice(a.selectionStart, a.selectionEnd).replace(/[*_~]|\[\^[^\]]+\]/g, "").replace(/\s+/g, " ").trim(), line = desk.lineAt(a.text, a.selectionStart)
        b.save()
        book.ask(books.t.newTask, said.slice(0, 120), books.t.newTask, v => { showMargin(true, "margin"); desk.makeTask(b.row.note, line.text || said, v, 0, true, false) })
    }
}
