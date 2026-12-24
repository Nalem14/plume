// A note from a passage picked in a message, or from the points of a meeting (as inbox-passage.js › note): its title, its
// text, the link to the message. Written in Notes by the cloud; the window stays with what was written when it cannot be.
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: dialog
    objectName: "noteDialog"
    guard: true
    property var link: null              // {url, title}
    property string key
    property bool saving
    property int request: 0
    title: OrnisMail.t("noteTitle")
    tint: theme.c.famDocs
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function show(title_, text_, link_) {
        name.text = title_; words.text = text_; link = link_ || null; saving = false
        key = "mail-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10)     // sent again after a cut network: one note only
        open()
        name.forceActiveFocus()
    }
    function make() {
        const title = name.text.trim()
        if (!title || saving) return
        saving = true
        const from = link ? "\n\n[" + (link.title || OrnisMail.t("noSubject")).replace(/[[\]\\]/g, " ").trim() + "](" + link.url + ")" : ""
        const lost = r => { saving = false; plume.toast(r && r.offline ? OrnisMail.t("offlineShort") : OrnisMail.t("noteFailed")) }
        request = OrnisMail.wait(mailornis.around.note(title, "# " + title + "\n\n" + words.text.trim() + from + "\n", key), r => {
            if (!r.ok) { lost(r); return }
            saving = false
            close()
            win.say(OrnisMail.t("noteCreated"), OrnisMail.t("open"), () => plume.openUrl(r.url))
        }, lost)
    }
    onClosed: { OrnisMail.cancel(request); saving = false }
    component Label_: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 5
        Label_ { text: OrnisMail.t("evTitle") }
        OTextField { id: name; objectName: "noteName"; Layout.fillWidth: true; maximumLength: 200; Accessible.name: OrnisMail.t("evTitle"); onAccepted: dialog.make() }
    }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 5
        Label_ { text: OrnisMail.t("evNotes") }
        OTextArea { id: words; objectName: "noteText"; Layout.fillWidth: true; Layout.preferredHeight: 190; Accessible.name: OrnisMail.t("evNotes") }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("cancel"); onClicked: dialog.close() },
        OButton { objectName: "noteMake"; kind: "primary"; iconName: "note"; text: dialog.saving ? OrnisMail.t("saving") : OrnisMail.t("create"); enabled: name.text.trim() !== "" && !dialog.saving; onClicked: dialog.make() }
    ]
}
