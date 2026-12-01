// Add people to the open conversation: accounts, groups, teams, email addresses (Plume's contacts too).
// A click chooses (several at once), « Ajouter » confirms: the dialog waits with a bar while the cloud adds them,
// closes, and a toast names them; nobody is added by a stray click.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    title: app.t.add_people
    tint: theme.c.famCommunicate
    readonly property var c: theme.c
    property var chosen: []                 // {id, source, name, avatar}
    property bool sent: false               // « Ajouter » pressed: closes when the cloud is done
    closePolicy: meet.adding ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside

    function start() {
        search.text = ""
        chosen = []
        sent = false
        meet.searchPeople("")
        open()
        search.forceActiveFocus()
    }
    function key(p) { return p.source + "/" + p.id }
    function isChosen(p) { return chosen.some(x => key(x) === key(p)) }
    function toggle(p) {
        chosen = isChosen(p) ? chosen.filter(x => key(x) !== key(p))
                             : chosen.concat([{ id: p.id, source: p.source, name: p.name, avatar: p.avatar || "" }])
    }
    function confirm() {
        if (!chosen.length || meet.adding) return
        sent = true
        meet.addParticipants(chosen)
    }
    Connections {
        target: meet
        function onAddingChanged() { if (!meet.adding && dialog.sent) { dialog.sent = false; dialog.close() } }
    }

    LoadingBar { Layout.fillWidth: true; Layout.leftMargin: 22; Layout.rightMargin: 22; running: meet.adding }
    OTextField {
        id: search
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        enabled: !meet.adding
        iconName: "search"
        placeholderText: app.t.search_people
        onTextChanged: timer.restart()
        Keys.onReturnPressed: if (dialog.chosen.length) dialog.confirm()
        Timer { id: timer; interval: 250; onTriggered: meet.searchPeople(search.text) }
    }
    // the people chosen, as chips (a click takes one back)
    Flow {
        visible: dialog.chosen.length > 0
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        spacing: 6
        Repeater {
            model: dialog.chosen
            AbstractButton {
                id: chip
                required property var modelData
                enabled: !meet.adding
                implicitHeight: 28
                implicitWidth: chipRow.implicitWidth + 16
                hoverEnabled: true
                onClicked: dialog.toggle(modelData)
                background: Rectangle { radius: 14; color: chip.hovered ? Qt.alpha(dialog.c.famCommunicate, 0.22) : dialog.c.tint }
                contentItem: Item {
                    Row {
                        id: chipRow
                        anchors.centerIn: parent
                        spacing: 6
                        RoomAvatar { anchors.verticalCenter: parent.verticalCenter; size: 20; source: chip.modelData.avatar; name: chip.modelData.name }
                        Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: chip.modelData.name
                               font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.tintText }
                        Icon { anchors.verticalCenter: parent.verticalCenter; name: "close"; size: 12; color: dialog.c.tintText }
                    }
                }
            }
        }
    }
    Text {
        visible: dialog.chosen.length === 0
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: app.t.add_pick_hint
        font.pixelSize: 12; color: dialog.c.muted
    }
    ListView {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(300, contentHeight)
        Layout.leftMargin: 14; Layout.rightMargin: 14
        clip: true
        enabled: !meet.adding
        model: meet.people
        delegate: AbstractButton {
            id: person
            required property var modelData
            readonly property bool picked: dialog.isChosen(modelData)
            width: ListView.view.width
            implicitHeight: 48
            hoverEnabled: true
            Accessible.name: modelData.name
            onClicked: dialog.toggle(modelData)
            background: Rectangle { radius: 8; color: person.picked ? dialog.c.tint : person.hovered ? dialog.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                RoomAvatar { Layout.leftMargin: 8; size: 32; source: person.modelData.avatar; name: person.modelData.name }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: person.modelData.name + (person.modelData.sub ? "  ·  " + person.modelData.sub : "")
                       elide: Text.ElideRight; font.pixelSize: 14; color: dialog.c.text }
                // chosen or not: a check, as a box
                Rectangle {
                    Layout.rightMargin: 8
                    width: 20; height: 20; radius: 6
                    color: person.picked ? dialog.c.famCommunicate : "transparent"
                    border.width: person.picked ? 0 : 1.5; border.color: dialog.c.hairline
                    Icon { anchors.centerIn: parent; visible: person.picked; name: "check"; size: 13; color: "white" }
                }
            }
        }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: app.t.cancel; enabled: !meet.adding; onClicked: dialog.close() },
        OButton {
            kind: "primary"; iconName: "plus"
            enabled: dialog.chosen.length > 0 && !meet.adding
            text: meet.adding ? app.t.adding_people
                 : dialog.chosen.length > 1 ? app.t.add_confirm_n.replace("%1", dialog.chosen.length) : app.t.add_confirm
            onClicked: dialog.confirm()
        }
    ]
}
