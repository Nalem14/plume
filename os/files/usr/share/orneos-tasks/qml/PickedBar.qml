// Several tasks chosen: what to do to all of them at once.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"

Item {
    id: bar
    readonly property var keys: tasks.picked
    readonly property bool shown: keys.length > 0
    readonly property bool short_: parent && parent.width < 860
    width: face.width; height: 50
    visible: opacity > 0
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 140 } }
    RectangularShadow { anchors.fill: face; radius: 10; blur: 28; offset.y: 10; color: theme.c.shadow }
    Rectangle {
        id: face
        width: row.implicitWidth + 24; height: 50; radius: 10; color: theme.dark ? "#E8ECF3" : "#0F2440"
        Row {
            id: row
            x: 16; anchors.verticalCenter: parent.verticalCenter; spacing: 2
            Say { anchors.verticalCenter: parent.verticalCenter; rightPadding: 8; text: app.count("nPicked", Math.max(1, bar.keys.length)); font.weight: Font.DemiBold; color: theme.dark ? "#0A1424" : "#FFFFFF" }
            Act { iconName: "check"; text: app.words.done; onClicked: tasks.act("doneMany", [bar.keys]) }
            Act { id: when; iconName: "calendar"; text: app.words.when; onClicked: win.menu("picked", ["when", bar.keys], when) }
            Act { id: list; iconName: "folder"; text: app.words.list; onClicked: win.menu("picked", ["list", bar.keys], list) }
            Act { id: prio; iconName: "flag"; text: app.words.priority; onClicked: win.menu("picked", ["priority", bar.keys], prio) }
            Act { id: tag; iconName: "tag"; text: app.words.tag; onClicked: tasks.act("askTags", [bar.keys]) }
            Act { id: give; iconName: "user"; text: app.words.giveTo; onClicked: win.menu("picked", ["who", bar.keys], give) }
            Act { iconName: "trash"; text: app.words.delete; onClicked: tasks.act("remove", [bar.keys]) }
            Act { iconName: "close"; text: app.words.close; alone: true; onClicked: tasks.act("unpick", []) }
        }
    }
    component Act: AbstractButton {
        id: act
        property string iconName
        property bool alone: bar.short_
        readonly property color ink: theme.dark ? "#0A1424" : "#FFFFFF"
        implicitHeight: 36; implicitWidth: alone ? 38 : actRow.implicitWidth + 20
        hoverEnabled: true; focusPolicy: Qt.TabFocus
        Accessible.name: text
        background: Rectangle { radius: 6; color: act.hovered ? Qt.alpha(act.ink, 0.16) : "transparent"; border.width: act.visualFocus ? 2 : 0; border.color: "#F0A202" }
        contentItem: Item { Row { id: actRow; anchors.centerIn: parent; spacing: 7; Icon { anchors.verticalCenter: parent.verticalCenter; name: act.iconName; size: 18; color: act.ink } Say { visible: !act.alone; text: act.text; font.weight: Font.DemiBold; color: act.ink } } }
        ToolTip.text: text; ToolTip.visible: hovered && alone; ToolTip.delay: 450
    }
}
