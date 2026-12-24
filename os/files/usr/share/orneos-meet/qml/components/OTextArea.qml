// Ornis text area: 6 px corners, hairline border, Klein when focused. Its text scrolls inside it (wheel, keys, the
// cursor kept in sight) once it is longer than the room it is given: a TextArea alone never scrolls, and a long text was
// cut with no way to reach its end (Plume's « Envoyer vers… », 13/12). Same properties as before for the screens
// (text, placeholderText, wrapMode, readOnly, font, padding…, forceActiveFocus, Keys.on… on it, implicitHeight that
// follows the text so a screen can let it grow up to a limit).
import QtQuick
import QtQuick.Controls

FocusScope {
    id: box
    readonly property var c: theme.c
    property alias text: area.text
    property alias placeholderText: area.placeholderText
    property alias wrapMode: area.wrapMode
    property alias readOnly: area.readOnly
    property alias font: area.font
    property alias length: area.length
    property alias cursorPosition: area.cursorPosition
    property alias selectedText: area.selectedText
    property alias textArea: area
    property real padding: 12
    property real leftPadding: padding
    property real rightPadding: padding
    property real topPadding: padding
    property real bottomPadding: padding
    signal editingFinished()

    function selectAll() { area.selectAll() }
    function insert(position, value) { area.insert(position, value) }
    function clear() { area.clear() }

    implicitWidth: 200
    implicitHeight: area.implicitHeight + 2                  // the text and its paddings, inside the border
    activeFocusOnTab: true

    Rectangle {
        anchors.fill: parent
        radius: 6
        color: box.c.field
        border.width: box.activeFocus ? 2 : 1
        border.color: box.activeFocus ? box.c.action : box.c.line
    }
    ScrollView {
        id: scroll
        focus: true                                         // a scope of its own: without it forceActiveFocus() stops here
        anchors.fill: parent
        anchors.margins: 1                                  // inside the border
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        TextArea {
            id: area
            focus: true
            color: box.c.text
            placeholderTextColor: box.c.muted
            selectionColor: box.c.tint
            selectedTextColor: box.c.text
            selectByMouse: true
            wrapMode: TextEdit.Wrap
            font.family: "Schibsted Grotesk"
            font.pixelSize: 15
            leftPadding: box.leftPadding - 1
            rightPadding: box.rightPadding - 1
            topPadding: box.topPadding - 1
            bottomPadding: box.bottomPadding - 1
            background: null
            Accessible.name: box.Accessible.name
            // the screen's own key handlers (Entrée sends, Échap closes…) see the keys first, as when it was the TextArea
            Keys.forwardTo: [box]
            onEditingFinished: box.editingFinished()
        }
    }
}
