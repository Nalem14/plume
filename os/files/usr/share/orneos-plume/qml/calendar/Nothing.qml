// Nothing to show here: why, and what would fill it (or, when the cloud did not answer, a way to ask again).
import QtQuick

Card {
    property alias title: head.text
    property alias text: word.text
    pad: 30
    spacing: 6
    Txt { id: head; width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 17; font.weight: Font.Bold }
    Txt { id: word; visible: text !== ""; width: parent.width; horizontalAlignment: Text.AlignHCenter; color: theme.c.muted }
}
