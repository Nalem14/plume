// A white card on the page of a book, with its title.
import QtQuick
import "../components"

Surface {
    id: panel
    property string title: ""
    property real gap: 8
    property int inset: 20
    default property alias content: body.data
    height: body.implicitHeight + 34
    Column {
        id: body
        x: panel.inset; y: 16
        width: parent.width - 2 * panel.inset
        spacing: panel.gap
        Say { visible: panel.title !== ""; width: parent.width; text: panel.title; size: 17; font.weight: Font.Bold; font.letterSpacing: -0.2; wrapMode: Text.WordWrap }
    }
}
