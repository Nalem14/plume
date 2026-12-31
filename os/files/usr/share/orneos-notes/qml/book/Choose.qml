// A menu made of rows: [{text, sub, icon, dot, checked, danger, head, line (a separator), off, run, menu (rows of a second level)}], with a field that filters them when asked.
import QtQuick
import QtQuick.Controls
import "../components"
import "ink.js" as Ink

OMenu {
    id: menu
    property var rows: []
    property var filter: null                        // {placeholder, fn(words) → rows}
    property string words: ""
    implicitWidth: 300
    maxListHeight: 420
    readonly property var shown: filter ? filter.fn(words) : rows
    // under what opened it, or at a point of it
    function show(item, list, at) {
        filter = null; words = ""
        rows = list.filter(r => r)
        at_(item, at)
    }
    function ask(item, placeholder, fn, at) { rows = []; words = ""; filter = { placeholder: placeholder, fn: fn }; field.text = ""; at_(item, at); Qt.callLater(() => field.forceActiveFocus()) }
    function at_(item, at) { parent = item; x = at ? at.x : 0; if (at && at.above) y = Qt.binding(() => -menu.height - 6); else y = at ? at.y : item.height + 4; open() }
    function run(row) {
        if (row.menu) { const list = row.menu(); Qt.callLater(() => { menu.rows = list.filter(r => r); menu.open() }); return }
        if (row.run) Qt.callLater(row.run)
    }
    OTextField {
        id: field
        visible: menu.filter !== null
        width: parent ? parent.width : 0
        implicitHeight: 36
        placeholderText: menu.filter ? menu.filter.placeholder : ""
        Accessible.name: placeholderText
        onTextChanged: menu.words = text
        Keys.onReturnPressed: { const r = menu.shown.find(x => x.run && !x.off); if (r) { menu.done(); menu.run(r) } }
        Keys.onDownPressed: menu.step(1)
        Keys.onEscapePressed: menu.close()
    }
    Item { visible: field.visible; width: 1; height: visible ? 4 : 0 }
    Repeater {
        model: menu.shown
        OMenuItem {
            id: one
            required property var modelData
            readonly property bool said: !!(modelData.head || modelData.line)
            height: modelData.head ? 30 : modelData.line ? 9 : modelData.sub ? 50 : 36
            enabled: !said && !modelData.off
            opacity: enabled || said ? 1 : 0.45
            text: said ? "" : modelData.text || ""
            iconName: said ? "" : modelData.icon || (modelData.checked ? "check" : "")
            dot: modelData.dot ? String(Ink.ink(theme, modelData.dot)) : ""
            danger: !!modelData.danger
            hint: modelData.hint || ""
            Accessible.ignored: !!modelData.line
            Accessible.name: modelData.head || modelData.text || ""
            Accessible.description: modelData.sub || ""
            bottomPadding: modelData.sub ? 20 : 0
            onTriggered: menu.run(modelData)
            Icon { visible: !!one.modelData.menu; name: "chevronRight"; size: 13; color: theme.c.muted; anchors.right: parent.right; anchors.rightMargin: 10; anchors.verticalCenter: parent.verticalCenter }
            Say { visible: !!one.modelData.head; text: one.modelData.head || ""; muted: true; size: 12; font.weight: Font.Bold; x: 10; y: 9; width: parent.width - 20; elide: Text.ElideRight }
            Rectangle { visible: !!one.modelData.line; anchors.centerIn: parent; width: parent.width; height: 1; color: theme.c.hairline }
            Say { visible: !!one.modelData.sub; text: one.modelData.sub || ""; muted: true; size: 12; x: 10 + (one.iconName || one.dot ? 28 : 0); y: 27; width: parent.width - x - 10; elide: Text.ElideRight }
        }
    }
}
