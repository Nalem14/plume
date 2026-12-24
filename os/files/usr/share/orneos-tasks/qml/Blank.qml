// A page with nothing in it, said well: the ring of the day when all is done, or a picture of what would come here.
import QtQuick
import QtQuick.Controls
import "components"

Rectangle {
    id: blank
    property var e: ({})                           // {kind, icon, title, text, ring, go, button}
    radius: 10; color: theme.c.card
    border.width: 1; border.color: theme.c.line
    implicitHeight: col.height + 60
    height: implicitHeight
    Column {
        id: col
        anchors.centerIn: parent
        width: Math.min(parent.width - 48, 420)
        spacing: 6
        DayRing { visible: !!blank.e.ring; anchors.horizontalCenter: parent.horizontalCenter; width: 74; height: 74; lineWidth: 6; n: (blank.e.ring || [])[0] || 0; k: (blank.e.ring || [])[1] || 0 }
        Icon { visible: !!blank.e.icon; anchors.horizontalCenter: parent.horizontalCenter; name: blank.e.icon || ""; size: 44; color: theme.c.muted }
        Item { width: 1; height: 6 }
        Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: blank.e.title || ""; wrapMode: Text.Wrap; font.pixelSize: 18; font.weight: Font.DemiBold }
        Say { width: parent.width; visible: text !== ""; horizontalAlignment: Text.AlignHCenter; text: blank.e.text || ""; wrapMode: Text.Wrap; font.pixelSize: 15; color: theme.c.muted; lineHeight: 1.15 }
        Item { visible: buttons.visible; width: 1; height: 8 }
        Row {
            id: buttons
            anchors.horizontalCenter: parent.horizontalCenter
            visible: blank.e.kind === "hello" || !!blank.e.go || !!blank.e.back || blank.e.kind === "end"
            spacing: 8
            OButton { visible: blank.e.kind === "hello"; kind: "primary"; text: app.words.addTask; onClicked: tasks.act("focusLine", []) }
            OButton { visible: blank.e.kind === "hello"; text: app.words.importBtn; onClicked: tasks.act("import", []) }
            OButton { visible: !!blank.e.go; text: blank.e.button || ""; onClicked: win.go({ v: "day", day: blank.e.go }) }
            OButton { visible: blank.e.kind === "end"; kind: "primary"; text: app.words.backToday; onClicked: win.go({ v: "day" }) }
            OButton { visible: !!blank.e.back; text: app.words.goBack; onClicked: tasks.act("reviewBack", []) }
        }
    }
}
