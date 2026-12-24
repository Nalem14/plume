// A quiet icon button of Tâches: on the page, or in white on the Klein field.
import QtQuick
import QtQuick.Controls
import "components"
import "components/keys.js" as KeyNames

AbstractButton {
    id: b
    property string iconName
    property string tip
    property int size: 34
    property real iconSize: 18
    property color tone: onField ? "#FFFFFF" : hovered ? theme.c.text : theme.c.muted
    property bool onField: false
    property bool filled: false
    property bool lit: false
    implicitWidth: size; implicitHeight: size
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    opacity: enabled ? 1 : 0.45
    Accessible.name: tip
    background: Rectangle {
        radius: 6
        color: b.lit ? theme.c.saffronTint : b.hovered || b.down ? (b.onField ? Qt.rgba(1, 1, 1, 0.16) : Qt.alpha(theme.c.text, 0.07)) : "transparent"
        border.width: b.visualFocus ? 2 : 0; border.color: theme.c.saffron
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    contentItem: Item { Icon { anchors.centerIn: parent; name: b.iconName; size: b.iconSize; hovered: b.hovered; filled: b.filled; color: b.tone } }
    ToolTip.text: KeyNames.tip(tip)
    ToolTip.delay: 450
    ToolTip.visible: hovered && tip !== ""
}
