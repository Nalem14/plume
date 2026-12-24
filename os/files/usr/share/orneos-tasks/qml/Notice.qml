// One line that says something of the page or of the task, with what one can do about it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: notice
    property string icon
    property string text
    property bool bad: false
    property string button
    property string button2
    property string button3
    signal pressed()
    signal pressed2()
    signal pressed3()
    radius: 8
    color: bad ? theme.c.dangerTint : theme.c.saffronTint
    implicitHeight: flow.height + 20
    Flow {
        id: flow
        x: 14; y: 10; width: parent.width - 28; spacing: 8
        Row {
            spacing: 10
            width: buttons.implicitWidth && flow.width - buttons.implicitWidth - 8 > 200 ? flow.width - buttons.implicitWidth - 8 : flow.width
            Icon { y: 1; name: notice.icon; size: 18; color: notice.bad ? theme.c.danger : theme.c.text }
            Say { width: parent.width - 28; text: notice.text; wrapMode: Text.Wrap; color: notice.bad ? theme.c.danger : theme.c.text }
        }
        Row {
            id: buttons
            spacing: 6
            OButton { visible: notice.button !== ""; height_: 28; text: notice.button; onClicked: notice.pressed() }
            OButton { visible: notice.button2 !== ""; height_: 28; text: notice.button2; onClicked: notice.pressed2() }
            OButton { visible: notice.button3 !== ""; height_: 28; text: notice.button3; onClicked: notice.pressed3() }
        }
    }
}
