import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "keys.js" as KeyNames

AbstractButton {
    id: item
    property string iconName
    property string dot                  // a colour: a round mark instead of an icon (tags, groups)
    property bool danger                 // a destructive action, in red
    property var menu
    property bool switchable             // an option: a switch on the right, the menu stays open
    property bool on
    property string hint                 // its keyboard shortcut, faint on the right (Ctrl+C)
    signal triggered()
    // lit by the pointer, unless the keyboard moved since (OMenu draws the line of the keyboard)
    readonly property bool lit: (hovered && !(menu && menu.byKeys)) || visualFocus
    readonly property var c: theme.c

    width: parent ? parent.width : implicitWidth
    implicitHeight: 36
    leftPadding: 10; rightPadding: 10
    hoverEnabled: true
    focusPolicy: menu ? Qt.NoFocus : Qt.StrongFocus   // in a menu, the menu holds the keyboard
    Accessible.role: Accessible.MenuItem
    Accessible.name: text
    Accessible.checkable: switchable
    Accessible.checked: on
    onClicked: {
        if (menu && !switchable)
            menu.done()
        triggered()
    }

    background: Rectangle {
        radius: 6
        color: item.lit ? item.c.hover : "transparent"
    }
    contentItem: RowLayout {
        spacing: 10
        Icon { visible: item.iconName !== "" && item.dot === ""; name: item.iconName; hovered: item.lit; size: 18; color: item.danger ? item.c.danger : item.c.muted }
        Item {
            visible: item.dot !== ""
            implicitWidth: 18; implicitHeight: 18
            Rectangle { anchors.centerIn: parent; width: 10; height: 10; radius: 5; color: item.dot || "transparent" }
        }
        Text { textFormat: Text.PlainText;
            Layout.fillWidth: true
            text: item.text
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: item.danger ? item.c.danger : item.c.text
            elide: Text.ElideRight
        }
        Text { textFormat: Text.PlainText
            visible: item.hint !== "" && !item.switchable
            text: KeyNames.keys(item.hint)
            font.family: "JetBrains Mono"; font.pixelSize: 11
            color: item.c.faint
        }
        Rectangle {
            visible: item.switchable
            implicitWidth: 30; implicitHeight: 17; radius: 8.5
            color: item.on ? item.c.action : item.c.line
            Rectangle {
                x: item.on ? parent.width - width - 2.5 : 2.5; anchors.verticalCenter: parent.verticalCenter
                width: 12; height: 12; radius: 6
                color: item.on ? item.c.actionText : item.c.card
                Behavior on x { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
            }
        }
    }
}
