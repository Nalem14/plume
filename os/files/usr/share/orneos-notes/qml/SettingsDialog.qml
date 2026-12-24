// Réglages (Ctrl+,): what opens first, how the notes look and what the margin says (the same on the web), the order of the
// notes, where Quick Notes go.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    readonly property var c: theme.c
    width: Math.min(520, parent ? parent.width - 48 : 520)
    title: app.t.settings

    component Label_: Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 6
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
        color: dialog.c.muted
    }

    component Pair: RowLayout {
        property string label
        Layout.fillWidth: true
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: parent.label; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
    }
    Pair { label: app.t.start_with; Segments { value: desk.prefs.start; model: [{ value: "home", text: app.t.home }, { value: "last", text: app.t.start_last }]; onPicked: v => desk.setPref("start", v) } }
    Pair { label: app.t.font; Segments { value: desk.prefs.font; model: [{ value: "sans", text: "Sans" }, { value: "serif", text: "Serif", family: "Literata" }, { value: "mono", text: "Mono", family: "JetBrains Mono" }]; onPicked: v => desk.setPref("font", v) } }
    Pair { label: app.t.size; Segments { value: desk.prefs.size; model: [{ value: 15, text: app.t.size_small }, { value: 17, text: app.t.size_normal }, { value: 19, text: app.t.size_large }]; onPicked: v => desk.setPref("size", v) } }
    Pair { label: app.t.width; Segments { value: desk.prefs.width; model: [{ value: "normal", text: app.t.size_normal }, { value: "wide", text: app.t.width_wide }]; onPicked: v => desk.setPref("width", v) } }
    Label_ { text: app.t.paper }
    PaperPicker { Layout.fillWidth: true; value: desk.prefs.paper; onPicked: v => desk.setPref("paper", v) }
    OSwitch { text: app.t.spot_dates; checked: !!desk.prefs.spot; onToggled: desk.setPref("spot", checked) }
    OSwitch { text: app.t.spell_check; checked: desk.prefs.spell !== false; onToggled: desk.setPref("spell", checked) }
    OSwitch { text: app.t.margin_auto; checked: !!desk.prefs.margin; onToggled: desk.setPref("margin", checked) }
    OSwitch { visible: ornis.canDictate; text: app.t.clean_voice; checked: !!desk.prefs.cleanVoice; onToggled: desk.setPref("cleanVoice", checked) }
    OSwitch { text: app.t.checked_last; checked: !!desk.prefs.checkedLast; onToggled: desk.setPref("checkedLast", checked) }

    Label_ { text: app.t.sort_by }
    OComboBox {
        id: sort
        Layout.fillWidth: true
        model: [{ text: app.t.sort_modified, value: "modified" }, { text: app.t.sort_created, value: "created" }, { text: app.t.sort_title, value: "title" }]
        Component.onCompleted: select(desk.prefs.sort)
        onActivated: desk.setPref("sort", currentValue)
    }
    OSwitch { text: desk.prefs.sort === "title" ? app.t.group_letters : app.t.group_dates; checked: !!desk.prefs.group; onToggled: desk.setPref("group", checked) }

    Label_ { text: app.t.quick_folder }
    OComboBox {
        Layout.fillWidth: true
        model: notes.allFolders.map(f => ({ text: f.name, value: f.path }))
        Component.onCompleted: select(app.prefs.quick_folder || "")
        onActivated: app.setPref("quick_folder", currentValue)
    }
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.quick_lead
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: dialog.c.muted
    }

    Label_ { text: app.t.import_export }
    component Way: RowLayout {
        id: way
        property string name
        property string lead
        property string action
        property string iconName
        signal go()
        Layout.fillWidth: true
        spacing: 14
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 1
            Text { textFormat: Text.PlainText; text: way.name; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: dialog.c.text }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: way.lead; wrapMode: Text.WordWrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted }
        }
        OButton { iconName: way.iconName; text: way.action; onClicked: way.go() }
    }
    Way { name: app.t.import_notes; lead: app.t.import_lead; action: app.t.open; iconName: "openExternal"; onGo: { dialog.close(); app.openCloud("/apps/orneos_notes/settings") } }
    Way { name: app.t.export_all.replace("…", ""); lead: app.t.export_all_lead; action: app.t.save_as.replace("…", ""); iconName: "export"; onGo: { dialog.close(); win.exportNotes([], "") } }
    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        Layout.topMargin: 8
        text: app.t.settings_cloud
        wrapMode: Text.WordWrap
        lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: dialog.c.faint
    }
    footer: [
        OButton { kind: "quiet"; iconName: "cloud"; text: app.t.open_cloud; onClicked: app.openCloud("/apps/notes/") },
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }
    ]
}
