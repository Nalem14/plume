// « Envoyer vers Tâches »: the open items of the note's checklists (all chosen), or the note itself as one task; or what Ornis finds to do in its text
// (« Trouver les tâches »), with the day and the person it says. Each task keeps a link back to the note.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    objectName: "tasksDialog"
    readonly property var c: theme.c
    property string key
    property var items: []               // words, or {title, due, who, line}
    property var picked: []
    property bool found: false           // by Ornis
    property int request: -1
    readonly property bool working: request >= 0
    property string error: ""
    width: Math.min(520, parent ? parent.width - 48 : 520)
    title: app.t.tasks_title

    function openFor(k) {
        key = k
        found = false; error = ""; request = -1
        const d = notes.detail(k)
        items = notes.openItems(k)
        if (!items.length)
            items = [d.title || app.t.untitled]
        picked = items.map(() => true)
        open()
    }
    function find(k, again) {
        key = k || key
        found = true; error = ""; items = []; picked = []
        open()
        request = ornis.ask("tasks", { text: notes.detail(key).content || "", again: !!again })
    }
    onClosed: request = -1
    Connections {
        target: ornis
        function onAnswered(id, k, value) { if (id === dialog.request) { dialog.request = -1; dialog.items = value || []; dialog.picked = dialog.items.map(() => true) } }
        function onFailed(id, k, message) { if (id === dialog.request) { dialog.request = -1; dialog.error = message } }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        visible: !dialog.working
        text: dialog.error || (!dialog.found ? app.t.tasks_lead : dialog.items.length ? app.t.tasks_found_lead : app.t.tasks_none)
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: dialog.error ? dialog.c.danger : dialog.c.muted
    }
    OrnisThinking { visible: dialog.working }
    Skeleton { visible: dialog.working; Layout.fillWidth: true; tone: dialog.c.line; rows: 3 }
    OButton { visible: dialog.error !== ""; text: app.t.retry; iconName: "refresh"; onClicked: dialog.find() }
    Repeater {
        model: dialog.items
        AbstractButton {
            id: item
            required property var modelData
            required property int index
            readonly property bool plain: typeof modelData === "string"
            readonly property string more: plain ? "" : [modelData.due ? app.t.due_on.replace("%1", modelData.due) : "", modelData.who || ""].filter(x => x).join("  ·  ")
            Layout.fillWidth: true
            implicitHeight: Math.max(38, lines.implicitHeight + 14)
            hoverEnabled: true
            Accessible.role: Accessible.CheckBox
            Accessible.name: plain ? modelData : modelData.title
            Accessible.checked: !!dialog.picked[index]
            onClicked: { const p = dialog.picked.slice(); p[index] = !p[index]; dialog.picked = p }
            background: Rectangle { radius: 8; color: item.hovered ? dialog.c.hover : "transparent"; border.width: item.visualFocus ? 2 : 0; border.color: dialog.c.saffron }
            contentItem: RowLayout {
                spacing: 10
                Rectangle {
                    Layout.leftMargin: 6
                    implicitWidth: 18; implicitHeight: 18; radius: 9
                    color: dialog.picked[item.index] ? dialog.c.action : "transparent"
                    border.width: dialog.picked[item.index] ? 0 : 1.5; border.color: dialog.c.faint
                    Icon { anchors.centerIn: parent; visible: !!dialog.picked[item.index]; name: "check"; size: 12; color: dialog.c.actionText }
                }
                ColumnLayout {
                    id: lines
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: item.plain ? item.modelData : item.modelData.title
                        elide: item.plain ? Text.ElideRight : Text.ElideNone
                        wrapMode: item.plain ? Text.NoWrap : Text.WordWrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14
                        color: dialog.c.text
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        visible: item.more !== ""
                        text: item.more
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12
                        color: dialog.c.muted
                    }
                }
            }
        }
    }
    OrnisLine { visible: dialog.found; Layout.fillWidth: true }
    footer: [
        OButton { visible: !dialog.found; kind: "quiet"; iconName: "ornis"; text: app.t.ornis_tasks; onClicked: dialog.find() },
        OButton { visible: dialog.found && !dialog.working && !dialog.error; kind: "quiet"; iconName: "refresh"; text: app.t.ornis_again; onClicked: dialog.find("", true) },
        Item { Layout.fillWidth: true },
        OButton { text: dialog.working ? app.t.orn_stop : app.t.cancel; onClicked: dialog.close() },
        OButton {
            visible: !dialog.found || dialog.items.length > 0
            kind: "primary"; iconName: "bell"
            text: app.plural("tasks_add", dialog.picked.filter(x => x).length)
            enabled: dialog.picked.some(x => x)
            onClicked: { desk.sendTasks(dialog.key, dialog.items.filter((_, i) => dialog.picked[i])); dialog.close() }
        }
    ]
}
