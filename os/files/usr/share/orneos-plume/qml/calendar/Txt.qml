// A line of Agenda's text: plain, in its typeface, wrapping where there is a width.
import QtQuick

Text {
    textFormat: Text.PlainText
    font.family: "Schibsted Grotesk"; font.pixelSize: 14
    color: theme.c.text
    wrapMode: Text.WordWrap
}
