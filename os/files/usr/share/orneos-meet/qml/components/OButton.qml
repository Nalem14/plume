// Ornis button: "primary" (Klein), "secondary" (outlined), "accent" (Klein text, Ornis actions), "quiet",
// "danger" (a confirmation that destroys something: red, only in dialogs).
// An icon alone always says what it does (tip); danger: what cannot be undone easily turns red on hover.
import QtQuick
import QtQuick.Controls
import "keys.js" as KeyNames

AbstractButton {
    id: b
    property string kind: "secondary"
    property string iconName: ""
    property url image                   // a picture in colour instead of an icon (a provider's logo)
    property real iconSize: 18
    property int height_: 34
    property string tip                  // tooltip (and accessible name) of an icon-only button
    property bool danger
    property bool leading                // its icon and text at the left: a line of a column, under others
    property bool onDark                 // over a photo or a black ground, whatever the theme: a quiet button in white
    property bool pill                   // fully rounded: a button inside a rounded bar (Navigateur's bars)

    readonly property var c: theme.c
    implicitHeight: height_
    implicitWidth: row.implicitWidth + (text ? (pill ? 32 : 24) : 16)
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.name: text || ToolTip.text
    opacity: enabled ? 1 : 0.45          // not yet possible: seen at once (a form still to fill)

    background: Rectangle {
        radius: b.pill ? height / 2 : 6
        color: b.kind === "primary" ? (b.hovered ? b.c.actionHover : b.c.action)
             : b.kind === "danger" ? b.c.danger
             : b.kind === "quiet" ? (b.hovered ? (b.onDark ? Qt.rgba(1, 1, 1, 0.12) : b.c.hover) : "transparent")
             : (b.hovered || b.down ? b.c.hover : b.c.card)
        border.width: b.kind === "primary" || b.kind === "quiet" || b.kind === "danger" ? 0 : 1
        opacity: b.kind === "danger" && b.hovered ? 0.88 : 1
        border.color: b.kind === "accent" ? b.c.accentLine : b.c.line
        Behavior on color { ColorAnimation { duration: 120; easing.type: Easing.OutCubic } }
        Rectangle {                      // focus ring: saffron, like the site
            anchors.fill: parent; anchors.margins: -3
            radius: b.pill ? height / 2 : 8; color: "transparent"
            border.width: 2; border.color: b.c.saffron
            visible: b.visualFocus
        }
    }

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.verticalCenter: parent.verticalCenter
            x: b.leading ? 10 : (parent.width - width) / 2
            spacing: 7
            Image {
                anchors.verticalCenter: parent.verticalCenter
                visible: b.image.toString() !== ""
                source: b.image
                width: b.iconSize; height: b.iconSize
                sourceSize: Qt.size(b.iconSize * 2, b.iconSize * 2)
            }
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                visible: b.iconName !== ""
                name: b.iconName
                hovered: b.hovered || b.visualFocus
                size: b.iconSize
                color: b.danger && b.hovered ? b.c.danger : label.color
            }
            Text {
                id: label
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                visible: b.text !== ""
                text: b.text
                font.family: "Schibsted Grotesk"
                font.pixelSize: 14
                font.weight: b.kind === "primary" || b.kind === "danger" ? Font.DemiBold : Font.Medium
                color: b.kind === "primary" ? b.c.actionText
                     : b.kind === "danger" ? (theme.dark ? "#0A1424" : "#FFFFFF")
                     : b.kind === "accent" ? b.c.accent : b.onDark && b.kind === "quiet" ? "white" : b.c.text
            }
        }
    }

    ToolTip.text: KeyNames.tip(tip)          // « (Ctrl+Maj+E) » in the words of this keyboard
    ToolTip.delay: 450
    ToolTip.visible: hovered && ToolTip.text !== ""
}
