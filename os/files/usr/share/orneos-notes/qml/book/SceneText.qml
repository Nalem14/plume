// One scene on the sheet: what stands above it, then its text, set in as in a book. It is written a moment after it is typed, joined to what comes from elsewhere
// (never a question), and knows its neighbours: the arrows, Alt+PgUp / PgDn, Ctrl+Entrée (cut here), « *** » alone on a line, Backspace at its beginning.
import QtQuick
import QtQuick.Controls
import "../components"
import ".."
import "ink.js" as Ink

Item {
    id: s
    required property var row
    required property int index
    property var write                                // the page (Write.qml)
    readonly property string key: row.key
    readonly property bool readOnly: row.readonly
    property alias area: area
    readonly property var helper: books.helper(s)
    property string was: ""                           // what the field was given, or wrote last
    property bool dirty: false
    property bool loading: true
    property int counted: 0                           // the words it had when they were last counted
    property bool moved: false                        // the next change is not writing (a paste, a cut, what comes from elsewhere)
    property bool spoken: false
    property double keyAt: 0
    property var remarks: []
    property var kept: null                           // what the last key became, given back by Backspace: {from, to, raw}
    readonly property bool blank: area.length === 0
    width: parent ? parent.width : 0
    height: above.height + area.height

    Component.onCompleted: { load(); Qt.callLater(margin) }
    Component.onDestruction: { save() }
    // what is written, to the sign (the text of a TextArea has lost its no-break spaces and its line breaks inside a paragraph)
    function raw() { return helper.raw() }
    function copy() { books.copy(raw().slice(area.selectionStart, area.selectionEnd)) }
    function cut() { if (area.selectionStart === area.selectionEnd) return; copy(); aside(); helper.replace(area.selectionStart, area.selectionEnd, "") }
    function aside() { count(); moved = true }
    function load() {
        loading = true
        area.text = books.sheet(key)
        was = raw()
        counted = books.words(key, was)
        helper.settle()
        loading = false; dirty = false; moved = false
        timer.stop()
    }
    function save() {
        if (!dirty) return
        dirty = false; timer.stop()
        const mine = raw(), now = books.write(key, mine, was)
        was = now
        if (now !== mine) take(now)
        count()
    }
    // another text: only what differs is changed, the cursor stays in its word, and Ctrl+Z
    function take(text) {
        if (raw() === text) return
        const head = area.cursorPosition, tail = head === area.selectionStart ? area.selectionEnd : area.selectionStart
        loading = true
        const at = helper.take(text, [tail, head])
        if (at[0] !== at[1]) area.select(at[0], at[1]); else area.cursorPosition = at[1]
        loading = false
        counted = books.words(key, text)
    }
    function refresh() {
        if (!books.stale(key)) return
        if (dirty) { save(); return }
        const text = books.sheet(key)
        take(text); was = text
        margin()
    }
    function margin() { remarks = books.margin(key, raw()); if (write) write.arrange() }
    function count() {
        const now = books.words(key, raw()), d = now - counted
        counted = now
        if (moved) { moved = false; return }
        if (d && Date.now() - keyAt < 4000 && (Math.abs(d) < 80 || spoken)) books.wrote(d)
        spoken = false
    }
    Connections { target: books; function onFlush() { s.save() } function onSceneChanged(k) { if (k === "" || k === s.key) s.refresh() } function onChanged() { s.refresh() } }
    Connections { target: desk; function onMarginChanged(k) { if (k === s.row.note) s.margin() } }
    Connections { target: books.ornis; function onFoundChanged() { found.restart() } }
    Timer { id: found; interval: 90; onTriggered: s.margin() }
    Timer { id: timer; interval: 600; onTriggered: { s.save(); s.margin() } }

    // ---- what the page asks -----------------------------------------------------------------------------------------------------------------
    function topOf(pos) { return above.height + area.positionToRectangle(Math.max(0, Math.min(pos, area.length))).y }
    function lineStart(pos) { return raw().lastIndexOf("\n", pos - 1) + 1 }
    function lineEnd(pos) { const i = raw().indexOf("\n", pos); return i < 0 ? area.length : i }
    function focusAt(pos) { area.forceActiveFocus(); area.cursorPosition = pos < 0 ? area.length : Math.min(pos, area.length); write.see(s, area.cursorPosition) }
    // where one is: the paragraph, then the sign in it (as on the web)
    function place() { const at = area.cursorPosition; return raw().slice(0, at).split("\n").filter((l, i, a) => i < a.length - 1 && l.trim()).length * 100000 + Math.min(99999, at - lineStart(at)) }
    function backTo(at) {
        const lines = raw().split("\n")
        let k = Math.floor(at / 100000), pos = 0
        for (const l of lines) { if (l.trim() && k-- <= 0) return focusAt(Math.min(pos + at % 100000, pos + l.length)); pos += l.length + 1 }
        focusAt(-1)
    }
    function wrap(mark) {
        let a = area.selectionStart, b = area.selectionEnd
        const text = raw(), n = mark.length
        while (a < b && /\s/.test(text[a])) a++
        while (b > a && /\s/.test(text[b - 1])) b--
        if (a === b) return
        if (text.slice(a - n, a) === mark && text.slice(b, b + n) === mark && !(n === 1 && text.slice(a - 2, a) === "**" && text.slice(a - 3, a) !== "***")) { helper.replaceMany([[a - n, a], [b, b + n]], ""); area.select(a - n, b - n); return }
        if (b - a > 2 * n && text.slice(a, a + n) === mark && text.slice(b - n, b) === mark && !(n === 1 && text[a + 1] === "*")) { helper.replaceMany([[a, a + n], [b - n, b]], ""); area.select(a, b - 2 * n); return }
        // each paragraph has its own marks
        const parts = text.slice(a, b).split("\n").map(l => l.trim() ? l.match(/^\s*/)[0] + mark + l.trim() + mark : l).join("\n")
        helper.replace(a, b, parts); area.select(a + n, a + parts.length - n)
    }
    function insert(text) {
        if (area.selectionStart !== area.selectionEnd) helper.replace(area.selectionStart, area.selectionEnd, "")
        helper.replace(area.cursorPosition, area.cursorPosition, text)
    }
    function paste(asIs) {
        const rich = asIs ? "" : notes.pasteRich()
        aside()
        if (rich) { insert(books.pasted(rich).replace(/\n+$/, "")); return }
        const from = area.selectionStart, before = area.length - (area.selectionEnd - area.selectionStart)
        area.paste()
        // lines of elsewhere, parted by an empty one: they are paragraphs
        const got = raw().slice(from, from + area.length - before), clean = books.pasted(got).replace(/\n+$/, got.endsWith("\n") ? "\n" : "")
        if (clean !== got) helper.replace(from, from + got.length, clean)
    }
    function cutAway() {
        const a = area.selectionStart, b = area.selectionEnd
        if (a === b || readOnly) return
        const text = raw()
        aside()
        books.cutAway(key, a, b, text)
        helper.replace(a, b, "")
        // two paragraphs left empty by it are one
        if (/\n$/.test(raw().slice(0, a)) && /^\n/.test(raw().slice(a))) helper.replace(a, a + 1, "")
        area.forceActiveFocus()
    }
    // the typography of the language: a key is changed before it is written
    function typed(event) {
        if (event.text.length !== 1 || event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier) || books.view.typo === "off") return false
        const from = area.selectionStart, r = helper.typed(from, event.text, books.head.lang, books.head.quotes)
        if (!r) return false
        const was_ = raw().slice(from - r.back, from) + event.text
        if (r.text === "" && from === area.selectionEnd) return true
        helper.replace(from - r.back, area.selectionEnd, r.text)
        area.cursorPosition = from - r.back + r.text.length
        kept = { from: from - r.back, to: area.cursorPosition, raw: was_ }
        return true
    }

    // ---- above: which scene it is --------------------------------------------------------------------------------------------------------------
    Item {
        id: above
        width: parent.width
        height: s.index === 0 ? 34 : 76
        AbstractButton {
            id: name
            anchors.horizontalCenter: parent.horizontalCenter
            y: s.index === 0 ? 0 : 32
            width: Math.min(parent.width * 0.8, line.implicitWidth); height: 22
            hoverEnabled: true
            Accessible.name: books.t.sceneCard + ", " + s.row.sep
            ToolTip.text: books.t.sceneCard; ToolTip.visible: hovered; ToolTip.delay: 600
            onClicked: { s.write.setCur(s.key); s.write.showMargin(true, "scene") }
            background: Rectangle { visible: name.visualFocus; anchors.fill: parent; anchors.margins: -4; radius: 6; color: "transparent"; border.width: 2; border.color: theme.c.saffron }
            contentItem: Row { id: line; spacing: 8; Dot { status: s.row.status; color_: s.row.color; anchors.verticalCenter: parent.verticalCenter } Say { text: s.row.sep; size: 13; muted: !name.hovered; width: Math.min(implicitWidth, above.width * 0.8 - 20); elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter } Icon { visible: s.readOnly && !books.head.readonly; name: "lock"; size: 13; color: theme.c.muted; anchors.verticalCenter: parent.verticalCenter } }
        }
        Rectangle { visible: s.index >= 0; x: 0; width: Math.max(0, name.x - 14); height: 1; y: name.y + 11; color: theme.c.line }
        Rectangle { visible: s.index >= 0; x: name.x + name.width + 14; width: Math.max(0, parent.width - x); height: 1; y: name.y + 11; color: theme.c.line }
    }
    TextArea {
        id: area
        property int layoutTick: 0
        y: above.height
        width: parent.width
        leftPadding: 0; rightPadding: 0; topPadding: 0; bottomPadding: 6
        readOnly: s.readOnly
        wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText
        selectByMouse: true; persistentSelection: true
        placeholderText: s.readOnly ? "" : s.row.summary || books.t.writeHere
        placeholderTextColor: theme.c.muted
        color: theme.c.body
        selectionColor: theme.c.tint; selectedTextColor: theme.c.text
        font.family: s.write.fresh ? "JetBrains Mono" : s.write.family
        font.pixelSize: s.write.size
        Accessible.name: s.row.sep
        background: Item {
            Rectangle { anchors.fill: parent; anchors.margins: -10; radius: 4; color: theme.c.saffronTint; visible: s.write.fresh }
            // the line read aloud, the words shown from elsewhere
            Rectangle {
                readonly property var on: s.write.shown_ && s.write.shown_.key === s.key ? s.write.shown_ : null
                readonly property rect a: { area.layoutTick; return on ? area.positionToRectangle(Math.min(on.start, area.length)) : Qt.rect(0, 0, 0, 0) }
                readonly property rect b: { area.layoutTick; return on ? area.positionToRectangle(Math.min(on.end, area.length)) : Qt.rect(0, 0, 0, 0) }
                visible: on !== null
                x: a.y === b.y ? a.x - 3 : -6; y: a.y; width: a.y === b.y ? b.x - a.x + 6 : area.width + 12; height: b.y + b.height - a.y
                radius: 4; color: theme.c.saffronTint
            }
        }
        Component.onCompleted: { s.helper.attach(area.textDocument, s.write.size); s.helper.setAir(s.write.air) }
        Connections { target: s.write; function onSizeChanged() { s.helper.setSize(s.write.size); area.layoutTick++ } function onAirChanged() { s.helper.setAir(s.write.air); area.layoutTick++ } }
        onContentHeightChanged: layoutTick++
        onWidthChanged: layoutTick++
        onTextChanged: if (!s.loading && !s.readOnly && s.raw() !== s.was) { s.dirty = true; timer.restart() }
        onCursorPositionChanged: {
            if (activeFocus) { s.helper.setCursor(cursorPosition); s.write.caret(s) }
            if (s.kept && cursorPosition !== s.kept.to) s.kept = null
        }
        onActiveFocusChanged: { s.helper.setCursor(activeFocus ? cursorPosition : -1); if (activeFocus) { s.write.setCur(s.key); s.write.caret(s) } else s.save() }
        onCursorRectangleChanged: if (activeFocus) s.write.follow(s, cursorRectangle)

        Keys.onShortcutOverride: event => {
            const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
            if (ctrl && !shift && [Qt.Key_B, Qt.Key_I].indexOf(event.key) >= 0 || ctrl && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) || ctrl && shift && event.key === Qt.Key_V || (event.modifiers & Qt.AltModifier) && (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown)) event.accepted = true
        }
        Keys.onPressed: event => {
            const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier, alt = event.modifiers & Qt.AltModifier, k = event.key, enter = k === Qt.Key_Return || k === Qt.Key_Enter
            s.write.typedAt = Date.now()
            if (!ctrl || k === Qt.Key_Backspace || k === Qt.Key_Delete) s.keyAt = Date.now()
            if (alt && (k === Qt.Key_PageUp || k === Qt.Key_PageDown)) { s.write.step(k === Qt.Key_PageUp ? -1 : 1); event.accepted = true; return }
            // from a scene to the next one, as if they were one text
            if (!ctrl && !shift && !alt && selectionStart === selectionEnd) {
                const line = positionToRectangle(cursorPosition)
                if (k === Qt.Key_Up && line.y <= topPadding + 2 || k === Qt.Key_Left && cursorPosition === 0) { event.accepted = s.write.cross(s, -1); if (event.accepted) return }
                if (k === Qt.Key_Down && line.y + line.height >= positionToRectangle(length).y + 2 && Math.abs(line.y - positionToRectangle(length).y) < 2 || k === Qt.Key_Right && cursorPosition === length) { event.accepted = s.write.cross(s, 1); if (event.accepted) return }
            }
            if (k === Qt.Key_Menu || k === Qt.Key_F10 && shift) { s.write.openMenu(s, cursorPosition, cursorRectangle.x, cursorRectangle.y + cursorRectangle.height); event.accepted = true; return }
            if (event.matches(StandardKey.Copy)) { s.copy(); event.accepted = true; return }
            if (s.readOnly) return
            if (enter && ctrl) { s.write.split(s, cursorPosition); event.accepted = true; return }
            if (enter && !shift) {
                // « *** » alone on a line: what follows is another scene
                const a = s.lineStart(cursorPosition), said = s.raw().slice(a, s.lineEnd(cursorPosition)).trim()
                if (/^(\*\s?\*\s?\*|#)$/.test(said)) { s.helper.replace(a, s.lineEnd(cursorPosition), ""); s.write.split(s, a); event.accepted = true; return }
            }
            if (k === Qt.Key_Backspace && !ctrl && s.kept && cursorPosition === s.kept.to && selectionStart === selectionEnd) {
                const u = s.kept; s.kept = null
                s.helper.replace(u.from, u.to, u.raw); cursorPosition = u.from + u.raw.length
                event.accepted = true; return
            }
            if (k === Qt.Key_Backspace && !ctrl && cursorPosition === 0 && selectionStart === selectionEnd && s.index > 0 && length) { s.write.askUnite(s); event.accepted = true; return }
            if (event.matches(StandardKey.Cut)) { s.cut(); event.accepted = true; return }
            if (event.matches(StandardKey.Paste)) { s.paste(false); event.accepted = true; return }
            if (ctrl && shift && k === Qt.Key_V) { s.paste(true); event.accepted = true; return }
            if (ctrl && !shift && k === Qt.Key_B) { s.wrap("**"); event.accepted = true; return }
            if (ctrl && !shift && k === Qt.Key_I) { s.wrap("*"); event.accepted = true; return }
            if (s.typed(event)) event.accepted = true
        }
        // links open with Ctrl+click
        TapHandler {
            acceptedModifiers: Qt.ControlModifier
            onTapped: point => { const at = area.positionAt(point.position.x, point.position.y), line = s.raw().slice(s.lineStart(at), s.lineEnd(at)), k = at - s.lineStart(at); let m; const re = /\[([^\]]*)\]\(([^)\s]+)\)|https?:\/\/[^\s<>()]+/g; while ((m = re.exec(line)) !== null) if (k >= m.index && k <= m.index + m[0].length) { notes.openLink(m[2] || m[0]); return } }
        }
        ContextMenu.menu: null
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => { s.write.openMenu(s, area.positionAt(point.position.x, point.position.y), point.position.x, point.position.y) } }
        HoverHandler { cursorShape: Qt.IBeamCursor }
        Waves { id: waves; field: area; view: s.write.page; offset: s.write.offsetOf(s) + above.height; on: !s.readOnly && books.view.spell !== "off" }
    }
    function misspelt(at) { return waves.on ? spell.wordAt(area.textDocument, at) : ({}) }
}
