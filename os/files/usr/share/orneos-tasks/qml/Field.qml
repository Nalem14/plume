// A line of a window: what it is on the left, what changes it on the right.
import QtQuick
import QtQuick.Layouts

RowLayout {
    id: f
    property string label
    property string sub
    default property alias content: holder.data
    Layout.fillWidth: true
    spacing: 14
    Column {
        Layout.fillWidth: true; Layout.minimumWidth: 110
        Say { width: parent.width; text: f.label; font.weight: Font.Medium; wrapMode: Text.Wrap }
        Say { width: parent.width; visible: f.sub !== ""; text: f.sub; font.pixelSize: 13; color: theme.c.muted; wrapMode: Text.Wrap }
    }
    RowLayout { id: holder; spacing: 8 }
}
