// « Proposer des créneaux »: the free moments of the agenda (its copy on this computer), a meeting of 30 min or
// 1 h; those ticked go into the message as a list, each a link that answers with it (any mail app: a reply is
// written with the moment chosen, the « Ajouter à l'agenda » of Plume reads it). chosen(html) gives the text.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: dialog
    property int minutes: 30
    property var slots: []
    property var picked: []
    property string me
    property string subject
    signal chosen(string html)
    title: plume.t.slots_title
    tint: theme.c.famOrganize
    width: Math.min(520, parent ? parent.width - 48 : 520)

    function ask(from, about) {
        me = from || ""
        subject = about || ""
        load()
        open()
    }
    function load() {
        slots = Array.from(agenda.freeSlots(minutes, 6))
        picked = slots.slice(0, 4).map(s => s.start)
    }
    function esc(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;") }
    function accept() {
        const list = slots.filter(s => picked.indexOf(s.start) >= 0)
        if (!list.length)
            return
        const about = subject ? (/^re\s*:/i.test(subject) ? subject : "Re: " + subject) : plume.t.slots_subject
        const items = list.map(s => {
            const link = "mailto:" + me + "?subject=" + encodeURIComponent(about + " — " + s.label)
                       + "&body=" + encodeURIComponent(plume.t.slots_pick_body.replace("%1", s.label))
            return '<li><a href="' + esc(link) + '">' + esc(s.label) + "</a></li>"
        })
        chosen("<p>" + esc(plume.t.slots_intro) + "</p><ul>" + items.join("") + "</ul><p>" + esc(plume.t.slots_outro) + "</p>")
        close()
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: plume.t.slots_lead
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    RowLayout {
        spacing: 8
        Repeater {
            model: [30, 60]
            OButton {
                required property int modelData
                height_: 30
                kind: dialog.minutes === modelData ? "accent" : "quiet"
                text: modelData === 30 ? plume.t.slots_30 : plume.t.slots_60
                onClicked: { dialog.minutes = modelData; dialog.load() }
            }
        }
    }
    Repeater {
        model: dialog.slots
        AbstractButton {
            id: slot
            required property var modelData
            readonly property bool on: dialog.picked.indexOf(modelData.start) >= 0
            Layout.fillWidth: true
            implicitHeight: 40
            hoverEnabled: true
            onClicked: dialog.picked = on ? dialog.picked.filter(x => x !== modelData.start) : dialog.picked.concat([modelData.start])
            Accessible.name: modelData.label
            background: Rectangle { radius: 8; color: slot.on ? theme.c.tint : slot.hovered ? theme.c.hover : theme.c.bg
                                    border.width: 1; border.color: slot.on ? theme.c.accentLine : theme.c.hairline }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 12; name: slot.on ? "check" : "clock"; size: 16; color: slot.on ? theme.c.accent : theme.c.muted }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: slot.modelData.label
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: theme.c.text
                }
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: dialog.slots.length === 0
        Layout.fillWidth: true
        text: plume.t.slots_none
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: plume.t.cancel; onClicked: dialog.close() },
        OButton {
            kind: "primary"
            enabled: dialog.picked.length > 0
            iconName: "calendar"
            text: plume.t.slots_insert.replace("%1", dialog.picked.length)
            onClicked: dialog.accept()
        }
    ]
}
