// « ×2 » beside each of Ornis's limits while an offer multiplies them (OrnisQuota::boostView, ornis_limits.py `boost`:
// {label, text}); its sentence (« Vos limites d’IA sont ×2 jusqu’au 2 janvier ») as the tip. Hidden without an offer.
import QtQuick
import QtQuick.Controls

Rectangle {
    id: badge
    property var boost: null
    visible: !!boost && !!boost.label
    implicitWidth: label.implicitWidth + 12
    implicitHeight: label.implicitHeight + 3
    radius: height / 2
    color: theme.c.saffron
    Text {
        id: label
        textFormat: Text.PlainText
        anchors.centerIn: parent
        text: badge.boost ? badge.boost.label || "" : ""
        font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.Bold
        color: theme.c.saffronText
    }
    HoverHandler { id: hover }
    ToolTip.text: badge.boost ? badge.boost.text || "" : ""
    ToolTip.visible: hover.hovered && ToolTip.text !== ""
    ToolTip.delay: 450
    Accessible.role: Accessible.StaticText
    Accessible.name: ToolTip.text || label.text
}
