// The line where one types a task. What is understood is lit as it is typed and said in chips below: a click on a chip gives its
// words back to the title. #, @ and / offer the tags, people and lists. Lines pasted become as many tasks.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"
import "look.js" as Look

Item {
    id: cap
    property bool onField: false                  // on the Klein field: a deeper shadow
    property var ctx: null                        // what a task added here starts with (null: what the page says)
    property var keep: []                         // the kinds given back to the title
    property string chosen                        // the list chosen here
    property var read: ({ spans: [], chips: [], dest: null })
    property var offers: null                     // {from, items}
    property alias text: field.text
    property alias field: field
    signal added()
    signal gaveUp()
    implicitHeight: 54 + (chips.visible ? chips.height + 12 : 0)

    function focusLine() { field.forceActiveFocus() }
    function type(words) { field.text = words; field.cursorPosition = words.length; field.forceActiveFocus(); again() }
    function again() {
        if (field.text === "") keep = []
        read = field.text === "" ? { spans: [], chips: [], dest: null } : tasks.read("line", [field.text, keep, ctx, chosen])
    }
    function suggest() {
        const x = field.text ? tasks.read("suggest", [field.text, field.cursorPosition]) : {}
        offers = x && x.items ? x : null
        if (offers) {
            const p = field.positionToRectangle(offers.from)
            win.menus.showItems(offers.items.map(y => ({ label: y.label, icon: y.icon, dot: y.dot, who: y.who, value: y.word })), cap, Qt.point(field.x + p.x, 50), use, "passive")
        } else if (win.menus.passive && win.menus.opened) win.menus.close()
    }
    function use(word) {
        const at = offers ? offers.from : 0, end = field.cursorPosition
        offers = null
        field.text = field.text.slice(0, at) + word + " " + field.text.slice(end).replace(/^\s/, "")
        field.cursorPosition = at + word.length + 1
        field.forceActiveFocus()
        again()
    }
    function add() {
        if (field.text.trim() === "") { field.forceActiveFocus(); return }
        tasks.act("add", [field.text, keep, ctx, chosen])
        field.text = ""; keep = []; again()
        added()
    }

    RectangularShadow { anchors.fill: face; radius: 10; blur: cap.onField ? 30 : 6; offset.y: cap.onField ? 12 : 1; color: cap.onField ? Qt.rgba(0, 0.03, 0.16, 0.45) : theme.c.elev }
    Rectangle {
        id: face
        anchors.fill: parent; radius: 10
        color: theme.c.card
        border.width: cap.onField ? 0 : field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? theme.c.action : theme.c.line
    }
    Icon { x: 16; y: 17; name: "plus"; size: 20; color: theme.c.action }
    Item {
        id: clipper
        x: 48; height: 54
        width: buttons.x - x - 8
        clip: true
        // what is understood, lit behind the words
        Repeater {
            model: cap.read.spans
            Rectangle {
                required property var modelData
                readonly property rect from: { field.text; field.width; field.contentShift; return field.positionToRectangle(modelData[0]) }
                readonly property rect to: { field.text; field.width; field.contentShift; return field.positionToRectangle(modelData[1]) }
                x: from.x - 2; y: 15; width: to.x - from.x + 4; height: 25; radius: 3
                color: theme.dark ? "#5A4413" : "#FDE7B0"
            }
        }
        TextField {
            id: field
            // the text slides when it is longer than the line: the lit words follow
            readonly property real contentShift: cursorRectangle.x
            objectName: "capture"
            anchors.fill: parent
            padding: 0
            verticalAlignment: TextInput.AlignVCenter
            maximumLength: 1000
            font.family: "Schibsted Grotesk"; font.pixelSize: 17
            color: theme.c.text
            placeholderText: cap.width > 560 ? app.words.addPh : app.words.addPhShort
            placeholderTextColor: theme.c.muted
            selectionColor: theme.c.tint; selectedTextColor: theme.c.text
            background: null
            Accessible.name: app.words.newTask
            onTextEdited: { cap.again(); cap.suggest() }
            onActiveFocusChanged: if (!activeFocus) { cap.offers = null; if (win.menus.passive) win.menus.close() }
            Keys.onPressed: event => {
                const menu = win.menus, helped = cap.offers && menu.opened
                if (helped && (event.key === Qt.Key_Down || event.key === Qt.Key_Up)) menu.step(event.key === Qt.Key_Down ? 1 : -1)
                else if (helped && (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Tab) && menu.at >= 0) menu.enter_()
                else if (helped && event.key === Qt.Key_Escape) { cap.offers = null; menu.close() }
                else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) cap.add()
                else if (event.key === Qt.Key_Escape) { if (field.text !== "") { field.text = ""; cap.again() } else cap.gaveUp() }
                else if (event.matches(StandardKey.Paste)) {
                    const many = win.clipboard()
                    if (!/\S\r?\n\s*\S/.test(many)) return
                    tasks.act("paste", [many, cap.ctx])
                } else if (event.matches(StandardKey.Undo) && field.text === "") tasks.act("undo", [])
                else return
                event.accepted = true
            }
        }
    }
    Row {
        id: buttons
        anchors.right: parent.right; anchors.rightMargin: 9
        y: 8; spacing: 2
        IconBtn { visible: ornis.usable; size: 38; iconName: "mic"; iconSize: 19; tip: app.words.dictate; onClicked: tasks.act("askOrnis", ["voice"]) }
        IconBtn { visible: ornis.usable; size: 38; iconName: "ornis"; iconSize: 21; tone: theme.c.action; tip: app.words.addOrnisSub; onClicked: tasks.act("askOrnis", ["text"]) }
        Item { width: 4; height: 1 }
        OButton { kind: "primary"; height_: 38; text: app.words.add; onClicked: cap.add() }
    }
    Flow {
        id: chips
        visible: cap.read.chips.length > 0 || !!cap.read.dest
        x: 48; y: 54; width: parent.width - 60; spacing: 6
        Repeater {
            model: cap.read.chips
            Chip {
                required property var modelData
                iconName: modelData.icon; text: modelData.label; tint: theme.c[modelData.tint === "saffron" ? "famOrganize" : modelData.tint]
                tip: app.words.chipOff
                onClicked: { cap.keep = cap.keep.concat(modelData.kinds); cap.again(); field.forceActiveFocus() }
            }
        }
        Chip {
            id: dest
            visible: !!cap.read.dest
            plain: true
            dot: cap.read.dest ? cap.read.dest.color : ""
            text: cap.read.dest ? cap.read.dest.name : ""
            trail: "chevronDown"
            tip: app.words.inThis
            onClicked: win.menus.show("into", [cap.read.dest.href], dest, null, href => { cap.chosen = href; cap.again(); field.forceActiveFocus() })
        }
    }
}
