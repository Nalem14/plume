// The note's text: plain Markdown, drawn as one reads it (helper: notes_core.editor), with round boxes over the
// checklist marks and dots over the bullets. What is typed is saved a moment later (and at once when another
// note opens). Return continues a list (renumbered), Tab indents it; a table is drawn and written in cell by cell
// (NoteTable.qml). Ctrl+V of an image attaches it; text copied from a page or a mail keeps its formatting (as
// Markdown; Ctrl+Maj+V: plain). « / », « [[ », « # » and « @ » propose what to put there (Choices.qml); misspelt words are
// underlined (Waves.qml), the right button corrects them; Alt+↑/↓ move lines; a box or a dot drags.
import QtQuick
import QtQuick.Controls
import "components"
import "emoji.js" as Emoji
import "palette.js" as Palette

Flickable {
    id: flick
    readonly property var c: theme.c
    property string key
    property var helper
    property bool readOnly: false
    // the letters and the paper of the note (« Aa »): shared with Notes on the web
    property var look: ({ size: 17, font: "sans", paper: "plain" })
    readonly property int textSize: look.size || 17
    readonly property string paper: look.paper || "plain"
    readonly property int rule: paper === "plain" ? 0 : Math.round(textSize * 28 / 17)
    readonly property string family: look.font === "serif" ? "Literata" : look.font === "mono" ? "JetBrains Mono" : "Schibsted Grotesk"
    property real maxWidth: desk.prefs.width === "wide" ? 1060 : 760
    // what stands beside the text and scrolls with it (the margin): it asks for its width, 0 when it steps aside
    property Component aside: null
    property real asideWidth: 0
    readonly property alias beside: beside_.item
    property int pointed: -1                 // a line shown from the margin
    readonly property int hoverLine: hover.hovered && asideWidth > 0 ? lineStart(area.positionAt(hover.point.position.x, hover.point.position.y)) : -1
    function lineTop(pos) { return area.y + area.positionToRectangle(Math.max(0, Math.min(pos, area.length))).y }
    property alias area: area
    property alias text: area.text
    property bool dirty: false
    property bool loading: false
    property string before: ""              // the text as last read or saved: what a sync brought since is merged with
    property Component header: null
    property Component footer: null
    property bool held: false                // something stands in the text that Échap puts away first (what Ornis proposes): escaped() → done
    property var escaped: null
    signal saved()
    signal linkRequested()                   // Ctrl+Maj+K: « Lier à… »
    // « Rechercher dans la note »: what is looked for, its matches (positions) and the one shown
    property string findText: ""
    property var found: []
    property int foundAt: -1
    property real dragY: -1                  // a list item being dragged: where it would go

    contentWidth: width
    contentHeight: Math.max(column.implicitHeight, asideWidth > 0 && beside_.item ? beside_.item.implicitHeight : 0)
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    function ensureVisible(r) {
        const top = area.y + r.y - 24, bottom = area.y + r.y + r.height + 48
        if (contentY > top)
            contentY = Math.max(0, top)
        else if (contentY + height < bottom)
            contentY = Math.min(contentHeight - height, bottom - height)
    }

    function raw() { return helper ? helper.written() : area.text }
    // ---- loading and saving ----------------------------------------------------------------------------
    function load(content) {
        loading = true
        area.text = content || ""
        before = content || ""
        if (helper) helper.settle()
        loading = false
        dirty = false
        saveTimer.stop()
    }
    function flush() {
        if (dirty && key !== "" && !readOnly)
            renumberAt(area.cursorPosition)
        if (dirty && key !== "") {
            saveTimer.stop()
            dirty = false
            const was = before
            before = raw()
            notes.setContent(key, before, was)
            saved()
        }
    }
    // a sync changed the note while it is open: only what differs changes, and the letter typed next still goes in its word (or its cell)
    function takeRemote(content) {
        content = content || ""
        if (dirty || raw() === content)
            return
        const head = area.cursorPosition, tail = head === area.selectionStart ? area.selectionEnd : area.selectionStart
        const cell = cellField ? cellRange() : null, typing = cell ? cellField.cursorPosition : 0, said = cell ? cellField.text : ""
        const y = area.positionToRectangle(head).y - contentY
        loading = true
        const at = helper.take(content, [tail, head, cell ? cell.from : 0])
        if (cell) { area.cursorPosition = at[2]; followCell(at[2], typing, said) }
        else if (at[0] !== at[1]) area.select(at[0], at[1])
        else area.cursorPosition = at[1]
        before = content
        helper.settle()
        loading = false
        dirty = false
        saveTimer.stop()
        // what one reads or writes does not jump when lines come above it
        if (area.activeFocus) contentY = Math.max(0, area.positionToRectangle(area.cursorPosition).y - y)
        if (findText) refind(false)
    }
    // the cell being written in is maybe on another row, in another table
    function followCell(pos, typing, said) {
        const table = tableAt(pos), t = tables[table]
        if (!t) { closeCell(); area.forceActiveFocus(); return }
        const row = Math.max(0, t.rows.findIndex(r => pos >= r.pos && pos <= r.end))
        const col = t.rows[row].cells.findIndex(d => pos <= t.rows[row].pos + d.to)
        if (table === editTable && row === editRow && col === editCol) return               // the field followed by itself
        editCell(table, row, Math.max(0, col), true)
        if (cellField) cellField.cursorPosition = helper.moved(said, cellField.text, typing)
    }

    // ---- find (and replace) in the note ----------------------------------------------------------------------
    function refind(move) {
        found = findText ? helper.matches(findText) : []
        if (!found.length) foundAt = -1
        else if (move || foundAt < 0 || found.indexOf(foundAt) < 0) {
            const from = area.selectionStart
            const next = found.find(p => p >= from)
            foundAt = next === undefined ? found[0] : next
        }
        helper.setFind(findText, foundAt)
        if (move && foundAt >= 0) showMatch()
    }
    function setFind(text) { findText = text; refind(true) }
    function findStep(back) {
        if (!found.length) return
        const i = found.indexOf(foundAt)
        foundAt = found[(i + (back ? found.length - 1 : 1)) % found.length]
        helper.setFind(findText, foundAt)
        showMatch()
    }
    function showMatch() {
        area.select(foundAt, foundAt + findText.length)
        ensureVisible(area.positionToRectangle(foundAt))
    }
    function clearFind() { findText = ""; found = []; foundAt = -1; helper.setFind("", -1) }
    function replaceOne(text) {
        if (readOnly || foundAt < 0) return
        replaceRange(foundAt, foundAt + findText.length, text)
        const next = foundAt + text.length
        found = helper.matches(findText)
        const after = found.find(p => p >= next)
        foundAt = after === undefined ? (found.length ? found[0] : -1) : after
        helper.setFind(findText, foundAt)
        if (foundAt >= 0) showMatch()
    }
    function replaceAll(text) {
        if (readOnly || !found.length) return 0
        const count = found.length
        helper.replaceMany(found.map(p => [p, p + findText.length]), text)
        refind(false)
        return count
    }
    Timer { id: saveTimer; interval: 500; onTriggered: flick.flush() }

    // ---- editing helpers (all through insert/remove, so Ctrl+Z undoes them) --------------------------------
    // where the title begins: after the metadata of the file (--- … ---), when it has some
    function bodyStart() { const m = area.text.startsWith("---") ? /^---[ \t]*\n(?:[\s\S]*?\n)?---[ \t]*(?:\n+|$)/.exec(area.text) : null; return m ? m[0].length : 0 }
    function lineStart(pos) { return area.text.lastIndexOf("\n", pos - 1) + 1 }
    function lineEnd(pos) { const i = area.text.indexOf("\n", pos); return i < 0 ? area.text.length : i }
    function lineAt(pos) { return area.text.slice(lineStart(pos), lineEnd(pos)) }
    function replaceRange(from, to, text) {
        helper.replace(from, to, text)           // one step: one Ctrl+Z
    }
    // the lines of the selection (or of the cursor) changed by fn(line, index) → new line
    function mapLines(fn) {
        // a line chosen with its end (Maj+↓) does not take the next one with it
        const wholeLines = area.selectionEnd > area.selectionStart && area.text[area.selectionEnd - 1] === "\n"
        const from = lineStart(area.selectionStart), to = lineEnd(wholeLines ? area.selectionEnd - 1 : area.selectionEnd)
        const lines = area.text.slice(from, to).split("\n")
        const out = lines.map((l, i) => fn(l, i))
        const joined = out.join("\n")
        if (joined === lines.join("\n"))
            return
        replaceRange(from, to, joined)
        area.select(from, from + joined.length)
        if (lines.length === 1)
            area.cursorPosition = from + joined.length
    }
    readonly property var listMark: /^(\s*)([-*+] \[[ xX]\] |[-*+] |(\d+)([.)]) |> )(.*)$/
    function stripMark(line) {
        return line.replace(/^(\s*)([-*+] \[[ xX]\] |[-*+] |\d+[.)] |> |#{1,6} )/, "$1")
    }
    function setBlock(kind) {
        if (cellField) return                    // a cell holds words: no title, no list
        mapLines((line, i) => {
            const bare = stripMark(line)
            const indent = bare.match(/^\s*/)[0], body = bare.slice(indent.length)
            if (kind === "body") return indent + body
            if (kind === "title") return "# " + body.trim()
            if (kind === "heading") return "## " + body.trim()
            if (kind === "subheading") return "### " + body.trim()
            if (/^h[456]$/.test(kind)) return "#".repeat(kind[1]) + " " + body.trim()
            if (kind === "bullet") return indent + "- " + body
            if (kind === "number") return indent + (i + 1) + ". " + body
            if (kind === "quote") return indent + "> " + body
            if (kind === "check") return indent + "- [ ] " + body
            return line
        })
        if (kind === "number") renumberAt(area.selectionStart)
    }
    // Ctrl+Shift+L: a checklist, or back to text when it is one already
    function toggleChecklist() {
        const isCheck = /^\s*[-*+] \[[ xX]\] /.test(lineAt(area.cursorPosition))
        setBlock(isCheck ? "body" : "check")
    }
    function wrap(mark, closing) {
        closing = closing === undefined ? mark : closing
        if (cellField) {
            const f = cellField, a = f.selectionStart, b = f.selectionEnd, words = f.text.slice(a, b)
            const on = f.text.slice(a - mark.length, a) === mark && f.text.slice(b, b + closing.length) === closing
            f.text = on ? f.text.slice(0, a - mark.length) + words + f.text.slice(b + closing.length) : f.text.slice(0, a) + mark + words + closing + f.text.slice(b)
            const from = on ? a - mark.length : a + mark.length
            f.select(from, from + words.length)
            f.forceActiveFocus()
            return
        }
        const s = area.selectionStart, e = area.selectionEnd
        const selected = area.text.slice(s, e)
        if (selected.startsWith(mark) && selected.endsWith(closing) && selected.length >= mark.length + closing.length) {
            replaceRange(s, e, selected.slice(mark.length, selected.length - closing.length))
            area.select(s, e - mark.length - closing.length)
            return
        }
        if (area.text.slice(s - mark.length, s) === mark && area.text.slice(e, e + closing.length) === closing) {
            replaceRange(s - mark.length, e + closing.length, selected)
            area.select(s - mark.length, e - mark.length)
            return
        }
        replaceRange(s, e, mark + selected + closing)
        if (s === e)
            area.cursorPosition = s + mark.length
        else
            area.select(s + mark.length, e + mark.length)
    }
    function insertLink() {
        if (cellField) {
            const f = cellField, a = f.selectionStart, words = f.selectedText || app.t.link_text
            f.text = f.text.slice(0, a) + "[" + words + "](https://)" + f.text.slice(f.selectionEnd)
            f.select(a + words.length + 3, a + words.length + 11)
            f.forceActiveFocus()
            return
        }
        const s = area.selectionStart, e = area.selectionEnd
        const label = area.text.slice(s, e) || app.t.link_text
        replaceRange(s, e, "[" + label + "](https://)")
        area.select(s + label.length + 3, s + label.length + 11)
    }
    // a link to a mail, a note or a task (dropped, pasted or picked): inline, a space on each side; several
    // come as a list on their own lines
    function insertLinkAt(pos, md) {
        if (readOnly || !md)
            return
        pos = Math.max(0, Math.min(pos, area.length))
        if (md.indexOf("\n") >= 0) {
            const end = lineEnd(pos)
            area.insert(end, (area.text.slice(lineStart(pos), end).trim() ? "\n" : "") + md + "\n")
            return
        }
        const before = pos > 0 && !/\s/.test(area.text[pos - 1]) ? " " : ""
        const after = pos < area.length && !/\s/.test(area.text[pos]) ? " " : ""
        area.insert(pos, before + md + after)
        area.cursorPosition = pos + before.length + md.length + after.length
    }
    // the link of the note under a point ({url, start, end, label} or null): a [label](url) or a bare address
    function linkAt(pos) {
        const line = lineAt(pos), from = lineStart(pos), at = pos - from
        const re = /\[([^\]]*)\]\(([^)\s]+)\)|https?:\/\/[^\s<>()]+/g
        let m
        while ((m = re.exec(line)) !== null) {
            if (at >= m.index && at <= m.index + m[0].length)
                return { url: m[2] || m[0], label: m[1] || "", start: from + m.index, end: from + m.index + m[0].length }
        }
        return null
    }
    function isEntity(url) { return /^orneos:\/\/|\/apps\/notes\/(#\/)?note\/\d+|\/apps\/tasks\/#\/calendars\//.test(url) }
    // the blocks of the cloud's editor, around what is selected
    function insertAround(before, after, inside) {
        const s = area.selectionStart, e = area.selectionEnd
        const from = s === e ? lineStart(s) : lineStart(s), to = lineEnd(e)
        const words = area.text.slice(from, to).trim() || inside
        const lead = from > 0 && area.text.slice(lineStart(from - 1), from - 1).trim() !== "" ? "\n" : "", tail = area.text[to] === "\n" && area.text[to + 1] === "\n" ? "" : "\n"
        replaceRange(from, to, lead + before + words + after + tail)
        area.select(from + lead.length + before.length, from + lead.length + before.length + words.length)
    }
    // the callout the cursor is in: {pos, end (of its first line), close, closeEnd, kind}, or null
    function calloutHere() {
        const at = area.cursorPosition, re = /^\s{0,3}:::[ \t]*(\w*)[ \t]*$/gm
        let m, open = null
        while ((m = re.exec(area.text)) !== null) {
            if (m[1]) { if (m.index > at) return null; open = { pos: m.index, end: m.index + m[0].length, kind: m[1] } }
            else if (open) { if (m.index + m[0].length >= at) return Object.assign(open, { close: m.index, closeEnd: m.index + m[0].length }); open = null }
        }
        return null
    }
    // a callout of this kind; in one already, its kind changes, and the same again takes the frame away (as on the web)
    function insertCallout(kind) {
        kind = kind || "info"
        const box = calloutHere()
        if (!box) { insertAround("::: " + kind + "\n", "\n:::", ""); return }
        const at = area.cursorPosition, first = "::: " + kind, inside = area.text.slice(Math.min(box.end + 1, box.close), Math.max(box.end + 1, box.close) - 1)
        replaceRange(box.pos, box.closeEnd, box.kind === kind ? inside : first + area.text.slice(box.end, box.closeEnd))
        area.cursorPosition = Math.max(box.pos, Math.min(area.length, at + (box.kind === kind ? box.pos - box.end - 1 : first.length - (box.end - box.pos))))
    }
    readonly property var callouts: [["info", "info", app.t.co_info], ["success", "done", app.t.co_success], ["warn", "warning", app.t.co_warn], ["error", "priority", app.t.co_error], ["question", "chat", app.t.co_question]]
    function insertFold() {
        insertAround("<details>\n<summary>" + app.t.fold_title + "</summary>\n\n", "\n\n</details>", "")
        const at = area.text.lastIndexOf("<summary>", area.selectionStart)
        if (at >= 0) area.select(at + 9, at + 9 + app.t.fold_title.length)
    }
    // [^1] here, its words at the end of the note
    function insertFootnote() {
        let n = 1
        while (area.text.indexOf("[^" + n + "]") >= 0) n++
        area.insert(area.cursorPosition, "[^" + n + "]")
        const end = area.text.replace(/\s+$/, "").length
        replaceRange(end, area.length, "\n\n[^" + n + "]: ")
        area.cursorPosition = area.length
    }
    function insertBlock(text) {
        if (tableAt(area.cursorPosition) >= 0) { editTable = tableAt(area.cursorPosition); leaveTable(true) }     // never inside a table
        const at = area.cursorPosition
        const before = area.text.slice(lineStart(at), at).trim() !== "" ? "\n" : ""
        area.insert(lineEnd(at), before + text)
    }
    function insertTable() {
        const text = "\n| " + app.t.table_col + " 1 | " + app.t.table_col + " 2 |\n|---|---|\n|  |  |\n"
        const from = lineStart(area.cursorPosition)
        insertBlock(text)
        // its first title, ready to be typed over
        const at = area.text.indexOf(text.trim(), from)
        const table = tables.findIndex(t => t.pos === at)
        if (table >= 0) editCell(table, 0, 0, true, true)
    }
    function insertAtCursor(text) {
        if (!text)
            return
        if (tableAt(area.cursorPosition) >= 0) { editTable = tableAt(area.cursorPosition); leaveTable(true) }
        const at = area.cursorPosition
        const lead = at > 0 && area.text[at - 1] !== "\n" ? "\n" : ""
        area.insert(at, lead + text + "\n")
    }
    function toggleCheckAt(pos) {
        if (readOnly)
            return
        const open = area.text.indexOf("[", pos)
        if (open < 0 || open > pos + 6)
            return
        const keep = area.cursorPosition
        const now = area.text[open + 1]
        replaceRange(open + 1, open + 2, now === " " ? "x" : " ")
        area.cursorPosition = keep
    }

    // ---- numbered lists: 1, 2, 3 again after an item is added, moved or taken out --------------------------------
    readonly property var numbered: /^(\s*)(\d+)([.)])(\s)/
    function renumberAt(pos) {
        const lines = area.text.split("\n")
        let at = 0, index = 0
        for (; index < lines.length; index++) {
            if (at + lines[index].length >= pos) break
            at += lines[index].length + 1
        }
        if (index >= lines.length) return
        const inList = l => /^\s*([-*+]|\d+[.)])\s/.test(l) || (/^\s+\S/.test(l))
        if (!inList(lines[index])) return
        let first = index, last = index
        while (first > 0 && inList(lines[first - 1])) first--
        while (last + 1 < lines.length && inList(lines[last + 1])) last++
        // each level starts from its smallest number (an item moved to the top keeps the list at 1)
        const startAt = {}
        for (const line of lines.slice(first, last + 1)) {
            const m = line.match(numbered)
            if (!m) continue
            const indent = m[1].length
            startAt[indent] = startAt[indent] === undefined ? parseInt(m[2]) : Math.min(startAt[indent], parseInt(m[2]))
        }
        const next = {}
        let changed = false
        const out = lines.slice(first, last + 1).map(line => {
            const m = line.match(numbered)
            const indent = (line.match(/^\s*/)[0]).length
            for (const k in next) if (Number(k) > indent) delete next[k]
            if (!m) { if (/^\s*[-*+]\s/.test(line)) delete next[indent]; return line }
            const n = next[indent] === undefined ? startAt[indent] : next[indent]
            next[indent] = n + 1
            if (n === parseInt(m[2])) return line
            changed = true
            return m[1] + n + m[3] + m[4] + line.slice(m[0].length)
        })
        if (!changed) return
        let start = 0
        for (let i = 0; i < first; i++) start += lines[i].length + 1
        const old = lines.slice(first, last + 1).join("\n"), joined = out.join("\n")
        const keep = area.cursorPosition
        replaceRange(start, start + old.length, joined)
        area.cursorPosition = Math.min(area.length, keep + (keep > start ? joined.length - old.length : 0))
    }

    // ---- tables: Tab to the next cell, Return for a new row, columns lined up ----------------------------------
    function isTable(line) { return /^\s*\|/.test(line) }
    function tableBlock(pos) {
        const lines = area.text.split("\n")
        let at = 0, index = 0
        for (; index < lines.length; index++) {
            if (at + lines[index].length >= pos) break
            at += lines[index].length + 1
        }
        if (index >= lines.length || !isTable(lines[index])) return null
        let first = index, last = index
        while (first > 0 && isTable(lines[first - 1])) first--
        while (last + 1 < lines.length && isTable(lines[last + 1])) last++
        let start = 0
        for (let i = 0; i < first; i++) start += lines[i].length + 1
        return { lines: lines.slice(first, last + 1), start: start, row: index - first }
    }
    function cells(line) {
        let t = line.trim()
        if (t.startsWith("|")) t = t.slice(1)
        if (t.endsWith("|") && !t.endsWith("\\|")) t = t.slice(0, -1)
        // an escaped bar is a character of its cell
        return t.replace(/\\\|/g, "\u0001").split("|").map(c => c.trim().replace(/\u0001/g, "\\|"))
    }
    function isRule(cellsOf) { return cellsOf.length > 0 && cellsOf.every(c => /^:?-{1,}:?$/.test(c)) }
    // the table rebuilt with its columns lined up; the cursor goes to cell (row, col) when given
    function layoutTable(block, rows, row, col, offset) {
        const width = Math.max(...rows.map(r => r.length))
        rows = rows.map(r => r.concat(Array(width - r.length).fill("")))
        const sizes = []
        for (let c = 0; c < width; c++)
            sizes.push(Math.max(3, ...rows.map(r => isRule(r) ? 3 : r[c].length)))
        const out = rows.map(r => "| " + r.map((cell, c) => {
            if (isRule(r)) {
                const left = cell.startsWith(":"), right = cell.endsWith(":")
                return (left ? ":" : "-") + "-".repeat(sizes[c] - 2) + (right ? ":" : "-")
            }
            return cell + " ".repeat(sizes[c] - cell.length)
        }).join(" | ") + " |")
        const old = block.lines.join("\n"), joined = out.join("\n")
        if (joined !== old)
            replaceRange(block.start, block.start + old.length, joined)
        if (row !== undefined) {
            let at = block.start
            for (let i = 0; i < row; i++) at += out[i].length + 1
            at += 2
            for (let c = 0; c < col; c++) at += sizes[c] + 3
            area.cursorPosition = at + Math.min(offset || 0, rows[row][col].length)
        }
    }
    function cellAt(block, pos) {
        let at = block.start
        for (let i = 0; i < block.row; i++) at += block.lines[i].length + 1
        const line = block.lines[block.row], inLine = pos - at
        const before = line.slice(0, inLine)
        const col = Math.max(0, (before.replace(/\\\|/g, "  ").match(/\|/g) || []).length - (line.trim().startsWith("|") ? 1 : 0))
        const cellStart = before.replace(/\\\|/g, "  ").lastIndexOf("|") + 1
        const raw = line.slice(cellStart, inLine)
        return { col: col, offset: raw.replace(/^\s+/, "").length }
    }
    function tableTab(back) {
        const block = tableBlock(area.cursorPosition)
        if (!block) return false
        const rows = block.lines.map(cells)
        const here = cellAt(block, area.cursorPosition)
        let row = block.row, col = Math.min(here.col, rows[row].length - 1) + (back ? -1 : 1)
        const width = Math.max(...rows.map(r => r.length))
        if (col >= width) { col = 0; row++ }
        if (col < 0) { col = width - 1; row-- }
        while (row >= 0 && row < rows.length && isRule(rows[row])) row += back ? -1 : 1
        if (row < 0) { row = 0; col = 0 }
        if (row >= rows.length) rows.push(Array(width).fill(""))
        layoutTable(block, rows, row, col, 999)
        return true
    }
    function tableReturn() {
        const block = tableBlock(area.cursorPosition)
        if (!block) return false
        const rows = block.lines.map(cells)
        const width = Math.max(...rows.map(r => r.length))
        let row = block.row + 1
        if (row < rows.length && isRule(rows[row])) row++
        rows.splice(row, 0, Array(width).fill(""))
        layoutTable(block, rows, row, 0, 0)
        return true
    }
    function tableEdit(what) {
        const block = tableBlock(area.cursorPosition)
        if (!block) return
        const rows = block.lines.map(cells)
        const width = Math.max(...rows.map(r => r.length))
        const here = cellAt(block, area.cursorPosition)
        let row = block.row, col = Math.min(here.col, width - 1)
        // under the header, a row goes after the rule
        if (what === "row") { if (row + 1 < rows.length && isRule(rows[row + 1])) row++; rows.splice(row + 1, 0, Array(width).fill("")); row++ }
        else if (what === "rowAbove" && row > 0) rows.splice(row, 0, Array(width).fill(""))
        else if (what === "columnBefore") rows.forEach(r => r.splice(col, 0, isRule(r) ? "---" : ""))
        else if (what === "left" || what === "center" || what === "right") rows.forEach(r => { if (isRule(r)) r[col] = { left: "---", center: ":-:", right: "--:" }[what] })
        else if (what === "sortUp" || what === "sortDown") {
            const from = rows.findIndex(isRule) + 1, body = rows.splice(from)
            sortRows(body, col, what === "sortDown")
            body.forEach(r => rows.push(r))
        }
        else if (what === "column") { rows.forEach(r => r.splice(col + 1, 0, isRule(r) ? "---" : "")); col++ }
        else if (what === "deleteRow" && row > 0 && !isRule(rows[row]) && rows.length > 2) { rows.splice(row, 1); row = Math.min(row, rows.length - 1) }
        else if (what === "deleteColumn" && width > 1) { rows.forEach(r => r.splice(col, 1)); col = Math.max(0, col - 1) }
        else if (what === "deleteTable") {
            closeCell()
            const end = block.start + block.lines.join("\n").length
            replaceRange(block.start, Math.min(area.length, end + 1), "")
            area.cursorPosition = Math.min(block.start, area.length)
            area.forceActiveFocus()
            return
        }
        if (isRule(rows[row])) row = Math.max(0, row - 1)
        closeCell()
        layoutTable(block, rows, row, col, 0)
        if (what !== "deleteTable") Qt.callLater(flick.enterTable)
    }
    // by numbers (« 1 250,50 € », « 12 % ») when the whole column holds some, else by words; the empty cells stay last
    function sortRows(rows, col, down) {
        const said = r => String(r[col] || "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\*\*|__|~~|==|`/g, "").trim()
        const number = s => {
            let n = s.replace(/[\s\u00a0\u202f'’€$£%]/g, "")
            if (/,\d+$/.test(n) && n.lastIndexOf(",") > n.lastIndexOf(".") && (n.match(/,/g).length === 1)) n = n.replace(/\./g, "").replace(",", ".")
            else n = n.replace(/,/g, "")
            return /^[-+]?\d+(\.\d+)?$/.test(n) ? Number(n) : NaN
        }
        const all = rows.map((r, i) => ({ r: r, i: i, s: said(r), n: number(said(r)) })), full = all.filter(x => x.s !== "")
        const counts = full.length > 0 && full.every(x => !isNaN(x.n))
        full.sort((a, b) => (counts ? a.n - b.n : folded(a.s).localeCompare(folded(b.s)) || a.s.localeCompare(b.s)) * (down ? -1 : 1) || a.i - b.i)
        full.concat(all.filter(x => x.s === "")).forEach((x, i) => rows[i] = x.r)
    }
    function inTable() { return isTable(lineAt(area.cursorPosition)) }

    // ---- the tables drawn (NoteTable.qml): one cell at a time is written in --------------------------------------------
    property var tables: []
    property int editTable: -1
    property int editRow: -1
    property int editCol: -1
    property bool editAtEnd: true
    property bool editAll: false
    property var cellField: null             // the field of that cell
    property bool byArrow: false             // the cursor comes into a table with ↑ or ↓: its first column
    Connections {
        target: flick.helper
        function onTablesChanged() {
            flick.tables = flick.helper.tables
            const t = flick.tables[flick.editTable]
            if (flick.editTable >= 0 && (!t || flick.editRow >= t.rows.length || flick.editCol >= t.cols)) flick.closeCell()
        }
    }
    function tableAt(pos) { return tables.findIndex(t => pos >= t.pos && pos <= t.end) }
    function closeCell() { editTable = -1; editRow = -1; editCol = -1 }
    // a cell as typed ↔ as written in the note: one line, its bars escaped, no space around
    function written(text) { return text.trim().replace(/\|/g, "\\|").replace(/\n/g, "<br>") }
    function typed(text) { return text.trim() }
    function cellRange() {
        const row = editTable >= 0 && tables[editTable] ? tables[editTable].rows[editRow] : null, d = row ? row.cells[editCol] : null
        return d ? { from: row.pos + d.from, to: row.pos + d.to } : null
    }
    function writeCell(text) {
        const at = cellRange()
        if (!at || readOnly) return
        const now = written(text)
        if (area.text.slice(at.from, at.to) === now) return
        replaceRange(at.from, at.to, now)
        area.cursorPosition = at.from
    }
    function editCell(table, row, col, atEnd, all) {
        const t = tables[table]
        if (!t || readOnly || !t.rows[row]) return
        // a row shorter than the others: its missing cells are made first
        if (!t.rows[row].cells[col]) {
            const block = tableBlock(t.rows[row].pos + 1)
            if (!block) return
            layoutTable(block, block.lines.map(cells))
        }
        editAtEnd = atEnd !== false
        editAll = !!all
        editTable = table; editRow = row; editCol = col
        const at = cellRange()
        if (at) { area.deselect(); area.cursorPosition = at.from }
        if (cellField) cellField.forceActiveFocus()
    }
    // the cursor of the text is in a table drawn: the keyboard goes to its cell
    function enterTable() {
        const table = readOnly || area.selectionStart !== area.selectionEnd ? -1 : tableAt(area.cursorPosition)
        if (table < 0) { byArrow = false; return }
        const t = tables[table], pos = area.cursorPosition
        let row = t.rows.findIndex(r => pos >= r.pos && pos <= r.end)
        if (row < 0) row = 0                                       // on its rule
        let col = t.rows[row].cells.findIndex(d => pos <= t.rows[row].pos + d.to)
        if (col < 0) col = t.rows[row].cells.length - 1
        editCell(table, row, byArrow ? 0 : col, !byArrow && pos !== t.pos)
        byArrow = false
    }
    function leaveTable(down) {
        const t = tables[editTable]
        closeCell()
        if (!t) { area.forceActiveFocus(); return }
        if (down && t.end >= area.length) area.insert(area.length, "\n")       // nothing under it: a line to go on writing
        if (!down && t.pos === 0) area.insert(0, "\n")
        area.cursorPosition = down ? t.end + 1 : Math.max(0, t.pos - 1)
        area.forceActiveFocus()
    }
    function addRow() {
        const t = tables[editTable], at = t.end
        area.insert(at, "\n|" + "  |".repeat(t.cols))
    }
    function cellStep(way, arrow) {
        const table = editTable, t = tables[table]
        if (!t) return
        let row = editRow, col = editCol + way
        if (col >= t.cols) { col = 0; row++ }
        if (col < 0) { col = t.cols - 1; row-- }
        if (row < 0) { leaveTable(false); return }
        if (row >= t.rows.length) { if (arrow) { leaveTable(true); return } addRow() }
        editCell(table, row, col, arrow ? way < 0 : true, !arrow)
    }
    function cellDown(add) {
        const table = editTable, t = tables[table], row = editRow + 1, col = editCol
        if (!t) return
        if (row >= t.rows.length) { if (!add) { leaveTable(true); return } addRow() }
        editCell(table, row, col, true)
    }
    function cellUp() { if (editRow > 0) editCell(editTable, editRow - 1, editCol, true); else leaveTable(false) }
    function openRef(url) {
        if (url.startsWith("image:")) { const ref = url.slice(6); if (/^https?:/.test(ref)) notes.openLink(ref); else notes.openAttachment(key, ref) }
        else if (/^https?:|^mailto:|^orneos:/.test(url)) notes.openLink(url)
        else notes.openAttachment(key, decodeURIComponent(url))
    }

    // ---- checklists ---------------------------------------------------------------------------------------------
    function uncheckAll() {
        let inside = false
        const out = area.text.split("\n").map(l => {
            if (/^\s{0,3}(```|~~~)/.test(l)) { inside = !inside; return l }
            return inside ? l : l.replace(/^(\s*[-*+]\s+\[)[xX](\]\s)/, "$1 $2")
        }).join("\n")
        if (out !== area.text) { const keep = area.cursorPosition; replaceRange(0, area.length, out); area.cursorPosition = keep; return true }
        return false
    }
    // the items checked go to the end of their list, with what is indented under them
    function checkedDown() {
        const lines = area.text.split("\n")
        const check = /^(\s*)[-*+]\s+\[([ xX])\]\s/
        let i = 0, changed = false
        while (i < lines.length) {
            if (!check.test(lines[i]) || lines[i].match(/^\s*/)[0].length) { i++; continue }
            const groups = []
            while (i < lines.length && check.test(lines[i]) && !lines[i].match(/^\s*/)[0].length) {
                const g = [lines[i]]
                i++
                while (i < lines.length && /^\s+\S/.test(lines[i])) g.push(lines[i++])
                groups.push(g)
            }
            const open = groups.filter(g => / \[ \]/.test(g[0].slice(0, 8)))
            const done = groups.filter(g => !/ \[ \]/.test(g[0].slice(0, 8)))
            const sorted = open.concat(done)
            if (sorted.some((g, k) => g !== groups[k])) {
                changed = true
                const flat = [].concat(...sorted)
                lines.splice(i - flat.length, flat.length, ...flat)
            }
        }
        if (changed) { const keep = area.cursorPosition; replaceRange(0, area.length, lines.join("\n")); area.cursorPosition = Math.min(keep, area.length) }
        return changed
    }

    // ---- moving lines: Alt+↑/↓, or a list item dragged by its box or dot ----------------------------------------
    function lineIndex(lines, pos) {
        let at = 0
        for (let i = 0; i < lines.length; i++) {
            if (at + lines[i].length >= pos) return i
            at += lines[i].length + 1
        }
        return lines.length - 1
    }
    function offsetOf(lines, index) { let at = 0; for (let i = 0; i < index; i++) at += lines[i].length + 1; return at }
    function moveLines(down) {
        const lines = area.text.split("\n")
        const a = lineIndex(lines, area.selectionStart), b = lineIndex(lines, area.selectionEnd)
        if (down ? b + 1 >= lines.length : a === 0) return
        const cursorLine = lineIndex(lines, area.cursorPosition)
        const inCursor = area.cursorPosition - offsetOf(lines, cursorLine)
        const original = lines.slice()
        const block = lines.splice(a, b - a + 1)
        const to = down ? a + 1 : a - 1
        lines.splice(to, 0, ...block)
        const from = Math.min(a, to), until = Math.max(b, to + block.length - 1)
        const start = offsetOf(original, from)
        const old = original.slice(from, until + 1).join("\n")
        replaceRange(start, start + old.length, lines.slice(from, until + 1).join("\n"))
        const now = to + (cursorLine - a)
        area.cursorPosition = offsetOf(lines, now) + Math.min(inCursor, lines[now].length)
        renumberAt(area.cursorPosition)
    }
    function dropItem(fromPos, y) {
        dragY = -1
        if (readOnly) return
        const lines = area.text.split("\n")
        const from = lineIndex(lines, fromPos)
        const indent = lines[from].match(/^\s*/)[0].length
        let end = from
        while (end + 1 < lines.length && lines[end + 1].trim() !== "" && lines[end + 1].match(/^\s*/)[0].length > indent) end++
        let target = lineIndex(lines, area.positionAt(area.leftPadding + 40, Math.max(0, y)))
        if (target >= from && target <= end) return
        const group = lines.slice(from, end + 1)
        const rest = lines.slice(0, from).concat(lines.slice(end + 1))
        const indentOf = l => l.match(/^\s*/)[0].length
        let at = target
        if (target > end) {
            // going down: after the item dropped on, and after what is indented under it
            at = target - group.length + 1
            const base = indentOf(lines[target])
            while (at < rest.length && rest[at].trim() !== "" && indentOf(rest[at]) > base) at++
        }
        rest.splice(at, 0, ...group)
        const low = Math.min(from, at), high = Math.max(end, at + group.length - 1)
        const start = offsetOf(lines, low)
        const old = lines.slice(low, high + 1).join("\n")
        replaceRange(start, start + old.length, rest.slice(low, high + 1).join("\n"))
        area.cursorPosition = offsetOf(rest, at) + rest[at].length
        renumberAt(area.cursorPosition)
    }

    // ---- what opens while typing: « / » to insert, « [[ » to link a note, « # » the tags, « @ » the people ----------
    property var choices: []                 // [{icon, label, sub, text (put there) or run()}]
    property int choicePick: 0
    property int choiceFrom: -1              // where the « / » is
    property string choiceKind: ""
    property int choiceOff: -1               // closed with Échap: not again at the same place
    property var extras: () => []            // what the window around can insert too (Editor.qml): files, tasks, Ornis…
    // (« @ » : up to 64 characters, the longest name an account can have)
    readonly property var openers: [/(?:^|\s)(\/)([^\s\/\\()\[\]{}<>"]{0,30})$/, /(?:^|[\s(])(\[\[)([^\[\]\n]{0,60})$/, /(?:^|[\s(])(@)([^\s@()\[\]][^@()\[\]\n]{0,63}|)$/, /(?:^|\s)(#)([^\s#`()\[\]]{1,40})$/, /(?:^|[\s(])(:)([A-Za-zÀ-ÿ_+]{2,24}|)$/]
    property int emojiAt: -1                 // « Émoji » chosen in the menu: the usual ones, before anything is typed
    function folded(words) { return String(words).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
    function inCode(pos) { return (area.text.slice(0, pos).match(/^\s{0,3}(```|~~~)/gm) || []).length % 2 === 1 }
    function closeChoices() { if (choices.length) choices = []; choiceKind = "" }
    function updateChoices() {
        if (readOnly || !area.activeFocus || area.selectionStart !== area.selectionEnd) { closeChoices(); return }
        const at = area.cursorPosition, before = area.text.slice(lineStart(at), at)
        let m = null
        for (const re of openers) if ((m = before.match(re))) break
        if (m && m[1] === "@" && m[2].split(" ").length > 2) m = null
        const from = m ? at - m[1].length - m[2].length : -1
        if (m && m[1] === ":" && !m[2] && emojiAt !== from) m = null           // « Liste : » is no emoji
        if (!m || from === choiceOff || inCode(at)) { if (!m) choiceOff = -1; closeChoices(); return }
        choiceOff = -1
        const typed = m[2], f = folded(typed)
        choiceKind = m[1]; choiceFrom = from; choicePick = 0
        if (m[1] === "/") choices = blocks().concat(extras()).filter(i => i && folded(i.label).indexOf(f) >= 0)
        else if (m[1] === "#") choices = notes.allTags.map(t => t.tag).filter(t => folded(t).indexOf(f) >= 0 && folded(t) !== f).slice(0, 8).map(t => ({ icon: "hash", label: "#" + t, text: "#" + t + " " }))
        else if (m[1] === ":") choices = typed ? Emoji.search(typed, 8).map(e => ({ face: e.emoji, label: e.code.replace(/_/g, " "), text: e.emoji + " " }))
                                               : Emoji.POPULAR.map(e => ({ face: e, label: Emoji.codeOf(e).replace(/[:_]/g, " ").trim(), text: e + " " }))
        else if (m[1] === "@") choices = key ? notes.people(key, typed).map(personChoice) : []
        else {
            const words = typed.trim()
            choices = notes.named(words, key).map(n => ({ icon: "note", label: n.title, sub: n.folder, run: () => putLink(n.key) }))
                .concat(words ? [{ icon: "plus", label: app.t.create_note.replace("%1", words), run: () => putLink(notes.createNamed(words, key)) }] : [])
        }
    }
    function personChoice(p) { return { icon: "user", label: p.name, sub: p.id === p.name ? "" : p.id, text: "@[" + p.name.replace(/[\[\]]/g, "") + "](mention://user/" + encodeURIComponent(p.id) + ") ", run: () => { flush(); notes.mentioned(key, p.id) } } }
    Connections {
        target: notes
        // who the cloud knows under this exact name comes a moment later
        function onPeopleFound(typed, rows) {
            if (flick.choiceKind !== "@" || flick.area.text.slice(flick.choiceFrom + 1, flick.area.cursorPosition) !== typed) return
            const have = flick.choices.map(c => c.text)
            flick.choices = flick.choices.concat(rows.map(flick.personChoice).filter(c => have.indexOf(c.text) < 0))
        }
    }
    function putLink(noteKey) { const md = noteKey ? notes.noteLink(noteKey) : ""; if (md) area.insert(area.cursorPosition, md + " ") }
    function takeChoice(i) {
        const item = choices[i], from = choiceFrom
        if (!item) return
        closeChoices()
        replaceRange(from, area.cursorPosition, item.text || "")
        area.cursorPosition = from + (item.text || "").length
        area.forceActiveFocus()
        if (item.run) item.run()
    }
    // the blocks every text can take (the note, the journal, a quick note)
    function blocks() {
        const t = app.t
        return [
            { icon: "checklist", label: t.checklist, sub: t.ins_todo, run: () => setBlock("check") },
            { icon: "format", label: t.fmt_heading, sub: t.ins_heading, run: () => setBlock("heading") },
            { icon: "format", label: t.fmt_subheading, run: () => setBlock("subheading") },
            { icon: "format", label: t.fmt_h4, run: () => setBlock("h4") },
            { icon: "listBullet", label: t.fmt_bullets, run: () => setBlock("bullet") },
            { icon: "listNumber", label: t.fmt_numbers, run: () => setBlock("number") },
            { icon: "table", label: t.table, sub: t.ins_table, run: () => insertTable() },
            { icon: "info", label: t.fmt_callout, sub: t.ins_callout, run: () => insertCallout() },
        ].concat(callouts.slice(1).map(k => ({ icon: k[1], label: k[2], sub: t.fmt_callout, run: () => insertCallout(k[0]) })), [
            { icon: "quote", label: t.fmt_quote, run: () => setBlock("quote") },
            { icon: "chevronDown", label: t.fmt_fold, sub: t.ins_fold, run: () => insertFold() },
            { icon: "code", label: t.fmt_codeblock, run: () => insertCode() },
            { icon: "rule", label: t.fmt_rule, run: () => insertBlock("\n---\n") },
            { icon: "smile", label: t.emoji, sub: t.ins_emoji, run: () => askEmoji() },
            { icon: "calendar", label: t.fmt_date, text: desk.dateWords() + " " },
            { icon: "code", label: t.fmt_math, sub: t.ins_math, run: () => wrap("$") },
            { icon: "branch", label: t.diagram, sub: t.ins_diagram, run: () => insertDiagram() },
            { icon: "hash", label: t.fmt_footnote, run: () => insertFootnote() },
        ])
    }
    function askEmoji() {
        const at = area.cursorPosition, before = at > 0 ? area.text[at - 1] : "\n"
        emojiAt = at + (/[\s(]/.test(before) ? 0 : 1)
        area.insert(at, emojiAt > at ? " :" : ":")
        area.forceActiveFocus()
        updateChoices()
    }
    readonly property var languages: ["bash", "c", "cpp", "csharp", "css", "dockerfile", "go", "html", "ini", "java", "javascript", "json", "kotlin", "markdown", "mermaid", "php", "python", "ruby", "rust", "sql", "swift", "typescript", "xml", "yaml"]
    function setLanguage(code, lang) {
        const line = lineAt(code.pos), m = line.match(/^\s*(`+|~+)/)
        if (m) replaceRange(code.pos, code.pos + line.length, m[0] + lang)
    }
    // the cursor inside, ready to write
    function insertCode() {
        const from = lineStart(area.cursorPosition)
        insertBlock("\n```\n\n```\n")
        const at = area.text.indexOf("```\n\n```", from)
        if (at >= 0) area.cursorPosition = at + 4
    }
    function insertDiagram() { insertBlock("\n```mermaid\nflowchart LR\n  A[" + app.t.step.replace("%1", 1) + "] --> B[" + app.t.step.replace("%1", 2) + "]\n```\n") }

    // ---- the menu of the right button: corrections, copy and paste, the link to the line ---------------------------
    property var misspelt: ({})
    property var linkHere: null
    function correct(words) { replaceRange(misspelt.start, misspelt.end, words); area.cursorPosition = misspelt.start + words.length; area.forceActiveFocus() }
    function copy(cut) {
        const from = area.selectionStart, to = area.selectionEnd
        if (from === to) return
        notes.copyPiece(key, area.text.slice(from, to))
        if (cut && !readOnly) { replaceRange(from, to, ""); area.cursorPosition = from }
    }
    function paste(plain) {
        if (readOnly) return
        const piece = plain ? "" : notes.pastePiece(key)
        if (piece) { const from = area.selectionStart; replaceRange(from, area.selectionEnd, piece); area.cursorPosition = from + piece.length; return }
        const link = plain ? "" : notes.pasteLinks(key)
        if (link) {
            if (area.selectionStart !== area.selectionEnd) area.remove(area.selectionStart, area.selectionEnd)
            insertLinkAt(area.cursorPosition, link)
            return
        }
        const md = plain ? "" : notes.pasteImage(key)
        if (md) { insertAtCursor(md); return }
        // a page, a mail, a document: their titles, bold, lists and links come as Markdown
        const rich = plain ? "" : notes.pasteRich()
        if (!rich) { area.paste(); return }
        const at = area.selectionStart
        replaceRange(at, area.selectionEnd, rich)
        area.cursorPosition = Math.min(area.length, at + rich.length)
    }
    function copyLine() { const said = desk.lineAt(area.text, area.cursorPosition).text; flush(); if (said) notes.copyLine(key, said) }

    function continueList(event) {
        const at = area.cursorPosition
        const line = area.text.slice(lineStart(at), at)
        const m = line.match(listMark)
        if (!m || area.selectionStart !== area.selectionEnd) {
            event.accepted = false
            return
        }
        const indent = m[1], mark = m[2], rest = lineAt(at).slice(indent.length + mark.length)
        if (rest.trim() === "" && line.length === indent.length + mark.length) {
            // Return on an empty item ends the list
            replaceRange(lineStart(at), lineEnd(at), indent.length >= 2 ? indent.slice(2) + mark : "")
            event.accepted = true
            return
        }
        let next = mark
        if (/\[[ xX]\]/.test(mark)) next = mark.replace(/\[[xX]\]/, "[ ]")
        else if (m[3]) next = (parseInt(m[3]) + 1) + m[4] + " "
        area.insert(at, "\n" + indent + next)
        event.accepted = true
    }
    function indentList(back) {
        const line = lineAt(area.cursorPosition)
        if (!listMark.test(line))
            return false
        mapLines(l => back ? l.replace(/^ {1,2}|^\t/, "") : "  " + l)
        return true
    }

    // ---- the page ------------------------------------------------------------------------------------------
    Column {
        id: column
        width: flick.width - flick.asideWidth
        Loader { width: parent.width; sourceComponent: flick.header; active: flick.header !== null }

        TextArea {
            id: area
            readonly property real side: Math.max(28, (width - flick.maxWidth) / 2)
            property int layoutTick: 0
            width: parent.width
            leftPadding: side; rightPadding: side
            topPadding: 6; bottomPadding: 28
            readOnly: flick.readOnly
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText
            selectByMouse: true
            persistentSelection: true
            color: flick.c.body
            selectionColor: flick.c.tint
            selectedTextColor: flick.c.text
            placeholderText: flick.readOnly ? "" : app.t.placeholder
            placeholderTextColor: flick.c.faint
            font.family: flick.family
            font.pixelSize: flick.textSize
            background: Item {
                Paper { anchors.fill: parent; note: flick }
                // the frame of a callout (::: info … :::)
                Repeater {
                    model: flick.helper ? flick.helper.frames : []
                    delegate: Rectangle {
                        required property var modelData
                        readonly property rect at: { area.layoutTick; return area.positionToRectangle(Math.min(modelData.pos, area.length)) }
                        readonly property rect to: { area.layoutTick; return area.positionToRectangle(Math.min(modelData.end, area.length)) }
                        x: area.leftPadding - 14; width: area.width - area.leftPadding - area.rightPadding + 28
                        y: at.y - 5; height: to.y + to.height - at.y + 10
                        radius: 8
                        color: flick.c[modelData.tint] || (theme.dark ? Palette.dark : Palette.light).tints[modelData.tint]
                    }
                }
                Rectangle {
                    readonly property rect at: { area.layoutTick; return area.positionToRectangle(Math.max(0, Math.min(flick.pointed, area.length))) }
                    readonly property rect to: { area.layoutTick; return area.positionToRectangle(flick.pointed < 0 ? 0 : Math.min(area.length, flick.lineEnd(flick.pointed))) }
                    visible: flick.pointed >= 0
                    x: area.leftPadding - 6; width: area.width - area.leftPadding - area.rightPadding + 12
                    y: at.y - 1; height: to.y + to.height - at.y + 2
                    radius: 5
                    color: flick.c.saffronTint
                }
            }
            HoverHandler { id: hover; enabled: flick.asideWidth > 0 }
            Component.onCompleted: if (flick.helper) { flick.helper.attach(area.textDocument, flick.textSize); flick.helper.setRule(flick.rule) }
            onTextChanged: {
                // only its look changed (a mark hidden, a row made higher): nothing to save
                if (!flick.loading && !flick.readOnly && (flick.dirty || flick.raw() !== flick.before)) {
                    flick.dirty = true
                    saveTimer.restart()
                }
                if (flick.findText) findTimer.restart()
            }
            Timer { id: findTimer; interval: 150; onTriggered: flick.refind(false) }
            onCursorRectangleChanged: if (activeFocus) flick.ensureVisible(cursorRectangle)
            onCursorPositionChanged: { if (flick.helper && activeFocus) flick.helper.setCursor(cursorPosition); if (activeFocus) Qt.callLater(area.settleCursor); Qt.callLater(flick.updateChoices) }
            onActiveFocusChanged: {
                if (flick.helper) flick.helper.setCursor(activeFocus ? cursorPosition : -1)
                if (activeFocus) Qt.callLater(area.settleCursor)
            }
            // the text has the keyboard: no cell is being written in, unless the cursor is in a table
            function settleCursor() {
                if (!area.activeFocus) return
                if (flick.tableAt(cursorPosition) >= 0 && selectionStart === selectionEnd && !flick.readOnly) flick.enterTable()
                else { flick.byArrow = false; if (flick.editTable >= 0) flick.closeCell() }
            }
            onContentHeightChanged: layoutTick++
            onWidthChanged: layoutTick++
            Connections {
                target: flick
                function onTextSizeChanged() { if (flick.helper) flick.helper.setSize(flick.textSize); area.layoutTick++ }
                function onRuleChanged() { if (flick.helper) flick.helper.setRule(flick.rule); Qt.callLater(() => area.layoutTick++) }
                function onFamilyChanged() { if (flick.helper) flick.helper.setFamily(flick.family); Qt.callLater(() => area.layoutTick++) }
            }
            Connections {
                target: flick.helper
                function onTablesChanged() { Qt.callLater(() => area.layoutTick++) }
                function onMarksChanged() { Qt.callLater(() => area.layoutTick++) }
            }

            function handleReturn(event) {
                if (flick.choices.length) { flick.takeChoice(flick.choicePick); event.accepted = true; return }
                if (!flick.readOnly && !(event.modifiers & Qt.ShiftModifier) && flick.inTable()) { event.accepted = flick.tableReturn(); return }
                flick.continueList(event)
                if (event.accepted) flick.renumberAt(area.cursorPosition)
            }
            Keys.onReturnPressed: event => handleReturn(event)
            Keys.onEnterPressed: event => handleReturn(event)
            Keys.onTabPressed: event => {
                if (flick.choices.length) { flick.takeChoice(flick.choicePick); event.accepted = true; return }
                if (flick.readOnly) { event.accepted = false; return }
                if (flick.tableTab(false)) { event.accepted = true; return }
                event.accepted = flick.indentList(false) || (area.insert(area.cursorPosition, "\t"), true)
                flick.renumberAt(area.cursorPosition)
            }
            Keys.onBacktabPressed: event => {
                if (flick.readOnly) { event.accepted = false; return }
                if (flick.tableTab(true)) { event.accepted = true; return }
                event.accepted = flick.indentList(true)
                flick.renumberAt(area.cursorPosition)
            }
            Keys.onUpPressed: event => {
                if (flick.choices.length) { flick.choicePick = (flick.choicePick + flick.choices.length - 1) % flick.choices.length; event.accepted = true }
                else if ((event.modifiers & Qt.AltModifier) && !flick.readOnly) { flick.moveLines(false); event.accepted = true }
                else { flick.byArrow = true; event.accepted = false }
            }
            Keys.onDownPressed: event => {
                if (flick.choices.length) { flick.choicePick = (flick.choicePick + 1) % flick.choices.length; event.accepted = true }
                else if ((event.modifiers & Qt.AltModifier) && !flick.readOnly) { flick.moveLines(true); event.accepted = true }
                else { flick.byArrow = true; event.accepted = false }
            }
            Keys.onEscapePressed: event => {
                if (flick.choices.length) { flick.choiceOff = flick.choiceFrom; flick.closeChoices(); event.accepted = true }
                else if (flick.escaped && flick.escaped()) event.accepted = true
                else event.accepted = false
            }
            // the editor's own keys go before the shortcuts of the window around it (Plume: Ctrl+K is its palette)
            Keys.onShortcutOverride: event => {
                if (flick.readOnly) return
                if (event.key === Qt.Key_Escape && flick.held) { event.accepted = true; return }
                const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
                if (ctrl && [Qt.Key_B, Qt.Key_I, Qt.Key_K, Qt.Key_U].indexOf(event.key) >= 0) event.accepted = true
                else if (ctrl && shift && [Qt.Key_X, Qt.Key_L, Qt.Key_T, Qt.Key_H, Qt.Key_7, Qt.Key_8, Qt.Key_V].indexOf(event.key) >= 0) event.accepted = true
                else if ((event.modifiers & Qt.AltModifier) && (event.key === Qt.Key_Up || event.key === Qt.Key_Down)) event.accepted = true
            }
            Keys.onPressed: event => {
                const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
                // next to a table, a line of words is never glued to its last or first row
                if (!flick.readOnly && selectionStart === selectionEnd && (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete)) {
                    const at = cursorPosition, back = event.key === Qt.Key_Backspace
                    const table = back ? (at > 0 && area.text[at - 1] === "\n" ? flick.tableAt(at - 1) : -1) : (area.text[at] === "\n" ? flick.tableAt(at + 1) : -1)
                    if (table >= 0 && flick.lineAt(at).trim() !== "") {
                        const t = flick.tables[table]
                        flick.editCell(table, back ? t.rows.length - 1 : 0, back ? t.cols - 1 : 0, back)
                        event.accepted = true
                        return
                    }
                }
                if (event.key === Qt.Key_Menu || event.key === Qt.Key_F10 && shift) {
                    flick.openMenu(area.cursorPosition, area.cursorRectangle.x, area.cursorRectangle.y + area.cursorRectangle.height)
                    event.accepted = true
                    return
                }
                if ((event.matches(StandardKey.Copy) || event.matches(StandardKey.Cut)) && area.selectedText) { flick.copy(event.matches(StandardKey.Cut)); event.accepted = true; return }
                if (event.matches(StandardKey.Paste) && !flick.readOnly) { flick.paste(false); event.accepted = true; return }
                if (!ctrl || flick.readOnly) return
                if (shift && event.key === Qt.Key_V) { flick.paste(true); event.accepted = true; return }
                if (event.key === Qt.Key_B && !shift) { flick.wrap("**"); event.accepted = true }
                else if (event.key === Qt.Key_U && !shift) { flick.wrap("__"); event.accepted = true }
                else if (event.key === Qt.Key_I) { flick.wrap("*"); event.accepted = true }
                else if (shift && event.key === Qt.Key_K) { flick.linkRequested(); event.accepted = true }
                else if (event.key === Qt.Key_K) { flick.insertLink(); event.accepted = true }
                else if (shift && event.key === Qt.Key_X) { flick.wrap("~~"); event.accepted = true }
                else if (shift && event.key === Qt.Key_L) { flick.toggleChecklist(); event.accepted = true }
                else if (shift && event.key === Qt.Key_T) { flick.setBlock("title"); event.accepted = true }
                else if (shift && event.key === Qt.Key_H) { flick.setBlock("heading"); event.accepted = true }
                else if (shift && event.key === Qt.Key_B) { flick.setBlock("body"); event.accepted = true }
                else if (shift && event.key === Qt.Key_7) { flick.setBlock("number"); event.accepted = true }
                else if (shift && event.key === Qt.Key_8) { flick.setBlock("bullet"); event.accepted = true }
            }

            // links open with Ctrl+click (a plain click places the cursor, as in any editor); a link to a mail,
            // a note or a task (a chip) opens with a plain click too, like on macOS
            TapHandler {
                acceptedModifiers: Qt.ControlModifier
                onTapped: (point) => {
                    const link = flick.linkAt(area.positionAt(point.position.x, point.position.y))
                    if (!link) return
                    if (/^https?:|^mailto:|^orneos:/.test(link.url)) notes.openLink(link.url)
                    else notes.openImage(flick.key, decodeURIComponent(link.url))
                }
            }
            // our own menu (the style's one knows nothing of the pictures, the links and the spelling)
            ContextMenu.menu: null
            TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => { const at = area.positionAt(point.position.x, point.position.y); if (flick.tableAt(at) < 0) flick.openMenu(at, point.position.x, point.position.y) } }
            Waves { id: waves; field: area; view: flick; offset: column.y + area.y; on: !flick.readOnly && desk.prefs.spell !== false }
            Repeater {
                model: flick.tables.length
                NoteTable { note: flick }
            }
            // a block of code: its language and « Copier », at its top right
            Repeater {
                model: flick.helper ? flick.helper.codes : []
                delegate: CodeBar { note: flick }
            }
            // round boxes over "- [ ] " and dots over "- "
            Repeater {
                model: flick.helper ? flick.helper.marks : []
                delegate: Item {
                    id: mark
                    required property var modelData
                    readonly property rect r: { area.layoutTick; return area.positionToRectangle(modelData.pos) }
                    readonly property bool link: modelData.kind === "link" || modelData.kind === "image"
                    readonly property bool image: modelData.kind === "image"
                    readonly property bool check: modelData.kind !== "bullet" && !link
                    readonly property bool done: modelData.kind === "done"
                    x: r.x + (check ? 0 : 2)
                    y: r.y
                    width: check ? 22 : 12
                    height: r.height
                    Rectangle {
                        visible: mark.check
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(flick.textSize * 1.15); height: width; radius: width / 2
                        color: mark.done ? flick.c.saffron : "transparent"
                        border.width: mark.done ? 0 : 1.5
                        border.color: boxHover.hovered ? flick.c.accent : flick.c.faint
                        Behavior on color { ColorAnimation { duration: 120 } }
                        Icon {
                            anchors.centerIn: parent
                            visible: mark.done
                            name: "check"; size: parent.width * 0.7; color: flick.c.saffronText
                        }
                        HoverHandler { id: boxHover; cursorShape: Qt.PointingHandCursor }
                        TapHandler { onTapped: flick.toggleCheckAt(mark.modelData.pos) }
                    }
                    Rectangle {
                        visible: !mark.check && !mark.link
                        anchors.verticalCenter: parent.verticalCenter
                        width: 6; height: 6; radius: 3
                        color: flick.c.accent
                    }
                    // a box or a dot drags its item (and what is indented under it) to another line of the list
                    DragHandler {
                        id: reorder
                        enabled: !flick.readOnly && !mark.link
                        target: null
                        xAxis.enabled: false
                        cursorShape: Qt.ClosedHandCursor
                        onTranslationChanged: if (active) flick.dragY = mark.r.y + mark.r.height / 2 + translation.y
                        onActiveChanged: if (!active && flick.dragY >= 0) flick.dropItem(mark.modelData.pos, flick.dragY)
                    }
                    // the icon of a linked mail, note or task, in the room its chip keeps
                    Icon {
                        visible: mark.link
                        anchors.verticalCenter: parent.verticalCenter
                        name: mark.modelData.icon || "link"
                        size: Math.round(flick.textSize * 0.85)
                        color: flick.c.tintText
                    }
                    // the chip (icon and title) takes the click above the text (an image's: the picture opens): it opens what it links, with a
                    // hand, and the cursor stays where it was (the note does not switch to editing), as on macOS
                    MouseArea {
                        visible: mark.link
                        readonly property var chip: { area.layoutTick; return mark.link ? flick.linkAt(mark.modelData.pos + (mark.image ? 2 : 1)) : null }
                        readonly property rect end: { area.layoutTick; return chip ? area.positionToRectangle(chip.start + 1 + chip.label.length) : Qt.rect(0, 0, 0, 0) }
                        x: 0; y: 0
                        width: Math.max(mark.width, end.y === mark.r.y ? end.x - mark.r.x : area.width - mark.r.x)
                        height: mark.height
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mark.image ? notes.openAttachment(flick.key, mark.modelData.url) : notes.openLink(mark.modelData.url)
                    }
                }
            }
        }

        Loader { width: parent.width; sourceComponent: flick.footer; active: flick.footer !== null }
    }
    Loader {
        id: beside_
        x: flick.width - flick.asideWidth
        width: flick.asideWidth
        height: Math.max(flick.height, flick.contentHeight)
        visible: flick.asideWidth > 0
        active: flick.aside !== null
        sourceComponent: flick.aside
    }

    // where a dragged item would go
    Rectangle {
        visible: flick.dragY >= 0
        readonly property rect at: area.positionToRectangle(area.positionAt(area.leftPadding + 40, Math.max(0, flick.dragY)))
        x: area.leftPadding - 6; width: area.width - area.leftPadding - area.rightPadding + 12
        y: column.y + area.y + at.y + (flick.dragY > at.y + at.height / 2 ? at.height : 0) - 1
        height: 2; radius: 1
        color: flick.c.accent
    }

    Choices { note: flick }
    // at the right button (or the Menu key)
    function openMenu(at, x, y) {
        misspelt = waves.on ? spell.wordAt(area.textDocument, at) : ({})
        linkHere = linkAt(at)
        if (area.selectionStart === area.selectionEnd || at < area.selectionStart || at > area.selectionEnd) { area.deselect(); area.cursorPosition = at }
        area.forceActiveFocus()
        wordMenu.x = x; wordMenu.y = y
        wordMenu.open()
    }
    OMenu {
        id: wordMenu
        objectName: "wordMenu"
        parent: area
        implicitWidth: 340
        readonly property bool wrong: !!flick.misspelt.word
        readonly property bool chosen: area.selectionStart !== area.selectionEnd
        Repeater {
            model: wordMenu.wrong ? flick.misspelt.suggestions : []
            OMenuItem { required property string modelData; text: modelData; iconName: "check"; onTriggered: flick.correct(modelData) }
        }
        OMenuItem { visible: wordMenu.wrong && !flick.misspelt.suggestions.length; enabled: false; text: app.t.spell_none; iconName: "info" }
        OMenuItem { visible: wordMenu.wrong; text: app.t.spell_add.replace("%1", flick.misspelt.word || ""); iconName: "book"; onTriggered: spell.add(flick.misspelt.word) }
        OMenuItem { visible: wordMenu.wrong; text: app.t.spell_ignore; iconName: "eyeOff"; onTriggered: spell.ignore(flick.misspelt.word) }
        Rectangle { visible: wordMenu.wrong; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: flick.c.hairline }
        OMenuItem { visible: !!flick.linkHere && !/^mention:/.test(flick.linkHere.url); text: app.t.link_open; iconName: "openExternal"; onTriggered: flick.openRef(flick.linkHere.url) }
        OMenuItem { visible: wordMenu.chosen && !flick.readOnly; text: app.t.cut; hint: "Ctrl+X"; iconName: "draft"; onTriggered: flick.copy(true) }
        OMenuItem { visible: wordMenu.chosen; text: app.t.copy; hint: "Ctrl+C"; iconName: "copy"; onTriggered: flick.copy(false) }
        OMenuItem { visible: !flick.readOnly; text: app.t.paste; hint: "Ctrl+V"; iconName: "import"; onTriggered: flick.paste(false) }
        OMenuItem { visible: !flick.readOnly; text: app.t.paste_plain; hint: "Ctrl+Maj+V"; iconName: "import"; onTriggered: flick.paste(true) }
        OMenuItem { text: app.t.select_all; hint: "Ctrl+A"; iconName: "check"; onTriggered: area.selectAll() }
        Rectangle { visible: lineItem.visible; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: flick.c.hairline }
        OMenuItem { id: lineItem; visible: flick.key !== "" && !/^(trash|deleted):/.test(flick.key) && flick.lineAt(area.cursorPosition).trim() !== ""; text: app.t.link_line; iconName: "link"; onTriggered: flick.copyLine() }
    }

    // a click under the text puts the cursor at its end
    TapHandler {
        enabled: !flick.readOnly
        onTapped: point => {
            if (point.position.y > column.implicitHeight - 20 && point.position.x < column.width) {
                area.forceActiveFocus()
                area.cursorPosition = area.length
            }
        }
    }
}
