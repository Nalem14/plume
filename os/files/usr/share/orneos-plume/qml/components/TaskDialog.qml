// « Nouvelle tâche » from Plume (a mail's « Créer une tâche », something dropped on Tâches in the rail): checked
// before Tâches makes it. Title, list, date (and time), priority, flag, notes; what it comes from (a mail…) stays
// linked to it, and a click on that link in Tâches opens it again. propose({title, url, linkTitle, due}) opens it.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "dates.js" as D

ODialog {
    guard: true
    id: dialog
    property string url
    property string linkTitle
    property var lists: []
    property int priority: 0
    property bool flagged: false
    readonly property bool isMail: url.indexOf("orneos://mail/") === 0 || url.indexOf("/apps/orneos/mail/") > 0
    title: plume.t.task_new
    tint: theme.c.action
    width: Math.min(520, parent ? parent.width - 48 : 520)

    function propose(e) {
        const got = plume.taskLists()
        lists = got.lists || []
        listBox.select(got.chosen || "")
        url = e.url || ""
        linkTitle = e.linkTitle || e.title || ""
        name.text = e.title || ""
        // due: « 2027-01-04 » or « 2027-01-04T18:00 », when what it comes from says it
        const due = /^(\d{4})-(\d\d)-(\d\d)(?:T(\d\d:\d\d))?/.exec(e.due || "")
        dated.checked = !!due
        timed.checked = !!(due && due[4])
        day.value = due ? new Date(+due[1], due[2] - 1, +due[3]) : D.addDays(D.startOfDay(new Date()), 1)
        time.value = due && due[4] || "09:00"
        priority = 0
        flagged = false
        notes.text = e.notes || ""
        open()
        name.forceActiveFocus()
        name.selectAll()
    }
    function accept() {
        if (!name.text.trim())
            return
        time.commit()
        const due = !dated.checked ? "" : timed.checked ? D.iso(day.value) + "T" + time.value : D.iso(day.value)
        const ok = plume.addTask({ title: name.text.trim(), list: listBox.currentValue || "", due: due,
                                   priority: priority, flagged: flagged, notes: notes.text.trim(),
                                   links: url ? [{ url: url, title: linkTitle }] : [] })
        if (ok)
            close()
    }

    component Label_: Text {
        textFormat: Text.PlainText
        font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
        font.capitalization: Font.AllUppercase; font.letterSpacing: 0.8
        color: theme.c.muted
    }

    OTextField {
        id: name
        Layout.fillWidth: true
        plain: true
        placeholderText: plume.t.task_title_ph
        font.pixelSize: 22
        font.weight: Font.Bold
        onAccepted: dialog.accept()
    }

    // what it comes from: the mail (or note, event…), opened by a click
    AbstractButton {
        id: source
        visible: dialog.url !== ""
        Layout.fillWidth: true
        implicitHeight: 40
        hoverEnabled: true
        onClicked: plume.openUrl(dialog.url)
        Accessible.name: dialog.linkTitle
        background: Rectangle { radius: 8; color: source.hovered ? theme.c.hover : theme.c.bg; border.width: 1; border.color: theme.c.hairline }
        contentItem: RowLayout {
            spacing: 8
            Icon { Layout.leftMargin: 10; name: dialog.isMail ? "mail" : "link"; size: 16; color: theme.c.accent }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: (dialog.isMail ? plume.t.task_from_mail : plume.t.task_from_link).replace("%1", dialog.linkTitle || dialog.url)
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: theme.c.text
            }
            Text {
                textFormat: Text.PlainText
                Layout.rightMargin: 10
                text: plume.t.task_link_kept
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: theme.c.muted
            }
        }
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.topMargin: 4
        implicitHeight: form.implicitHeight + 24
        radius: 10
        color: theme.c.bg
        border.width: 1; border.color: theme.c.hairline
        ColumnLayout {
            id: form
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Label_ { Layout.preferredWidth: 76; text: plume.t.task_list }
                OComboBox {
                    id: listBox
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    enabled: dialog.lists.length > 0
                    model: dialog.lists.length ? dialog.lists : [{ text: plume.t.tasks, value: "" }]
                    Accessible.name: plume.t.task_list
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Label_ { Layout.preferredWidth: 76; text: plume.t.task_when }
                OSwitch { id: dated; text: dated.checked ? "" : plume.t.task_no_date }
                DateField { id: day; visible: dated.checked; Layout.fillWidth: true; Layout.preferredWidth: 1 }
                OSwitch { id: timed; visible: dated.checked; text: plume.t.task_at_time }
                TimeField { id: time; visible: dated.checked && timed.checked }
                Item { visible: !dated.checked; Layout.fillWidth: true }
            }
            // quick dates, as one would say them
            Flow {
                Layout.fillWidth: true
                Layout.leftMargin: 84
                spacing: 6
                Repeater {
                    model: [["today", 0], ["tomorrow", 1], ["in_week", 7]]
                    OButton {
                        required property var modelData
                        height_: 26; kind: "quiet"
                        text: plume.t["task_" + modelData[0]]
                        onClicked: { dated.checked = true; day.value = D.addDays(D.startOfDay(new Date()), modelData[1]) }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Label_ { Layout.preferredWidth: 76; text: plume.t.task_priority }
                Repeater {
                    model: [[0, "task_prio_0"], [9, "task_prio_9"], [5, "task_prio_5"], [1, "task_prio_1"]]
                    OButton {
                        required property var modelData
                        height_: 28
                        kind: dialog.priority === modelData[0] ? "accent" : "quiet"
                        text: plume.t[modelData[1]]
                        onClicked: dialog.priority = modelData[0]
                    }
                }
                Item { Layout.fillWidth: true }
                OButton {
                    height_: 28; pill: true
                    kind: dialog.flagged ? "accent" : "quiet"
                    iconName: "flag"
                    tip: plume.t.task_flag
                    onClicked: dialog.flagged = !dialog.flagged
                }
            }
        }
    }

    OTextArea {
        id: notes
        Layout.fillWidth: true
        Layout.preferredHeight: 80
        placeholderText: plume.t.task_notes_ph
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: plume.t.cancel; onClicked: dialog.close() },
        OButton {
            kind: "primary"
            enabled: name.text.trim() !== ""
            opacity: enabled ? 1 : 0.5
            iconName: "checklist"
            text: plume.t.task_add
            onClicked: dialog.accept()
        }
    ]
}
