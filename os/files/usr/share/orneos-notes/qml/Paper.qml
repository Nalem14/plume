// The lines of a ruled note (lined, squared, Séyès), under its text: as the web draws them, one line of text a line of paper.
// The title keeps its room, and the paper starts again under each table. Only what is on screen is made.
import QtQuick
import "palette.js" as Palette

Item {
    id: sheet
    required property var note                       // the NoteText
    readonly property var area: note.area
    readonly property string kind: note.paper
    readonly property int step: note.rule
    readonly property var p: theme.dark ? Palette.dark : Palette.light
    // the stretches of text between the tables: [{from, to}]
    readonly property var parts: {
        area.layoutTick; note.tables
        if (step <= 0 || kind === "plain") return []
        const at = pos => area.positionToRectangle(Math.min(pos, area.length)).y, out = []
        const first = area.text.indexOf("\n", note.bodyStart())
        let from = first < 0 ? area.height : at(first + 1)
        for (const t of note.tables) {
            const top = at(t.pos)
            if (top > from) out.push({ from: from, to: top })
            from = t.end >= area.length ? area.height : at(t.end + 1)
        }
        out.push({ from: from, to: Math.max(area.height, note.height - area.y) })
        return out
    }
    Repeater {
        model: sheet.parts
        Item {
            id: part
            required property var modelData
            readonly property int fine: sheet.kind === "seyes" ? 4 : sheet.kind === "grid" ? 2 : 1       // rules in one line of text
            readonly property real gap: sheet.step / fine
            readonly property int first: Math.max(0, Math.floor((sheet.note.contentY - sheet.area.y - modelData.from) / sheet.step)) * fine
            x: sheet.area.leftPadding - 6
            y: modelData.from
            width: sheet.area.width - sheet.area.leftPadding - sheet.area.rightPadding + 12
            height: modelData.to - modelData.from
            clip: true
            Repeater {
                model: Math.min(Math.ceil(sheet.note.height / part.gap) + 2 * part.fine, Math.ceil(part.height / part.gap) + 1)
                Rectangle {
                    required property int index
                    readonly property int line: index + part.first
                    y: Math.round((line + 1) * part.gap) - 1
                    width: part.width; height: 1
                    color: sheet.kind !== "seyes" || (line + 1) % 4 === 0 ? sheet.p.rule : sheet.p.rule2
                }
            }
            Repeater {
                model: sheet.kind === "lines" ? 0 : Math.ceil(part.width / (sheet.kind === "grid" ? part.gap : sheet.step))
                Rectangle {
                    required property int index
                    x: (index + 1) * (sheet.kind === "grid" ? part.gap : sheet.step) - 1
                    width: 1; height: part.height
                    color: sheet.p.rule
                }
            }
        }
    }
}
