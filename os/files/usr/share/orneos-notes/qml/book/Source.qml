// « ch. 7 »: opens the scene, on the words quoted
import QtQuick
import QtQuick.Controls

AbstractButton {
    id: source
    property var of: null                            // {scene, text, tip, find}
    visible: of !== null && of !== undefined
    implicitWidth: visible ? words.implicitWidth + 14 : 0; implicitHeight: 24
    hoverEnabled: true
    Accessible.name: of ? of.text + ", " + of.tip : ""
    ToolTip.text: of ? of.tip : ""; ToolTip.visible: hovered && ToolTip.text !== ""; ToolTip.delay: 450
    onClicked: book.go("write", of.scene, of.find ? { find: of.find } : null)
    background: Rectangle { radius: 5; color: source.hovered ? theme.c.tint : theme.c.hover; border.width: source.visualFocus ? 2 : 0; border.color: theme.c.saffron }
    contentItem: Say { id: words; text: source.of ? source.of.text : ""; mono: true; size: 11.5; color: source.hovered ? theme.c.tintText : theme.c.muted; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
}
