// A line of a card: what it is, a word under it, what is chosen on the right.
import QtQuick
import QtQuick.Layouts

Item {
    id: row
    property string label
    property string sub
    property bool ruled: true           // a hairline above, except on the first line
    default property alias control: right.data
    readonly property var c: theme.c
    width: parent ? parent.width : 0
    implicitHeight: Math.max(56, line.implicitHeight + 20)
    height: implicitHeight
    Rectangle { visible: row.ruled; width: parent.width; height: 1; color: row.c.line }
    RowLayout {
        id: line
        width: parent.width
        anchors.verticalCenter: parent.verticalCenter
        spacing: 12
        Column {
            Layout.fillWidth: true
            spacing: 2
            Txt { width: parent.width; text: row.label; font.weight: Font.Medium }
            Txt { width: parent.width; visible: text !== ""; text: row.sub; font.pixelSize: 13; color: row.c.muted }
        }
        RowLayout { id: right; spacing: 6 }
    }
}
