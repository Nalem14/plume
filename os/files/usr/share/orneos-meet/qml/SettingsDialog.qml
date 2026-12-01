// The settings of Meet (Ctrl+,): how a call starts, the keys of the composer, notifications and the dock.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    title: app.t.settings
    tint: theme.c.famCommunicate
    readonly property var c: theme.c

    component Option: RowLayout {
        property string key
        property alias text: label.text
        property alias lead: leadText.text
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text { id: label; Layout.fillWidth: true; font.pixelSize: 14; color: dialog.c.text; wrapMode: Text.Wrap }
            Text { id: leadText; Layout.fillWidth: true; visible: text !== ""; font.pixelSize: 12; color: dialog.c.muted; wrapMode: Text.Wrap }
        }
        OSwitch { checked: !!app.prefs[parent.key]; onToggled: app.setPref(parent.key, checked) }
    }

    Text { Layout.leftMargin: 22; Layout.topMargin: 6; text: app.t.settings_calls; font.pixelSize: 12; font.weight: Font.DemiBold; color: dialog.c.muted }
    Option { key: "join_audio"; text: app.t.join_with_mic }
    Option { key: "join_video"; text: app.t.join_with_camera }
    Option { key: "sounds"; text: app.t.ring_sounds }
    Text { Layout.leftMargin: 22; Layout.topMargin: 10; text: app.t.settings_chat; font.pixelSize: 12; font.weight: Font.DemiBold; color: dialog.c.muted }
    Option { key: "enter_sends"; text: app.t.enter_sends; lead: app.t.enter_sends_lead }
    Option { key: "notify"; text: app.t.notify_messages; lead: app.t.notify_messages_lead }
    // which messages, the sound, the quiet hours: shared with Plume (Réglages › Notifications)
    component Choice: RowLayout {
        id: choice
        property alias text: choiceLabel.text
        property var options: []
        property var value
        signal picked(var value)
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        spacing: 12
        Text { id: choiceLabel; Layout.fillWidth: true; font.pixelSize: 14; color: dialog.c.text; wrapMode: Text.Wrap }
        OComboBox {
            Layout.preferredWidth: 230
            model: choice.options
            Accessible.name: choice.text
            onModelChanged: select(choice.value)
            Component.onCompleted: select(choice.value)
            onActivated: choice.picked(currentValue)
        }
    }
    readonly property var hours: {
        const out = []
        for (let m = 0; m < 1440; m += 30)
            out.push({ text: String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0"),
                       value: String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0") })
        return out
    }
    Choice {
        visible: !!app.prefs.notify
        text: app.t.notify_which
        value: app.notifyPrefs.meet
        options: [{ text: app.t.notify_meet_all, value: "all" }, { text: app.t.notify_meet_direct, value: "direct" }]
        onPicked: value => app.setNotify("meet", value)
    }
    Choice {
        visible: !!app.prefs.notify
        text: app.t.notify_sound
        value: app.notifyPrefs.sound
        options: [{ text: "Plume", value: "plume" }, { text: app.t.notify_sound_soft, value: "soft" }, { text: app.t.notify_sound_none, value: "none" }]
        onPicked: value => { app.setNotify("sound", value); if (value !== "none") app.testSound(value === "soft" ? "soft" : "message") }
    }
    RowLayout {
        visible: !!app.prefs.notify
        Layout.fillWidth: true
        Layout.leftMargin: 22; Layout.rightMargin: 22
        spacing: 12
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text { Layout.fillWidth: true; text: app.t.notify_quiet; font.pixelSize: 14; color: dialog.c.text }
            Text { Layout.fillWidth: true; text: app.t.notify_quiet_lead; font.pixelSize: 12; color: dialog.c.muted; wrapMode: Text.Wrap }
        }
        OSwitch { checked: !!app.notifyPrefs.quiet; onToggled: app.setNotify("quiet", checked) }
    }
    RowLayout {
        visible: !!app.prefs.notify && !!app.notifyPrefs.quiet
        Layout.leftMargin: 22; Layout.rightMargin: 22
        spacing: 8
        Text { text: app.t.notify_quiet_from; font.pixelSize: 14; color: dialog.c.text }
        OComboBox {
            Layout.preferredWidth: 110; model: dialog.hours
            Component.onCompleted: select(app.notifyPrefs.quiet_from)
            onActivated: app.setNotify("quiet_from", currentValue)
        }
        Text { text: app.t.notify_quiet_to; font.pixelSize: 14; color: dialog.c.text }
        OComboBox {
            Layout.preferredWidth: 110; model: dialog.hours
            Component.onCompleted: select(app.notifyPrefs.quiet_to)
            onActivated: app.setNotify("quiet_to", currentValue)
        }
        Item { Layout.fillWidth: true }
        Text { text: app.t.notify_quiet_weekend; font.pixelSize: 14; color: dialog.c.text }
        OSwitch { checked: !!app.notifyPrefs.quiet_weekend; onToggled: app.setNotify("quiet_weekend", checked) }
    }
    Option { key: "badge"; text: app.t.dock_badge }
    footer: [OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }]
}
