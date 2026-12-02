// A message whose Markdown holds a table or a rule (richtext.BLOCK): its pieces one under the other, the text as a
// rich text, the table and the rule drawn here. Never a <table> in a TextEdit: its width and its layout answered each
// other forever on Intel Macs (Qt 6.9), Plume froze on opening the conversation (1.14.0). Every size here is known
// before the layout: the columns measured on the cells' plain text (FontMetrics), the text wrapped in a fixed width.
import QtQuick

Item {
    id: root
    property var blocks: []
    property real maxWidth: 600            // the width the message may take: the whole of it, always
    property real fontSize: 14
    property color textColor: "black"
    property color lineColor: "#C9D3EC"
    property color headColor: "#E4E8F0"
    property color selectionColor: "#DCE3F7"
    property color selectedTextColor: "black"
    signal linkActivated(string link)

    implicitWidth: maxWidth
    implicitHeight: column.implicitHeight

    FontMetrics { id: plainMetrics; font.pixelSize: root.fontSize }
    FontMetrics { id: boldMetrics; font.pixelSize: root.fontSize; font.weight: Font.DemiBold }

    Column {
        id: column
        width: root.width
        spacing: 6
        Repeater {
            model: root.blocks
            delegate: Loader {
                required property var modelData
                width: column.width
                height: item ? item.implicitHeight : 0
                sourceComponent: modelData.kind === "table" ? tableBlock : modelData.kind === "rule" ? ruleBlock : textBlock
                property var block: modelData
            }
        }
    }

    Component {
        id: textBlock
        TextEdit {
            // a Component's item sees the context of MarkdownBlocks, not the Loader's: its block from the Loader
            readonly property var block: parent ? parent.block : ({})
            width: parent ? parent.width : 0
            text: block ? block.html || "" : ""
            textFormat: TextEdit.RichText
            readOnly: true
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            font.pixelSize: root.fontSize
            color: root.textColor
            selectionColor: root.selectionColor
            selectedTextColor: root.selectedTextColor
            onLinkActivated: link => root.linkActivated(link)
            HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
        }
    }

    Component {
        id: ruleBlock
        Item {
            implicitHeight: 13
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 1; color: root.lineColor }
        }
    }

    Component {
        id: tableBlock
        Item {
            id: table
            readonly property var block: parent ? parent.block : ({})
            readonly property var rows: block.rows || []
            readonly property var plain: block.plain || []
            readonly property var aligns: block.aligns || []
            readonly property int columns: aligns.length
            readonly property real pad: 8
            // each column: its widest cell, as written (the head in bold); then shrunk together to fit the width
            readonly property var natural: {
                const out = []
                for (let c = 0; c < columns; c++) {
                    let w = 0
                    for (let r = 0; r < plain.length; r++) {
                        const m = r === 0 ? boldMetrics : plainMetrics
                        w = Math.max(w, Math.ceil(m.advanceWidth(String(plain[r][c] || ""))))
                    }
                    out.push(Math.min(w, 420) + 2 * pad + 1)
                }
                return out
            }
            readonly property var widths: {
                const total = natural.reduce((a, b) => a + b, 0) + 1
                const room = Math.max(120, width)
                if (total <= room) return natural
                const scale = (room - 1) / (total - 1)
                return natural.map(w => Math.max(56, Math.floor(w * scale)))
            }
            // where each column begins
            readonly property var offsets: {
                const out = [0]
                for (let i = 0; i < widths.length; i++) out.push(out[i] + widths[i])
                return out
            }
            readonly property real tableWidth: offsets[offsets.length - 1] + 1
            implicitHeight: rowsColumn.height + 1
            // no layout in here: the cells sit at the offsets, a row is as high as its highest text (wrapped in a fixed
            // width), the lines drawn over; nothing written here changes a size read above
            Column {
                id: rowsColumn
                x: 1; y: 1
                Repeater {
                    model: table.rows.length
                    delegate: Item {
                        id: rowItem
                        required property int index
                        readonly property int rowAt: index
                        property var heights: []
                        function setHeight(i, h) { const a = heights.slice(); a[i] = h; heights = a }
                        width: table.tableWidth - 1
                        height: Math.max(0, ...heights) + 2 * table.pad + (rowAt < table.rows.length - 1 ? 1 : 0)
                        Rectangle { visible: rowItem.rowAt === 0; anchors.fill: parent; color: root.headColor }
                        Repeater {
                            model: table.columns
                            delegate: Text {
                                required property int index
                                x: table.offsets[index] + table.pad
                                y: table.pad
                                width: table.widths[index] - 2 * table.pad - 1
                                text: (table.rows[rowItem.rowAt] || [])[index] || ""
                                textFormat: Text.RichText
                                wrapMode: Text.Wrap
                                horizontalAlignment: table.aligns[index] === "right" ? Text.AlignRight
                                                   : table.aligns[index] === "center" ? Text.AlignHCenter : Text.AlignLeft
                                font.pixelSize: root.fontSize - 0.5
                                font.weight: rowItem.rowAt === 0 ? Font.DemiBold : Font.Normal
                                color: root.textColor
                                onImplicitHeightChanged: rowItem.setHeight(index, implicitHeight)
                                Component.onCompleted: rowItem.setHeight(index, implicitHeight)
                                onLinkActivated: link => root.linkActivated(link)
                                HoverHandler { cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor }
                            }
                        }
                        Repeater {          // the lines between the columns
                            model: Math.max(0, table.columns - 1)
                            delegate: Rectangle {
                                required property int index
                                x: table.offsets[index + 1] - 1; width: 1; height: rowItem.height; color: root.lineColor
                            }
                        }
                        Rectangle {        // the line under the row
                            visible: rowItem.rowAt < table.rows.length - 1
                            anchors.bottom: parent.bottom; width: parent.width; height: 1; color: root.lineColor
                        }
                    }
                }
            }
            Rectangle {               // the outer lines
                width: table.tableWidth
                height: rowsColumn.height + 2
                color: "transparent"
                border.width: 1; border.color: root.lineColor
            }
        }
    }
}
