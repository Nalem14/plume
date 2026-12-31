// Who knows what, since which scene: a line per secret, a column for the reader and for each character
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Column {
    id: secrets
    property var d: ({ people: [], rows: [], odd: [] })
    spacing: 14
    function read() { if (books.key) d = books.secrets() }
    function add() { book.ask(books.t.newSecret, "", books.t.secretPh, v => books.newCard("secret", v)) }
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { secrets.read() } }
    Choose { id: chooser }
    RowLayout {
        width: parent.width; spacing: 12
        Column { Layout.fillWidth: true; spacing: 4; Say { width: parent.width; text: books.t.whoKnowsTitle; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: books.t.whoKnowsHow; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
        OButton { visible: !world.ro; Layout.alignment: Qt.AlignTop; kind: "primary"; iconName: "plus"; iconSize: 15; text: books.t.newSecret; onClicked: secrets.add() }
    }
    Panel { visible: !secrets.d.rows.length; width: parent.width; title: books.t.secretsNone; Say { width: parent.width; text: books.t.secretsNone_s; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
    Surface {
        visible: secrets.d.rows.length > 0
        width: parent.width; height: 44 + rows.height + 8
        readonly property real name: Math.min(260, width * 0.34)
        id: frame
        Flickable {
            id: wide
            anchors.fill: parent; anchors.leftMargin: frame.name
            readonly property int n: secrets.d.people.length + 1
            readonly property real cell: Math.max(96, width / n)
            contentWidth: cell * n; contentHeight: height
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
            Repeater { model: [{ name: books.t.theReader }].concat(secrets.d.people); Say { required property var modelData; required property int index; x: index * wide.cell; width: wide.cell - 8; y: 14; text: modelData.name; size: 13; font.weight: Font.DemiBold; muted: true; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter } }
            Column {
                id: rows
                y: 44; width: wide.contentWidth
                Repeater {
                    model: secrets.d.rows
                    Item {
                        id: line
                        required property var modelData
                        width: parent.width; height: 46
                        Rectangle { width: parent.width; height: 1; color: theme.c.line }
                        Repeater {
                            model: line.modelData.cells
                            AbstractButton {
                                id: cell
                                required property var modelData
                                required property int index
                                x: index * wide.cell + 4; y: 9; width: wide.cell - 8; height: 28
                                enabled: !world.ro; hoverEnabled: true
                                Accessible.name: modelData.name + ", " + line.modelData.name + ", " + modelData.text
                                onClicked: secrets.since(cell, line.modelData.key, modelData)
                                background: Rectangle { radius: 6; color: cell.modelData.at ? cell.modelData.bad ? theme.c.dangerTint : Ink.tint(theme, cell.modelData.color) : cell.hovered ? theme.c.hover : "transparent"; border.width: cell.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                                contentItem: Say { text: cell.modelData.text; size: 12.5; mono: !!cell.modelData.at; muted: !cell.modelData.at; color: cell.modelData.at ? cell.modelData.bad ? theme.c.danger : Ink.ink(theme, cell.modelData.color) : theme.c.muted; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
                            }
                        }
                    }
                }
            }
        }
        Column {
            y: 44; width: frame.name
            Repeater { model: secrets.d.rows; AbstractButton { id: name; required property var modelData; width: frame.name; height: 46; enabled: !world.ro; hoverEnabled: true; Accessible.name: modelData.name; onClicked: chooser.show(name, [{ icon: "edit", text: books.t.rename, run: () => book.ask(books.t.secret, name.modelData.name, books.t.secretPh, v => books.setFiche(name.modelData.key, "name", v)) }, { icon: "trash", text: books.t.cardDelete, danger: true, run: () => books.dropCard(name.modelData.key) }]); background: Item { Rectangle { width: parent.width; height: 1; color: theme.c.line } Rectangle { visible: name.visualFocus; anchors.fill: parent; anchors.margins: 3; radius: 6; color: "transparent"; border.width: 2; border.color: theme.c.saffron } } contentItem: Say { leftPadding: 16; rightPadding: 8; text: name.modelData.name; size: 14; font.weight: Font.DemiBold; font.underline: name.hovered; wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter } } }
        }
    }
    Panel { visible: secrets.d.odd.length > 0; width: parent.width; title: books.t.toCheck; Repeater { model: secrets.d.odd; Row { id: odd; required property string modelData; width: parent.width; spacing: 10; Icon { name: "info"; size: 17; color: theme.c.danger } Say { width: parent.width - 30; text: odd.modelData; size: 14; wrapMode: Text.WordWrap } } } }
    // since which scene
    function since(item, secret, cell) {
        let chapter = 0
        const rows = [{ text: books.t.fromStart, checked: cell.at === "start", run: () => books.learn(secret, cell.who, "start") }]
        if (cell.at) rows.push({ text: books.t.doesNotKnow, run: () => books.learn(secret, cell.who, "") })
        rows.push({ line: true })
        for (const s of books.scenes()) { if (s.chapter !== chapter) { chapter = s.chapter; rows.push({ head: books.say("chapterN", { n: chapter }) }) } rows.push({ text: s.text, checked: s.key === cell.at, run: () => books.learn(secret, cell.who, s.key) }) }
        chooser.show(item, rows)
    }
}
