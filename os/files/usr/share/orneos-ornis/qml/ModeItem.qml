// One line of the menus of the message box (the modes, what Ornis does without asking): its icon on a tile, its name,
// what it does. Chat and Code show the same.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

AbstractButton {
    id: item
    property string iconName
    property string sub
    property string tone: "tint"         // plain | tint | saffron: the colour of its chip
    property bool locked: false
    property bool current: false
    property var menu                    // set by OMenu when it opens
    signal picked()
    readonly property var c: theme.c
    readonly property bool lit: (hovered && !(menu && menu.byKeys)) || visualFocus
    width: parent ? parent.width : implicitWidth
    implicitHeight: Math.max(46, words.implicitHeight + 14)
    hoverEnabled: true
    focusPolicy: menu ? Qt.NoFocus : Qt.StrongFocus
    opacity: enabled ? 1 : 0.55
    onClicked: { if (menu) menu.done(); picked() }
    Accessible.role: Accessible.RadioButton
    Accessible.checked: current
    Accessible.name: text + ", " + sub
    background: Rectangle { radius: 8; color: item.lit ? item.c.hover : "transparent" }
    contentItem: Item {
        Rectangle {
            id: tile
            x: 8; anchors.verticalCenter: parent.verticalCenter
            width: 32; height: 32; radius: 9
            color: item.tone === "saffron" ? item.c.saffronTint : item.tone === "tint" ? item.c.tint : item.c.hover
            Icon { anchors.centerIn: parent; name: item.locked ? "lock" : item.iconName; size: 17; hovered: item.lit
                   color: item.tone === "saffron" ? item.c.saffronInk : item.tone === "tint" ? item.c.tintText : item.c.muted }
        }
        ColumnLayout {
            id: words
            anchors { left: tile.right; leftMargin: 10; right: check.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            spacing: 1
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: item.text; elide: Text.ElideRight
                   font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: item.c.text }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; visible: text !== ""; text: item.sub; wrapMode: Text.Wrap
                   font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: item.c.muted }
        }
        Icon { id: check; anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
               name: "check"; size: 16; color: item.c.famCommunicate; opacity: item.current ? 1 : 0 }
    }
}
