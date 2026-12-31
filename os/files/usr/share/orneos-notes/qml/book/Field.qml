// A field of a card: its name above, what one writes below, without a frame until one is in it. Written a moment after it is typed, and when one leaves it.
import QtQuick
import QtQuick.Controls

FocusScope {
    id: field
    property string label: ""
    property string value: ""
    property string hint: ""
    property bool line: false                        // one line only
    property bool readOnly: false
    property bool compact: false                     // in a grid: no name above
    property real size: 15
    property int weight: Font.Normal
    property bool serif: false
    property int least: 1                            // lines shown when it is empty
    property alias text: area.text
    property alias area: area
    signal changed(string value)
    signal stepped(int by)                           // Entrée, Alt+↑ ↓ : the one above or below
    activeFocusOnTab: true
    implicitWidth: 200
    implicitHeight: name.height + area.height
    property bool typing: false
    onValueChanged: if (!area.activeFocus || !typing) set()
    Component.onCompleted: set()
    function set() { quiet = true; area.text = value; quiet = false; typing = false }
    property bool quiet: false
    function put() { later.stop(); if (typing) { typing = false; if (area.text.trim() !== value.trim()) field.changed(line ? area.text.replace(/\s+/g, " ") : area.text) } }
    Timer { id: later; interval: 800; onTriggered: field.put() }
    Connections { target: books; function onFlush() { field.put() } }
    Component.onDestruction: put()
    Say { id: name; visible: field.label !== "" && !field.compact; height: visible ? 20 : 0; width: parent.width; text: field.label; size: 13; font.weight: Font.DemiBold; muted: true; elide: Text.ElideRight }
    TextArea {
        id: area
        y: name.height
        width: parent.width
        focus: true
        height: Math.max(field.least * font.pixelSize * 1.45 + 10, implicitHeight)
        readOnly: field.readOnly
        placeholderText: field.readOnly ? "" : field.hint
        placeholderTextColor: theme.c.muted
        Accessible.name: field.label || field.hint
        wrapMode: field.line ? TextEdit.NoWrap : TextEdit.Wrap
        textFormat: TextEdit.PlainText
        selectByMouse: true
        font.family: field.serif ? "Literata" : "Schibsted Grotesk"; font.pixelSize: Math.round(field.size); font.weight: field.weight
        color: theme.c.text
        selectionColor: theme.c.tint; selectedTextColor: theme.c.text
        leftPadding: 8; rightPadding: 8; topPadding: 5; bottomPadding: 5
        x: -8; Component.onCompleted: width = Qt.binding(() => field.width + 16)
        clip: field.line
        background: Rectangle { radius: 6; color: area.activeFocus && !field.readOnly ? theme.c.field : hover.hovered && !field.readOnly ? Qt.alpha(theme.c.hover, 0.6) : "transparent"; border.width: area.activeFocus && !field.readOnly ? 1.5 : 0; border.color: theme.c.action }
        HoverHandler { id: hover; cursorShape: Qt.IBeamCursor }
        onTextChanged: if (!field.quiet && activeFocus) { field.typing = true; later.restart() }
        onActiveFocusChanged: if (!activeFocus) field.put()
        KeyNavigation.priority: KeyNavigation.BeforeItem
        Keys.onTabPressed: event => { const n = field.nextItemInFocusChain(true); if (n) n.forceActiveFocus(Qt.TabFocusReason) }
        Keys.onBacktabPressed: event => { const n = field.nextItemInFocusChain(false); if (n) n.forceActiveFocus(Qt.BacktabFocusReason) }
        Keys.onPressed: event => {
            const enter = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
            if (enter && (field.line || field.compact) && !(event.modifiers & Qt.ShiftModifier)) { field.put(); field.stepped(1); event.accepted = true }
            else if (field.compact && (event.modifiers & Qt.AltModifier) && (event.key === Qt.Key_Up || event.key === Qt.Key_Down)) { field.put(); field.stepped(event.key === Qt.Key_Up ? -1 : 1); event.accepted = true }
            else if (event.key === Qt.Key_Escape) { field.typing = false; field.set(); field.parent.forceActiveFocus(); event.accepted = true }
        }
    }
}
