// Formatted text: a light toolbar (bold, italic, underline, strikethrough, lists, quote, link, clear) over a rich
// TextArea. Bold, italic, underline and strikethrough go through the cursorSelection; lists, quotes, indents and
// links through `rich` (Python). pictures: a picture of the clipboard is pasted into the text (the composer);
// files copied in the file manager come out as filesPasted (attachments). Pasting keeps bold, italic, links and
// lists but not the fonts and colours of a web page; Ctrl+Shift+V (⌘⇧V, ⌥⇧⌘V) pastes the text alone.
// spellcheck: red lines under misspelt words (spell.py), corrections first in the right-click menu.
// Keys: Ctrl+B/I/U, Ctrl+Shift+X strikethrough, Ctrl+Shift+7 numbers, Ctrl+Shift+8 bullets, Ctrl+Shift+9 quote,
// Ctrl+] / Ctrl+[ indent, Tab / Shift+Tab in a list one level deeper / up, Ctrl+K link.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: editor
    readonly property var c: theme.c
    property alias area: area
    property alias below: below.data
    property alias placeholder: area.placeholderText
    property bool toolbar: true
    property int padding: 24
    property int fontSize: 15
    property int minTextHeight: 160
    property bool pictures: false
    // a signature with a layout (tables, pictures) comes out as designedPasted, never into the text
    property bool keepDesigned: false
    property bool spellcheck: false
    readonly property bool spellOn: spellcheck && typeof spell !== "undefined" && plume.prefs.mail_spell !== false
    property var misspelt: ({})          // the word under the right click: {word, start, end, suggestions}
    signal filesPasted(var urls)
    signal designedPasted(string html)
    readonly property string listAt: { area.cursorPosition; area.text; return rich.listAt(area.textDocument, area.cursorPosition) }
    readonly property bool quoteAt: { area.cursorPosition; area.text; return rich.quoteAt(area.textDocument, area.cursorPosition) }
    spacing: 0
    // the misspelt words, [[start, length]]: the word being typed waits for a space or a pause
    property var misspeltRanges: []
    function respell(typing) {
        misspeltRanges = spellOn ? spell.ranges(area.textDocument, typing ? area.cursorPosition : -1) : []
    }
    onSpellOnChanged: respell(false)
    Timer { id: spellPause; interval: 700; onTriggered: editor.respell(false) }
    Connections {
        target: typeof spell !== "undefined" ? spell : null
        function onRevisionChanged() { editor.respell(false) }
    }

    function load(html) {
        pending = ({})
        if (!html) {
            area.text = "<p>&#8203;</p>"          // emptied below, so nothing of the last message's format stays
            rich.resetFormat(area.textDocument)
            return
        }
        area.text = pictures ? rich.prepare(html) : html
    }
    function paste() {
        area.forceActiveFocus()
        const designed = keepDesigned ? rich.designedClipboard() : ""
        if (designed !== "") {
            editor.designedPasted(designed)
            return
        }
        if (pictures && rich.pasteImage(area.textDocument, area.selectionStart, area.selectionEnd))
            return
        const files = pictures ? rich.clipboardFiles() : []
        if (files.length > 0) {
            editor.filesPasted(files)
            return
        }
        // a web page, a document: its bold, links and lists, not its fonts, sizes and colours
        const at = rich.pasteClean(area.textDocument, area.selectionStart, area.selectionEnd)
        if (at >= 0)
            area.cursorPosition = at
        else
            area.paste()
    }
    // « Coller sans mise en forme »: the text alone, in the format where it lands
    function pastePlain() {
        area.forceActiveFocus()
        area.cursorPosition = rich.pastePlain(area.textDocument, area.selectionStart, area.selectionEnd)
    }
    function list(style) {
        rich.toggleList(area.textDocument, area.selectionStart, area.selectionEnd, style)
        area.forceActiveFocus()
    }
    function quote() {
        rich.toggleQuote(area.textDocument, area.selectionStart, area.selectionEnd)
        area.forceActiveFocus()
    }
    function indent(step) {
        const moved = rich.indent(area.textDocument, area.selectionStart, area.selectionEnd, step)
        area.forceActiveFocus()
        return moved
    }
    function exported() {
        return rich.export(area.textDocument)
    }
    function isEmpty() {
        return area.length === 0
    }
    // with nothing selected, a format waits for what is typed next: {pos, length, formats: {bold: true…}}
    property var pending: ({})
    function shown(what) {
        const f = area.cursorSelection.font
        const now = what === "bold" ? f.bold : what === "italic" ? f.italic : what === "strike" ? f.strikeout : f.underline
        return pending.formats && pending.formats[what] !== undefined ? pending.formats[what] : now
    }
    function typed() {
        if (pending.pos === undefined)
            return
        if (area.length > pending.length && area.cursorPosition > pending.pos) {
            const p = pending
            pending = ({})
            rich.mergeFormat(area.textDocument, p.pos, area.cursorPosition, p.formats)
        } else if (area.length === pending.length && area.cursorPosition !== pending.pos) {
            pending = ({})                   // the caret went elsewhere without typing
        }
    }
    function toggle(what) {
        if (area.selectionStart === area.selectionEnd) {
            const formats = Object.assign({}, pending.pos === area.cursorPosition ? pending.formats : {})
            formats[what] = !shown(what)
            pending = { pos: area.cursorPosition, length: area.length, formats: formats }
            area.forceActiveFocus()
            return
        }
        const f = area.cursorSelection.font
        if (what === "bold") f.bold = !f.bold
        else if (what === "italic") f.italic = !f.italic
        else if (what === "strike") f.strikeout = !f.strikeout
        else f.underline = !f.underline
        area.cursorSelection.font = f
        area.forceActiveFocus()
    }
    function openLink() {
        linkPopup.start = area.selectionStart
        linkPopup.end = area.selectionEnd
        linkField.text = rich.linkAt(area.textDocument, area.selectionStart) || ""
        linkLabel.text = area.selectedText
        linkPopup.open()
        linkField.forceActiveFocus()
    }

    component Tool: AbstractButton {
        id: tool
        property string glyph
        property string iconName
        property bool active
        property bool bold
        property bool italic
        property bool underline
        property bool strike
        implicitWidth: 32; implicitHeight: 30
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        ToolTip.visible: hovered && ToolTip.text !== ""
        ToolTip.delay: 500
        Accessible.name: ToolTip.text
        background: Rectangle { radius: 6; color: tool.active ? editor.c.tint : tool.hovered ? editor.c.hover : "transparent" }
        contentItem: Item {
            Text {
                textFormat: Text.PlainText
                visible: tool.glyph !== ""
                anchors.centerIn: parent
                text: tool.glyph
                font.family: "Schibsted Grotesk"; font.pixelSize: 15
                font.bold: tool.bold
                font.italic: tool.italic
                font.underline: tool.underline
                font.strikeout: tool.strike
                color: tool.active ? editor.c.accent : editor.c.text
            }
            Icon { visible: tool.iconName !== ""; anchors.centerIn: parent; name: tool.iconName; size: 17; color: tool.active ? editor.c.accent : editor.c.text }
        }
    }

    Row {
        visible: editor.toolbar
        Layout.leftMargin: editor.padding - 8
        Layout.topMargin: 6
        spacing: 2
        Tool { glyph: plume.t.fmt_bold_key; bold: true; active: { editor.pending; area.cursorPosition; return editor.shown("bold") } ToolTip.text: plume.t.fmt_bold + "  (" + plume.k("Ctrl+B") + ")"; onClicked: editor.toggle("bold") }
        Tool { glyph: plume.t.fmt_italic_key; italic: true; active: { editor.pending; area.cursorPosition; return editor.shown("italic") } ToolTip.text: plume.t.fmt_italic + "  (" + plume.k("Ctrl+I") + ")"; onClicked: editor.toggle("italic") }
        Tool { glyph: plume.t.fmt_underline_key; underline: true; active: { editor.pending; area.cursorPosition; return editor.shown("underline") } ToolTip.text: plume.t.fmt_underline + "  (" + plume.k("Ctrl+U") + ")"; onClicked: editor.toggle("underline") }
        Tool { glyph: plume.t.fmt_strike_key; strike: true; active: { editor.pending; area.cursorPosition; return editor.shown("strike") } ToolTip.text: plume.t.fmt_strike + "  (" + plume.k("Ctrl+Shift+X") + ")"; onClicked: editor.toggle("strike") }
        Rectangle { width: 1; height: 18; anchors.verticalCenter: parent.verticalCenter; color: editor.c.line }
        Tool { iconName: "listBullet"; active: editor.listAt === "bullet"; ToolTip.text: plume.t.fmt_bullets + "  (" + plume.k("Ctrl+Shift+8") + ")"; onClicked: editor.list("bullet") }
        Tool { iconName: "listNumber"; active: editor.listAt === "number"; ToolTip.text: plume.t.fmt_numbers + "  (" + plume.k("Ctrl+Shift+7") + ")"; onClicked: editor.list("number") }
        Tool { iconName: "quote"; active: editor.quoteAt; ToolTip.text: plume.t.fmt_quote + "  (" + plume.k("Ctrl+Shift+9") + ")"; onClicked: editor.quote() }
        Tool { iconName: "link"; ToolTip.text: plume.t.fmt_link + "  (" + plume.k("Ctrl+K") + ")"; onClicked: editor.openLink() }
        Tool { iconName: "clearFormat"; ToolTip.text: plume.t.fmt_clear; onClicked: { rich.clearFormat(area.textDocument, area.selectionStart, area.selectionEnd); area.forceActiveFocus() } }
    }

    ScrollView {
        id: scroller
        Layout.fillWidth: true
        Layout.fillHeight: true
        contentWidth: availableWidth
        clip: true                              // what is scrolled away does not show under the bars around it
        Column {
            width: scroller.availableWidth
            TextArea {
                id: area
                width: parent.width
                // the signature and the quote follow the text closely, like in the message sent
                height: Math.max(implicitHeight, editor.minTextHeight)
                // keep the caret in sight while typing (the area is not the ScrollView's direct child)
                onCursorRectangleChanged: {
                    const flick = scroller.contentItem
                    const top = cursorRectangle.y, bottom = top + cursorRectangle.height + 12
                    if (!activeFocus)
                        return
                    if (top < flick.contentY)
                        flick.contentY = Math.max(0, top - 12)
                    else if (bottom > flick.contentY + flick.height)
                        flick.contentY = bottom - flick.height
                }
                textFormat: TextEdit.RichText
                onLengthChanged: editor.typed()
                onTextChanged: if (editor.spellOn) { editor.respell(true); spellPause.restart() }
                onCursorPositionChanged: editor.typed()
                leftPadding: editor.padding; rightPadding: editor.padding; topPadding: 12; bottomPadding: 12
                wrapMode: TextEdit.Wrap
                selectByMouse: true
                persistentSelection: true
                color: editor.c.text
                placeholderTextColor: editor.c.faint
                selectionColor: editor.c.tint
                selectedTextColor: editor.c.text
                font.family: "Schibsted Grotesk"; font.pixelSize: editor.fontSize
                background: null
                // our own menu (the style's one would paste around the pictures)
                ContextMenu.menu: null
                // the red waves under misspelt words: over the text, never in it
                Repeater {
                    model: editor.misspeltRanges
                    Canvas {
                        id: wave
                        required property var modelData
                        readonly property rect a: { area.width; area.contentHeight; return area.positionToRectangle(modelData[0]) }
                        readonly property rect b: { area.width; area.contentHeight; return area.positionToRectangle(modelData[0] + modelData[1]) }
                        x: a.x; y: a.y + a.height - 3
                        width: Math.max(4, b.x - a.x); height: 4
                        visible: Math.abs(b.y - a.y) < 2
                        onWidthChanged: requestPaint()
                        onPaint: {
                            const ctx = getContext("2d")
                            ctx.reset()
                            ctx.strokeStyle = "#D93025"
                            ctx.lineWidth = 1.2
                            ctx.beginPath()
                            for (let px = 0; px <= width; px += 2)
                                px === 0 ? ctx.moveTo(px, 3) : ctx.lineTo(px, (px / 2) % 2 ? 1 : 3)
                            ctx.stroke()
                        }
                    }
                }
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    onTapped: point => {
                        // on a misspelt word: its corrections first (the caret goes there, as in every editor)
                        const at = area.positionAt(point.position.x, point.position.y)
                        editor.misspelt = editor.spellOn ? spell.wordAt(area.textDocument, at) : ({})
                        if (editor.misspelt.word && area.selectedText === "")
                            area.cursorPosition = at
                        editMenu.openAt(point.position.x, point.position.y)
                    }
                }
                Keys.onPressed: event => {
                    const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
                    // Shift+Tab comes as Backtab: a list one level up; Tab in a list: one level deeper
                    if ((event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) && !ctrl && editor.listAt !== "") {
                        editor.indent(event.key === Qt.Key_Backtab || shift ? -1 : 1); event.accepted = true; return
                    }
                    if (ctrl && shift && event.key === Qt.Key_V) { editor.pastePlain(); event.accepted = true; return }
                    if (event.matches(StandardKey.Paste)) { editor.paste(); event.accepted = true; return }
                    if (!ctrl)
                        return
                    // the digit keys: the symbol Shift gives on each keyboard (US & * (, AZERTY 7 8 9, QWERTZ / ))
                    if (shift && [Qt.Key_7, Qt.Key_Ampersand, Qt.Key_Slash].indexOf(event.key) >= 0) { editor.list("number"); event.accepted = true }
                    else if (shift && [Qt.Key_8, Qt.Key_Asterisk].indexOf(event.key) >= 0) { editor.list("bullet"); event.accepted = true }
                    else if (shift && [Qt.Key_9, Qt.Key_ParenLeft, Qt.Key_ParenRight].indexOf(event.key) >= 0) { editor.quote(); event.accepted = true }
                    else if (shift && event.key === Qt.Key_X) { editor.toggle("strike"); event.accepted = true }
                    else if (event.key === Qt.Key_BracketRight) { editor.indent(1); event.accepted = true }
                    else if (event.key === Qt.Key_BracketLeft) { editor.indent(-1); event.accepted = true }
                    else if (shift)
                        return
                    else if (event.key === Qt.Key_B) { editor.toggle("bold"); event.accepted = true }
                    else if (event.key === Qt.Key_I) { editor.toggle("italic"); event.accepted = true }
                    else if (event.key === Qt.Key_U) { editor.toggle("underline"); event.accepted = true }
                    else if (event.key === Qt.Key_K) { editor.openLink(); event.accepted = true }
                }
            }
            Column { id: below; width: parent.width }
            // the empty space under it all still writes in the message
            MouseArea {
                width: parent.width
                height: Math.max(0, scroller.availableHeight - area.height - below.height)
                cursorShape: Qt.IBeamCursor
                onClicked: { area.forceActiveFocus(); area.cursorPosition = area.length }
            }
        }
    }

    OMenu {
        id: editMenu
        parent: area
        function openAt(px, py) {
            x = px; y = py
            open()
        }
        // a misspelt word: its corrections, then add it to the dictionary or ignore it
        Repeater {
            model: editor.misspelt.word ? editor.misspelt.suggestions : []
            OMenuItem {
                required property string modelData
                text: modelData; iconName: "check"
                onTriggered: { rich.replaceRange(area.textDocument, editor.misspelt.start, editor.misspelt.end, modelData); area.forceActiveFocus() }
            }
        }
        OMenuItem {
            visible: !!editor.misspelt.word && editor.misspelt.suggestions.length === 0
            enabled: false; text: plume.t.spell_none; iconName: "info"
        }
        OMenuItem { visible: !!editor.misspelt.word; text: plume.t.spell_add.replace("%1", editor.misspelt.word || ""); iconName: "book"; onTriggered: { spell.add(editor.misspelt.word); area.forceActiveFocus() } }
        OMenuItem { visible: !!editor.misspelt.word; text: plume.t.spell_ignore; iconName: "eyeOff"; onTriggered: { spell.ignore(editor.misspelt.word); area.forceActiveFocus() } }
        Rectangle { visible: !!editor.misspelt.word; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: editor.c.hairline }
        OMenuItem { visible: area.selectedText !== ""; text: plume.t.cut; iconName: "draft"; hint: plume.k("Ctrl+X"); onTriggered: { area.cut(); area.forceActiveFocus() } }
        OMenuItem { visible: area.selectedText !== ""; text: plume.t.copy; iconName: "draft"; hint: plume.k("Ctrl+C"); onTriggered: { area.copy(); area.forceActiveFocus() } }
        OMenuItem { text: plume.t.paste; iconName: "import"; hint: plume.k("Ctrl+V"); onTriggered: editor.paste() }
        OMenuItem { text: plume.t.paste_plain; iconName: "import"; hint: plume.k("Ctrl+Shift+V"); onTriggered: editor.pastePlain() }
        OMenuItem { text: plume.t.select_all; iconName: "check"; onTriggered: { area.forceActiveFocus(); area.selectAll() } }
        OMenuItem { text: plume.t.fmt_link; iconName: "link"; onTriggered: editor.openLink() }
    }

    Popup {
        id: linkPopup
        property int start
        property int end
        parent: area
        x: Math.min(Math.max(0, area.cursorRectangle.x), area.width - width)
        y: area.cursorRectangle.y + area.cursorRectangle.height + 6
        width: 340
        padding: 12
        focus: true
        background: Rectangle { radius: 10; color: editor.c.overlay; border.width: 1; border.color: editor.c.overlayLine }
        function apply(url) {
            rich.setLink(area.textDocument, start, end, url, linkLabel.text)
            close()
            area.forceActiveFocus()
        }
        contentItem: ColumnLayout {
            spacing: 8
            OTextField { id: linkLabel; Layout.fillWidth: true; visible: linkPopup.start === linkPopup.end; placeholderText: plume.t.fmt_link_text }
            OTextField { id: linkField; Layout.fillWidth: true; placeholderText: "https://…"; onAccepted: linkPopup.apply(text) }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                OButton { visible: linkField.text !== ""; kind: "quiet"; height_: 30; text: plume.t.fmt_unlink; onClicked: linkPopup.apply("") }
                Item { Layout.fillWidth: true }
                OButton { kind: "primary"; height_: 30; text: plume.t.ok; onClicked: linkPopup.apply(linkField.text) }
            }
        }
    }
}
