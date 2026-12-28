// A new calendar: its name, its colour, whether tasks go there too.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property string color: W.PALETTE[0]
    signal made(int id, string name)
    signal followWanted()
    width: Math.min(500, parent ? parent.width - 48 : 500)
    tint: theme.c.famOrganize
    title: W.t("addCal")
    function openNew() {
        name.text = ""; tasks.checked = false
        const used = agenda.calendars.map(c => c.color.toUpperCase())
        color = W.PALETTE.find(p => used.indexOf(p) < 0) || W.PALETTE[0]
        open(); name.forceActiveFocus()
    }
    function accept() {
        const label = name.text.trim()
        if (!label) { name.forceActiveFocus(); return }
        const id = agenda.createCalendar(label, color, tasks.checked)
        if (id) agenda.web.used(id)
        close()
        made(id, label)
    }
    OTextField { id: name; Layout.fillWidth: true; maximumLength: 100; placeholderText: W.t("calNamePh"); Accessible.name: W.t("name"); onAccepted: dialog.accept() }
    Swatches { Layout.fillWidth: true; value: dialog.color; onPicked: color => dialog.color = color }
    SetRow { Layout.fillWidth: true; ruled: false; label: W.t("alsoTasks"); OSwitch { id: tasks; Accessible.name: W.t("alsoTasks") } }
    footer: [
        OButton { kind: "quiet"; text: W.t("orFollow"); onClicked: { dialog.close(); dialog.followWanted() } },
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { kind: "primary"; text: W.t("create"); enabled: name.text.trim() !== ""; onClicked: dialog.accept() }
    ]
}
