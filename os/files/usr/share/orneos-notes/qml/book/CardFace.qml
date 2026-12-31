// The face of a card: its photo, else its first letter in its colour
import QtQuick
import "../components"
import "ink.js" as Ink

Rectangle {
    id: card
    property var face: ({})
    property real size: 36
    property string iconName: ""
    width: size; height: size; radius: size > 50 ? 12 : 8
    color: face.color ? Ink.tint(theme, face.color) : theme.c.hover
    clip: true
    Say { visible: !card.face.photo && !card.iconName && !card.face.icon; anchors.centerIn: parent; text: card.face.letter || ""; serif: true; size: card.size * 0.46; font.weight: Font.DemiBold; color: Ink.ink(theme, card.face.color) }
    Icon { visible: !!(card.iconName || card.face.icon); anchors.centerIn: parent; name: card.iconName || card.face.icon || "folder"; size: 17; color: Ink.ink(theme, card.face.color) }
    Image { visible: !!card.face.photo; anchors.fill: parent; source: card.face.photo || ""; fillMode: Image.PreserveAspectCrop; asynchronous: true; sourceSize.width: 200 }
}
