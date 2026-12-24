// A line of text of Tâches: plain, in the app's face.
import QtQuick

Text {
    textFormat: Text.PlainText
    font.family: "Schibsted Grotesk"
    font.pixelSize: 14
    color: theme.c.text
    elide: Text.ElideRight
}
