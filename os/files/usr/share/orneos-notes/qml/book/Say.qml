// A text of the Book mode: the letters of the app, or Literata for what is the book's own.
import QtQuick

Text {
    property bool muted: false
    property bool serif: false
    property bool mono: false
    property real size: 14
    textFormat: Text.PlainText
    font.family: serif ? "Literata" : mono ? "JetBrains Mono" : "Schibsted Grotesk"
    font.pixelSize: Math.round(size)
    color: muted ? theme.c.muted : theme.c.text
}
