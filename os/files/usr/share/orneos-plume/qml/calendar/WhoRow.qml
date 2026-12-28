// Someone in a list (a share, a helper): a face, a name, a word under it, what can be done on the right.
import QtQuick
import QtQuick.Layouts
import "../components"

Item {
    id: who
    property string name
    property string sub
    property string type: "user"
    default property alias control: end.data
    Layout.fillWidth: true
    implicitHeight: 46
    RowLayout {
        anchors.fill: parent
        spacing: 12
        Face { visible: who.type === "user"; size: 32; name: who.name }
        Rectangle { visible: who.type !== "user"; implicitWidth: 32; implicitHeight: 32; radius: 16; color: theme.c.tint; Icon { anchors.centerIn: parent; name: "people"; size: 16; color: theme.c.tintText } }
        Column {
            Layout.fillWidth: true
            Txt { width: parent.width; text: who.name; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: Font.Medium }
            Txt { width: parent.width; visible: text !== ""; text: who.sub; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 12; color: theme.c.muted }
        }
        RowLayout { id: end; spacing: 6 }
    }
}
