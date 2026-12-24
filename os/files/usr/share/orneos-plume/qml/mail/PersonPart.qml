// A part of someone's card or of a meeting: its title, then its lines (PersonLine)
import QtQuick
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: part
    property string title
    property string iconName
    default property alias lines: inside.data
    spacing: 2
    Layout.fillWidth: true
    RowLayout {
        spacing: 7
        Layout.leftMargin: 8
        Icon { name: part.iconName; size: 14; color: theme.c.muted }
        Text { textFormat: Text.PlainText; text: part.title; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: theme.c.muted; Accessible.role: Accessible.Heading }
    }
    ColumnLayout { id: inside; Layout.fillWidth: true; spacing: 0 }
}
