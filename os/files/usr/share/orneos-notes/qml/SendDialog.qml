// « Envoyer dans Meet… »: the note's link, said in a conversation (its card opens the note there).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    property string key
    property var rooms: []
    property bool reading: false
    property string error: ""
    readonly property var shown: { const f = fold(search.text); return rooms.filter(r => !f || fold(r.name).indexOf(f) >= 0).slice(0, 40) }
    width: Math.min(440, parent ? parent.width - 48 : 440)
    title: app.t.send_meet.replace("…", "")

    function fold(s) { return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim() }
    function openFor(k) { key = k; error = ""; search.text = ""; reading = !rooms.length; desk.loadRooms(); open(); search.forceActiveFocus() }
    function send(room) { desk.sendTo(key, room.token, room.name); close() }
    Connections { target: desk; function onRoomsReady(rows, error) { dialog.reading = false; dialog.error = error; if (!error) dialog.rooms = rows } }

    OTextField { id: search; Layout.fillWidth: true; iconName: "search"; placeholderText: app.t.find_room; onAccepted: if (dialog.shown.length) dialog.send(dialog.shown[0]) }
    Text {
        textFormat: Text.PlainText
        visible: text !== ""
        Layout.fillWidth: true
        text: dialog.error || (!dialog.reading && !dialog.shown.length ? app.t.no_room : "")
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: dialog.error ? dialog.c.danger : dialog.c.muted
    }
    Skeleton { visible: dialog.reading; Layout.fillWidth: true; Layout.preferredHeight: 120; tone: dialog.c.line; lead: false; rows: 3 }
    ListView {
        visible: count > 0
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(contentHeight, 320)
        clip: true
        model: dialog.shown
        ScrollBar.vertical: ListScrollBar {}
        delegate: AbstractButton {
            id: row
            required property var modelData
            width: ListView.view.width
            implicitHeight: 42
            hoverEnabled: true
            Accessible.name: modelData.name
            onClicked: dialog.send(modelData)
            background: Rectangle { radius: 7; color: row.hovered || row.visualFocus ? dialog.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                Rectangle {
                    Layout.leftMargin: 8
                    implicitWidth: 28; implicitHeight: 28; radius: 14
                    color: dialog.c.tint
                    Icon { anchors.centerIn: parent; name: row.modelData.person ? "user" : "people"; size: 15; color: dialog.c.tintText }
                }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.rightMargin: 8; text: row.modelData.name; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: dialog.c.text }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() }
    ]
}
