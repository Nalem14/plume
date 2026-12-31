// The settings of a book: its cover, its names, its language and its quotes, how long it is to be, the goal of a day and the days without writing
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

ODialog {
    id: set
    property string of: ""
    property var d: ({})
    property var cover: ({ kind: "water", tint: "klein" })
    property var rest: []
    property string part: ""
    title: books.t.bookSettings
    width: Math.min(620, parent ? parent.width - 48 : 620)
    function start(key) {
        of = key; d = books.settings(key); cover = d.cover; rest = d.rest
        name.text = d.title; sub.text = d.subtitle; author.text = d.author
        kind.currentIndex = Math.max(0, books.choices.kinds.findIndex(k => k.value === d.kind)); lang.currentIndex = Math.max(0, books.choices.languages.findIndex(k => k.value === d.language)); quotes.currentIndex = Math.max(0, books.choices.quotes.findIndex(k => k.value === d.quotes))
        role.select(d.ornis || "read"); part = books.ornis.part(key); aim.text = d.target || ""; goal.text = d.goal || ""
        open()
    }
    function pick(kind, tint) { cover = { kind: kind, tint: tint, raw: kind + " " + tint } }
    function save() {
        close()
        books.setSettings(of, { title: name.text, subtitle: sub.text, author: author.text, kind: books.choices.kinds[kind.currentIndex].value, language: books.choices.languages[lang.currentIndex].value, quotes: books.choices.quotes[quotes.currentIndex].value, target: aim.text, goal: goal.text || 0, rest: rest, cover: cover.raw, ornis: role.currentValue })
    }
    FileDialog { id: picture; nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]; onAccepted: { const ref = books.setPicture(set.of, String(selectedFile)); if (ref) set.cover = { kind: "picture", tint: "klein", raw: ref, image: String(selectedFile) } } }
    RowLayout {
        Layout.fillWidth: true; spacing: 22
        Cover { Layout.alignment: Qt.AlignTop; Layout.bottomMargin: 10; implicitWidth: 104; width: 104; Layout.preferredHeight: 156; book: Object.assign({}, set.cover, { title: name.text || books.t.book, author: author.text }) }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 14
            Flow { Layout.fillWidth: true; spacing: 6; Repeater { model: books.choices.drawn; OButton { required property var modelData; height_: 30; font.pixelSize: 13; kind: set.cover.kind === modelData.value ? "accent" : "secondary"; text: modelData.text; Accessible.checked: set.cover.kind === modelData.value; onClicked: set.pick(modelData.value, set.cover.tint || "klein") } } }
            Row {
                spacing: 10
                Repeater {
                    model: books.choices.tints
                    AbstractButton {
                        id: tint
                        required property var modelData
                        readonly property bool on: set.cover.kind !== "picture" && set.cover.tint === modelData.value
                        width: 30; height: 30; hoverEnabled: true
                        Accessible.name: modelData.text; Accessible.checked: on
                        ToolTip.text: modelData.text; ToolTip.visible: hovered; ToolTip.delay: 450
                        onClicked: set.pick(set.cover.kind === "picture" ? "water" : set.cover.kind, modelData.value)
                        background: Rectangle { anchors.centerIn: parent; width: 30; height: 30; radius: 15; color: "transparent"; border.width: tint.on || tint.visualFocus ? 2 : 0; border.color: tint.visualFocus ? theme.c.saffron : theme.c.action }
                        contentItem: Item { Rectangle { anchors.centerIn: parent; width: 22; height: 22; radius: 11; color: Ink.covers[tint.modelData.value][0]; border.width: 1; border.color: "#66808080" } }
                    }
                }
            }
            OButton { height_: 32; font.pixelSize: 13; iconName: "image"; iconSize: 15; text: books.t.covPicture; onClicked: picture.open() }
        }
    }
    component Named: ColumnLayout { property string text; Layout.fillWidth: true; Layout.preferredWidth: 10; spacing: 5; Say { text: parent.text; size: 13; font.weight: Font.DemiBold; muted: true } }
    GridLayout {
        Layout.fillWidth: true
        columns: set.width > 520 ? 2 : 1; columnSpacing: 16; rowSpacing: 12
        Named { text: books.t.title; OTextField { id: name; Layout.fillWidth: true; placeholderText: books.t.titlePhBook; Accessible.name: books.t.title; maximumLength: 200 } }
        Named { text: books.t.subtitle; OTextField { id: sub; Layout.fillWidth: true; Accessible.name: books.t.subtitle; maximumLength: 200 } }
        Named { text: books.t.author; OTextField { id: author; Layout.fillWidth: true; Accessible.name: books.t.author; maximumLength: 150 } }
        Named { text: books.t.kind; OComboBox { id: kind; Layout.fillWidth: true; model: books.choices.kinds; Accessible.name: books.t.kind } }
    }
    component Line: RowLayout { id: line; property string text; property string sub; default property alias field: slot.data; Layout.fillWidth: true; spacing: 14; Column { Layout.fillWidth: true; Say { width: parent.width; text: line.text; size: 14.5; font.weight: Font.DemiBold; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: line.sub; size: 13; muted: true; wrapMode: Text.WordWrap } } Item { id: slot; implicitWidth: childrenRect.width; implicitHeight: childrenRect.height } }
    Line { text: books.t.writtenIn; sub: books.t.writtenIn_s; OComboBox { id: lang; width: 200; model: books.choices.languages; Accessible.name: books.t.writtenIn } }
    Line { text: books.t.quotes; sub: books.t.quotes_s; OComboBox { id: quotes; width: 200; model: books.choices.quotes; Accessible.name: books.t.quotes } }
    Line { text: books.t.targetWords; sub: books.t.targetWords_s; OTextField { id: aim; width: 110; horizontalAlignment: Text.AlignRight; validator: IntValidator { bottom: 0; top: 5000000 } inputMethodHints: Qt.ImhDigitsOnly; Accessible.name: books.t.targetWords } }
    Line { text: books.t.goalDay; sub: books.t.goalDay_s; OTextField { id: goal; width: 110; horizontalAlignment: Text.AlignRight; validator: IntValidator { bottom: 0; top: 20000 } inputMethodHints: Qt.ImhDigitsOnly; Accessible.name: books.t.goalDay } }
    Line { text: books.t.orRole; sub: books.t.orRole_s; OComboBox { id: role; width: 200; model: ["off", "read", "write"].map(r => ({ value: r, text: books.t["orRole_" + r] })); Accessible.name: books.t.orRole } }
    Say { visible: text !== ""; Layout.fillWidth: true; text: set.part; muted: true; size: 13; wrapMode: Text.WordWrap }
    ColumnLayout {
        Layout.fillWidth: true; spacing: 8
        Say { text: books.t.writingDays; size: 14.5; font.weight: Font.DemiBold }
        Say { Layout.fillWidth: true; text: books.t.writingDays_s; size: 13; muted: true; wrapMode: Text.WordWrap }
        Flow { Layout.fillWidth: true; spacing: 6; Repeater { model: [1, 2, 3, 4, 5, 6, 0]; OButton { required property int modelData; readonly property bool on: set.rest.indexOf(modelData) < 0; height_: 30; font.pixelSize: 13; kind: on ? "accent" : "secondary"; opacity: on ? 1 : 0.6; text: app.t.weekdays.split(",")[(modelData + 6) % 7].slice(0, 3); Accessible.name: app.t.weekdays.split(",")[(modelData + 6) % 7]; Accessible.checked: on; onClicked: set.rest = on ? set.rest.concat([modelData]) : set.rest.filter(d => d !== modelData) } } }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: set.close() }, OButton { kind: "primary"; text: books.t.save; onClicked: set.save() }]
}
