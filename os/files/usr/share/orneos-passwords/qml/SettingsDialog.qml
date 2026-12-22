// Settings: the lock, the clipboard, import and export, the account. Short: the defaults are the right ones.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    title: app.t.settings
    width: Math.min(560, parent ? parent.width - 48 : 560)
    signal importRequested()
    readonly property var cloud: vault.cloudSettings
    readonly property bool cloudRead: cloud.mail_security !== undefined
    onOpened: vault.loadCloudSettings()
    // the lock closes the settings: the question and the file picker of the export go too
    onClosed: { exportQuestion.close(); saveFile.close() }

    component Heading: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 8
        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.6
        color: theme.c.muted
    }
    component Hint: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: theme.c.muted
    }
    component Alert: OSwitch {
        property string key
        Layout.fillWidth: true
        enabled: dialog.cloudRead && vault.online
        checked: dialog.cloud[key] === true
        onToggled: vault.setCloudSetting(key, checked)
    }
    component Line: RowLayout {
        property string label
        default property alias control: holder.data
        Layout.fillWidth: true
        spacing: 12
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: parent.label; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text }
        Item { id: holder; implicitWidth: childrenRect.width; implicitHeight: childrenRect.height }
    }

    Heading { text: app.t.settings_lock }
    Line {
        label: app.t.lock_after
        OComboBox {
            width: 210
            enabled: lock.available
            model: [{ text: app.t.lock_5, value: 5 }, { text: app.t.lock_10, value: 10 }, { text: app.t.lock_30, value: 30 },
                    { text: app.t.lock_60, value: 60 }, { text: app.t.lock_screen_only, value: 0 }]
            Component.onCompleted: select(app.prefs.lock_minutes)
            onActivated: app.setPref("lock_minutes", currentValue)
        }
    }
    Hint { text: lock.available ? (lock.fingerprintKind === "hello" ? app.t.lock_hint_hello : lock.fingerprint ? app.t.lock_hint_finger : app.t.lock_hint) : app.t.lock_unavailable }

    Heading { text: app.t.settings_clipboard }
    Line {
        label: app.t.clipboard_clear
        OComboBox {
            width: 210
            model: [{ text: "30 s", value: 30 }, { text: "1 min", value: 60 }, { text: "2 min", value: 120 }, { text: "5 min", value: 300 }]
            Component.onCompleted: select(app.prefs.clipboard_seconds)
            onActivated: app.setPref("clipboard_seconds", currentValue)
        }
    }
    Hint { text: app.t.clipboard_hint }

    Heading { visible: wifi.available; text: app.t.settings_show }
    OSwitch {
        visible: wifi.available
        text: app.t.show_wifi
        checked: app.prefs.show_wifi
        onToggled: app.setPref("show_wifi", checked)
    }

    Heading { text: app.t.settings_alerts }
    Alert { key: "notification_security"; text: app.t.alert_security_bell }
    Alert { key: "mail_security"; text: app.t.alert_security_mail }
    Alert { key: "notification_shares"; text: app.t.alert_shares_bell }
    Alert { key: "mail_shares"; text: app.t.alert_shares_mail }
    Alert { key: "password_security_duplicates"; text: app.t.alert_duplicates }
    Line {
        label: app.t.alert_age
        OComboBox {
            id: ageBox
            width: 210
            enabled: dialog.cloudRead && vault.online
            readonly property int days: dialog.cloud.password_security_age || 0
            readonly property var usual: [{ text: app.t.alert_age_never, value: 0 }, { text: app.t.alert_age_90, value: 90 }, { text: app.t.alert_age_180, value: 180 }, { text: app.t.alert_age_365, value: 365 }]
            model: usual
            onDaysChanged: select([0, 90, 180, 365].reduce((a, b) => Math.abs(b - days) < Math.abs(a - days) ? b : a))
            onActivated: vault.setCloudSetting("password_security_age", currentValue)
        }
    }
    Hint { text: app.t.alerts_hint }

    Heading { text: app.t.settings_data }
    RowLayout {
        spacing: 8
        OButton { iconName: "import"; text: app.t.import_title; onClicked: { dialog.close(); dialog.importRequested() } }
        OButton { iconName: "export"; text: app.t.export_title; onClicked: exportQuestion.ask(app.t.export_title, app.t.export_warning, [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.export_go, kind: "primary" }], () => saveFile.open()) }
    }
    Hint { text: app.t.vault_hint }

    Heading { text: app.t.settings_account }
    RowLayout {
        spacing: 8
        OButton { iconName: "cloud"; text: app.t.open_cloud; onClicked: app.openCloud("/apps/passwords/") }
        OButton { iconName: "refresh"; text: app.t.reconnect; onClicked: app.openConnect() }
    }
    Hint {
        text: (vault.syncedAt ? app.t.synced_at.replace("%1", app.ago(vault.syncedAt)) : "")
              + (vault.unreadable ? "  ·  " + app.plural("unreadable", vault.unreadable) : "")
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }
    ]

    ChoiceDialog { id: exportQuestion }
    FileDialog {
        id: saveFile
        fileMode: FileDialog.SaveFile
        nameFilters: ["CSV (*.csv)"]
        defaultSuffix: "csv"
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DocumentsLocation)
        selectedFile: Std.StandardPaths.writableLocation(Std.StandardPaths.DocumentsLocation) + "/" + encodeURIComponent(vault.exportName().split(/[\\/]/).pop())
        onAccepted: if (!lock.locked) app.toast(vault.exportCsv(selectedFile.toString()) ? app.t.export_done : app.t.export_failed)
    }
}
