// Someone: their initials on their colour (the same one as on the web).
import QtQuick
import QtQuick.Controls

Rectangle {
    id: avatar
    property var who: ({})
    property int size: 26
    property bool named: true            // the name on hover
    readonly property var tones: [theme.c.famSpace, theme.c.famDocs, theme.c.famMedia, theme.c.famOrganize]
    readonly property color tone: tones[(((who && who.hue) || 1) - 1) % 4]
    implicitWidth: size; implicitHeight: size
    radius: size / 2
    color: Qt.tint(theme.c.card, Qt.alpha(tone, theme.dark ? 0.28 : 0.16))
    border.width: size > 20 ? 2 : 0
    border.color: theme.c.card
    Say {
        anchors.centerIn: parent
        text: (avatar.who && avatar.who.initials) || "?"
        font.pixelSize: Math.round(avatar.size * 0.4); font.weight: Font.DemiBold
        color: avatar.tone
    }
    HoverHandler { id: over; enabled: avatar.named }
    ToolTip.text: (who && who.name) || ""
    ToolTip.visible: over.hovered && ToolTip.text !== ""
    ToolTip.delay: 450
}
