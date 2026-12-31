// A table of the note, drawn over its lines of bars (NoteText.qml makes one per table; notes_core/editor.py reads them and
// gives these lines the height of the rows). A click writes in a cell: Tab and Maj+Tab go from cell to cell, Entrée to the
// row below (a new one after the last), Maj+Entrée breaks the line, Échap leaves; right-click or « … »: rows and columns.
// What is typed goes at once into the text of the note, which stays plain Markdown.
import QtQuick
import QtQuick.Controls
import "components"

Item {
    id: table
    required property int index
    property var note                                // the NoteText
    readonly property var c: note.c
    readonly property var area: note.area
    readonly property var t: note.tables[index] || ({ pos: 0, end: 0, cols: 0, rows: [], align: [], natural: [], longest: [] })
    readonly property int count: t.rows.length
    readonly property bool editing: note.editTable === index
    readonly property int pad: 11
    readonly property real room: area.width - area.leftPadding - area.rightPadding
    // as wide as their words, together no wider than the page: the longest columns give way first; many columns scroll
    readonly property var widths: {
        const n = t.cols, natural = t.natural.map(w => Math.max(56, Math.ceil(w) + 2 * pad + 4))
        const least = t.longest.map((w, i) => Math.min(natural[i], Math.max(56, Math.min(Math.ceil(w) + 2 * pad + 4, 220))))
        const all = natural.reduce((a, b) => a + b, 0), min = least.reduce((a, b) => a + b, 0)
        if (all <= room || !n) return natural
        if (min >= room) return least
        const spare = (room - min) / (all - min)
        return natural.map((w, i) => Math.floor(least[i] + (w - least[i]) * spare))
    }
    readonly property real wide: widths.reduce((a, b) => a + b, 0)
    function colLeft(col) { let at = 0; for (let i = 0; i < col; i++) at += widths[i] || 0; return at }
    function rowTop(row) { area.layoutTick; return row < count ? area.positionToRectangle(t.rows[row].pos).y : tableEnd }
    readonly property real tableEnd: { area.layoutTick; if (!count) return 0; const r = area.positionToRectangle(t.rows[count - 1].pos); return r.y + r.height }

    x: area.leftPadding
    y: count ? rowTop(0) : 0
    width: Math.min(room, wide)
    height: Math.max(0, tableEnd - y)
    visible: count > 0

    property var needs: []
    function need(row, height) {
        if (needs[row] === height) return
        needs[row] = height
        Qt.callLater(table.fit)
    }
    function fit() {
        const h = needs.slice(0, count)
        if (h.length === count && !h.some(x => !x)) note.helper.fitTable(index, h)
    }
    onCountChanged: { needs = needs.slice(0, count); Qt.callLater(table.fit) }

    // the sheet of the note behind: nothing of the lines under shows
    Rectangle { anchors.fill: parent; color: table.c.card || table.c.surface; radius: 9 }

    Flickable {
        id: slide
        anchors.fill: parent
        contentWidth: table.wide
        contentHeight: height
        interactive: contentWidth > width + 1
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.horizontal: ScrollBar { policy: slide.interactive ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
        function show(x, w) { if (x < contentX) contentX = x; else if (x + w > contentX + width) contentX = Math.min(contentWidth - width, x + w - width) }

        Repeater {
            model: table.count
            Item {
                id: line
                required property int index
                readonly property var row: table.t.rows[index] || ({ pos: 0, cells: [] })
                readonly property bool head: index === 0
                readonly property bool chosen: area.selectionStart < area.selectionEnd && area.selectionStart <= row.pos && area.selectionEnd > row.pos
                y: table.rowTop(index) - table.y
                width: table.wide
                height: Math.max(0, table.rowTop(index + 1) - table.rowTop(index))
                property var tall: []
                function tell(col, h) { tall[col] = h; table.need(index, Math.max(...tall.slice(0, table.t.cols).map(x => x || 0)) + 16) }

                Rectangle {
                    anchors.fill: parent
                    topLeftRadius: line.head ? 9 : 0; topRightRadius: topLeftRadius
                    bottomLeftRadius: line.index === table.count - 1 ? 9 : 0; bottomRightRadius: bottomLeftRadius
                    color: line.chosen ? table.c.tint : line.head ? table.c.hover : "transparent"
                }
                Rectangle { visible: line.index > 0; width: parent.width; height: 1; color: table.c.hairline }

                Repeater {
                    model: table.t.cols
                    Item {
                        id: cell
                        required property int index
                        readonly property var d: line.row.cells[index] || ({ from: -1, to: -1, text: "", rich: "" })
                        readonly property bool open: table.editing && table.note.editRow === line.index && table.note.editCol === index
                        readonly property int align: ({ center: Text.AlignHCenter, right: Text.AlignRight })[table.t.align[index]] || Text.AlignLeft
                        readonly property int found: {
                            const a = line.row.pos + d.from, b = line.row.pos + d.to, n = table.note
                            if (d.from < 0 || !n.findText) return 0
                            return n.foundAt >= a && n.foundAt < b ? 2 : n.found.some(p => p >= a && p < b) ? 1 : 0
                        }
                        x: table.colLeft(index)
                        width: table.widths[index] || 0
                        height: line.height
                        function tell() { if (table && line) line.tell(index, writer.item ? Math.max(writer.item.contentHeight, table.note.textSize * 1.3) : Math.max(shown.contentHeight, table.note.textSize * 1.3)) }
                        Component.onCompleted: tell()
                        onOpenChanged: { Qt.callLater(cell.tell); if (open) slide.show(x, width) }

                        Rectangle { visible: cell.index > 0; width: 1; height: parent.height; color: table.c.hairline }
                        Rectangle { visible: cell.found > 0; anchors.fill: parent; anchors.margins: 1; color: cell.found === 2 ? table.c.saffron : table.c.saffronTint; opacity: cell.found === 2 ? 0.45 : 1 }
                        Text {
                            id: shown
                            x: table.pad; y: 8
                            width: parent.width - 2 * table.pad
                            visible: !cell.open
                            textFormat: Text.RichText                  // made by tables.rich: escaped, never what someone wrote as HTML
                            text: cell.d.rich
                            wrapMode: Text.Wrap
                            horizontalAlignment: cell.align
                            font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(11, table.note.textSize - 1)
                            font.weight: line.head ? Font.DemiBold : Font.Normal
                            color: line.head ? table.c.text : table.c.body
                            onContentHeightChanged: cell.tell()
                        }
                        MouseArea {
                            id: mouse
                            anchors.fill: parent
                            enabled: !cell.open
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            hoverEnabled: true
                            readonly property string link: containsMouse ? shown.linkAt(mouseX - shown.x, mouseY - shown.y) : ""
                            cursorShape: link ? Qt.PointingHandCursor : table.note.readOnly ? Qt.ArrowCursor : Qt.IBeamCursor
                            onClicked: event => {
                                const url = shown.linkAt(event.x - shown.x, event.y - shown.y)
                                if (event.button === Qt.RightButton) { if (!table.note.readOnly) { table.note.editCell(table.index, line.index, cell.index, true); menu.openAt(cell, event.x, event.y) } }
                                else if (url) table.note.openRef(url)
                                else if (!table.note.readOnly) table.note.editCell(table.index, line.index, cell.index, true)
                            }
                        }
                        Accessible.role: Accessible.Cell
                        Accessible.name: cell.d.text

                        Loader {
                            id: writer
                            active: cell.open
                            anchors.fill: parent
                            sourceComponent: TextArea {
                                id: field
                                property bool taking: false
                                leftPadding: table.pad; rightPadding: table.pad; topPadding: 8; bottomPadding: 8
                                wrapMode: TextEdit.Wrap
                                textFormat: TextEdit.PlainText
                                selectByMouse: true
                                horizontalAlignment: cell.align
                                font.family: "Schibsted Grotesk"; font.pixelSize: Math.max(11, table.note.textSize - 1)
                                font.weight: line.head ? Font.DemiBold : Font.Normal
                                color: table.c.text; selectionColor: table.c.tint; selectedTextColor: table.c.text
                                background: Rectangle { color: "transparent"; radius: 4; border.width: 2; border.color: table.c.accent }
                                onContentHeightChanged: cell.tell()
                                // what the note says (a sync, Ctrl+Z, a mark added from the menu) unless it is what was just typed
                                function take() { if (text !== cell.d.text && table.note.typed(text) !== cell.d.text) { const at = cursorPosition, was = text; taking = true; text = cell.d.text; taking = false; cursorPosition = Math.min(length, table.note.helper.moved(was, text, at)) } }
                                Connections { target: cell; function onDChanged() { if (cell.open) field.take() } }
                                Component.onCompleted: {
                                    taking = true; text = cell.d.text; taking = false
                                    forceActiveFocus()
                                    if (table.note.editAll) selectAll(); else cursorPosition = table.note.editAtEnd ? length : 0
                                    table.note.cellField = field
                                    cell.tell()
                                }
                                Component.onDestruction: if (table.note.cellField === field) table.note.cellField = null
                                onTextChanged: if (!taking) table.note.writeCell(text)
                                onCursorRectangleChanged: if (activeFocus) table.note.ensureVisible(mapToItem(table.area, cursorRectangle))

                                Keys.onTabPressed: event => { table.note.cellStep(1); event.accepted = true }
                                Keys.onBacktabPressed: event => { table.note.cellStep(-1); event.accepted = true }
                                Keys.onReturnPressed: event => { if (event.modifiers & Qt.ShiftModifier) insert(cursorPosition, "\n"); else table.note.cellDown(true); event.accepted = true }
                                Keys.onEnterPressed: event => { if (event.modifiers & Qt.ShiftModifier) insert(cursorPosition, "\n"); else table.note.cellDown(true); event.accepted = true }
                                Keys.onEscapePressed: event => { table.note.leaveTable(true); event.accepted = true }
                                Keys.onUpPressed: event => {
                                    event.accepted = !(event.modifiers & Qt.ShiftModifier) && cursorRectangle.y <= positionToRectangle(0).y + 1
                                    if (event.accepted) table.note.cellUp()
                                }
                                Keys.onDownPressed: event => {
                                    event.accepted = !(event.modifiers & Qt.ShiftModifier) && cursorRectangle.y >= positionToRectangle(length).y - 1
                                    if (event.accepted) table.note.cellDown(false)
                                }
                                Keys.onLeftPressed: event => { event.accepted = !event.modifiers && cursorPosition === 0 && selectionStart === selectionEnd; if (event.accepted) table.note.cellStep(-1, true) }
                                Keys.onRightPressed: event => { event.accepted = !event.modifiers && cursorPosition === length && selectionStart === selectionEnd; if (event.accepted) table.note.cellStep(1, true) }
                                Keys.onShortcutOverride: event => {
                                    const ctrl = event.modifiers & Qt.ControlModifier
                                    if (ctrl && [Qt.Key_B, Qt.Key_I, Qt.Key_K, Qt.Key_Z, Qt.Key_Y].indexOf(event.key) >= 0 || (ctrl && (event.modifiers & Qt.ShiftModifier) && event.key === Qt.Key_X)) event.accepted = true
                                }
                                Keys.onPressed: event => {
                                    const ctrl = event.modifiers & Qt.ControlModifier, shift = event.modifiers & Qt.ShiftModifier
                                    // the note's own steps, so that Ctrl+Z goes on past this cell
                                    if (event.matches(StandardKey.Undo)) { table.area.undo(); event.accepted = true }
                                    else if (event.matches(StandardKey.Redo)) { table.area.redo(); event.accepted = true }
                                    else if (!ctrl) return
                                    else if (event.key === Qt.Key_B) { table.note.wrap("**"); event.accepted = true }
                                    else if (event.key === Qt.Key_I) { table.note.wrap("*"); event.accepted = true }
                                    else if (event.key === Qt.Key_K && !shift) { table.note.insertLink(); event.accepted = true }
                                    else if (shift && event.key === Qt.Key_X) { table.note.wrap("~~"); event.accepted = true }
                                }
                                ContextMenu.menu: null
                                TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => menu.openAt(cell, point.position.x, point.position.y, wrong.on ? spell.wordAt(field.textDocument, field.positionAt(point.position.x, point.position.y)) : null) }
                                property int layoutTick: 0
                                Waves { id: wrong; field: field; on: desk.prefs.spell !== false }
                            }
                        }
                    }
                }
            }
        }
    }
    Rectangle { anchors.fill: parent; radius: 9; color: "transparent"; border.width: 1; border.color: table.c.line || table.c.hairline }

    HoverHandler { id: over }
    OButton {
        id: more
        visible: !table.note.readOnly && (over.hovered || hovered || table.editing || menu.opened)
        x: Math.min(table.width + 4, table.area.width - table.x - width - 2)
        y: 2
        kind: "quiet"; implicitWidth: 28; height_: 28
        iconName: "more"; tip: app.t.table
        onClicked: { if (!table.editing) table.note.editCell(table.index, table.count - 1, 0, true); menu.openAt(more, 0, height + 4) }
    }
    OMenu {
        id: menu
        implicitWidth: 280
        property var wrong: ({})                     // the misspelt word under the pointer
        function openAt(item, px, py, word) { wrong = word || ({}); const p = item.mapToItem(table, px, py); x = p.x; y = p.y; open() }
        Repeater {
            model: menu.wrong.word ? menu.wrong.suggestions : []
            OMenuItem {
                required property string modelData
                text: modelData; iconName: "check"
                onTriggered: { const f = table.note.cellField; if (f) { f.remove(menu.wrong.start, menu.wrong.end); f.insert(menu.wrong.start, modelData); f.forceActiveFocus() } }
            }
        }
        OMenuItem { visible: !!menu.wrong.word; text: app.t.spell_add.replace("%1", menu.wrong.word || ""); iconName: "book"; onTriggered: spell.add(menu.wrong.word) }
        OMenuItem { visible: !!menu.wrong.word; text: app.t.spell_ignore; iconName: "eyeOff"; onTriggered: spell.ignore(menu.wrong.word) }
        Rectangle { visible: !!menu.wrong.word; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: table.c.hairline }
        OMenuItem { text: app.t.table_row_above; iconName: "plus"; enabled: table.note.editRow > 0; onTriggered: table.note.tableEdit("rowAbove") }
        OMenuItem { text: app.t.table_add_row; iconName: "plus"; onTriggered: table.note.tableEdit("row") }
        OMenuItem { text: app.t.table_col_before; iconName: "plus"; onTriggered: table.note.tableEdit("columnBefore") }
        OMenuItem { text: app.t.table_add_column; iconName: "plus"; onTriggered: table.note.tableEdit("column") }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: table.c.hairline }
        Repeater {
            model: ["left", "center", "right"]
            OMenuItem { required property string modelData; text: app.t["table_" + modelData]; iconName: (table.t.align[table.note.editCol] || "left") === modelData ? "check" : "format"; onTriggered: table.note.tableEdit(modelData) }
        }
        OMenuItem { text: app.t.table_sort_up; iconName: "sort"; enabled: table.t.rows.length > 2; onTriggered: table.note.tableEdit("sortUp") }
        OMenuItem { text: app.t.table_sort_down; iconName: "sort"; enabled: table.t.rows.length > 2; onTriggered: table.note.tableEdit("sortDown") }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: table.c.hairline }
        OMenuItem { text: app.t.table_delete_row; iconName: "trash"; enabled: table.note.editRow > 0; onTriggered: table.note.tableEdit("deleteRow") }
        OMenuItem { text: app.t.table_delete_column; iconName: "trash"; enabled: table.t.cols > 1; onTriggered: table.note.tableEdit("deleteColumn") }
        OMenuItem { text: app.t.table_delete; iconName: "trash"; danger: true; onTriggered: table.note.tableEdit("deleteTable") }
    }
}
