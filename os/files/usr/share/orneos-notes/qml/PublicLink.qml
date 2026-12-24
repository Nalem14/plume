// The public link of a note, in « Partager avec… »: on or off, who can write, a password, an end; as on the web.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ColumnLayout {
    id: box
    readonly property var c: theme.c
    property string key
    property var link: ({})
    property bool busy: true
    property bool asking: false                    // the password field is shown
    readonly property bool on: !!link.id
    spacing: 10

    function openFor(k) { key = k; link = {}; busy = true; asking = false; secret.text = ""; desk.loadPublic(k) }
    function change(patch) { busy = true; desk.changePublic(key, link.id, patch) }
    function keepSecret() { if (!secret.text) return; change({ password: secret.text }); secret.text = ""; asking = false }
    function inDays(n) { const d = new Date(); d.setDate(d.getDate() + n); return Qt.formatDate(d, "yyyy-MM-dd") }
    Connections {
        target: desk
        // « unread »: the cloud did not answer, what was shown stays
        function onPublicReady(k, link) { if (k !== box.key) return; box.busy = false; if (!link.unread) box.link = link; power.checked = Qt.binding(() => box.on) }
    }

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: box.c.hairline }
    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1
            Text { textFormat: Text.PlainText; text: app.t["public"]; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: box.c.text }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: !box.on ? app.t.public_off : box.link.edit ? app.t.public_edit : app.t.public_read
                wrapMode: Text.WordWrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: box.c.muted
            }
        }
        OSwitch { id: power; Accessible.name: app.t["public"]; checked: box.on; enabled: notes.online && !box.busy; onToggled: { box.busy = true; box.asking = false; desk.setPublic(box.key, checked) } }
    }
    RowLayout {
        visible: box.on
        Layout.fillWidth: true
        spacing: 8
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: 38
            radius: 6
            color: box.c.field
            border.width: 1; border.color: box.c.line
            TextInput {
                anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                clip: true; autoScroll: activeFocus
                verticalAlignment: TextInput.AlignVCenter
                readOnly: true; selectByMouse: true
                text: String(box.link.url || "").replace(/^https:\/\//, "")
                font.family: "JetBrains Mono"; font.pixelSize: 13
                color: box.c.text
                Accessible.name: app.t["public"]
                onActiveFocusChanged: if (activeFocus) selectAll()
            }
        }
        OButton { iconName: "copy"; text: app.t.copy; onClicked: desk.copyPublic(box.link.url) }
    }
    Flow {
        visible: box.on
        Layout.fillWidth: true
        spacing: 8
        enabled: notes.online && !box.busy
        OButton {
            id: rights
            iconName: "edit"; text: box.link.edit ? app.t.share_can_edit : app.t.share_can_read
            onClicked: rightsMenu.open()
            OMenu {
                id: rightsMenu
                y: rights.height + 6
                margins: 8
                OMenuItem { text: app.t.share_can_read; switchable: true; on: !box.link.edit; onTriggered: box.change({ edit: false }) }
                OMenuItem { text: app.t.share_can_edit; switchable: true; on: !!box.link.edit; onTriggered: box.change({ edit: true }) }
            }
        }
        OButton {
            id: lock
            iconName: "lock"; text: box.link.password ? app.t.password_on : app.t.password
            onClicked: { if (box.link.password) lockMenu.open(); else { box.asking = !box.asking; if (box.asking) secret.forceActiveFocus() } }
            OMenu {
                id: lockMenu
                y: lock.height + 6
                margins: 8
                implicitWidth: 270
                OMenuItem { text: app.t.password_change; iconName: "edit"; onTriggered: { box.asking = true; secret.forceActiveFocus() } }
                OMenuItem { text: app.t.password_off; iconName: "close"; onTriggered: box.change({ password: "" }) }
            }
        }
        OButton {
            id: end
            iconName: "calendar"; text: box.link.expires ? box.link.until : app.t.expires
            onClicked: endMenu.open()
            OMenu {
                id: endMenu
                y: end.height + 6
                margins: 8
                Repeater {
                    model: [7, 30, 90]
                    OMenuItem { required property int modelData; text: app.t.in_days.replace("%1", modelData); iconName: "calendar"; onTriggered: box.change({ expires: box.inDays(modelData) }) }
                }
                OMenuItem { text: app.t.choose_date; iconName: "calendar"; onTriggered: dayDialog.startDay(box.link.expires || box.inDays(14), app.t.expires) }
                OMenuItem { visible: !!box.link.expires; text: app.t.expires_never; iconName: "close"; onTriggered: box.change({ expires: "" }) }
            }
        }
        OButton { iconName: "openExternal"; text: app.t.see_page; onClicked: Qt.openUrlExternally(box.link.url) }
    }
    ColumnLayout {
        visible: box.on && box.asking
        Layout.fillWidth: true
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            OTextField { id: secret; Layout.fillWidth: true; iconName: "lock"; echoMode: TextInput.Password; placeholderText: app.t.password; onAccepted: box.keepSecret() }
            OButton { kind: "primary"; text: app.t.save; enabled: secret.text !== ""; onClicked: box.keepSecret() }
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.password_hint; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: box.c.muted }
    }
    RemindDialog { id: dayDialog; onDayChosen: iso => box.change({ expires: iso }) }
}
