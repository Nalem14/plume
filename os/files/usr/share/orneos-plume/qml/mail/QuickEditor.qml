// A quick action: its name, its mailbox (when there are several), its steps one after the other (inbox-organize.js ›
// quickEditor). Each step once, but the tags; read and unread exclude each other; nothing after what takes the message away.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: editor
    property string box: "orneos"
    property string ident
    property var steps: []
    property string error
    property bool again
    readonly property bool narrow: width < 520
    readonly property var kinds: ["markAsRead", "markAsUnread", "markAsFavorite", "markAsImportant", "applyTag", "removeTags", "markAsSpam", "moveThread", "deleteThread"]
    readonly property var icons: ({ markAsRead: "mail", markAsUnread: "mail", markAsFavorite: "star", markAsImportant: "important", applyTag: "tag",
                                    removeTags: "tagOff", markAsSpam: "spam", moveThread: "move", deleteThread: "trash" })
    readonly property var last: ["markAsSpam", "moveThread", "deleteThread"]
    readonly property bool full: steps.length > 0 && last.indexOf(steps[steps.length - 1].name) >= 0
    readonly property var folders: opened ? [{ text: plume.t.choose_folder, value: "" }].concat(mailrules.folderChoices(box)) : []
    readonly property var labels: opened ? [{ text: plume.t.choose_tag, value: "" }].concat(Array.from(mailrules.tagChoices(box, false)).map(x => ({ text: x.text, value: x.value, color: x.number ? theme.c["tag" + x.number] : x.color }))) : []
    guard: true
    tint: theme.c.famCommunicate
    title: ident ? plume.t.quick_edit : plume.t.quick_new
    width: Math.min(620, parent ? parent.width - 32 : 620)

    function openFor(box_, action, refused) {
        box = box_ || "orneos"
        ident = action && action.id ? action.id : ""
        nameField.text = action ? action.name : ""
        steps = JSON.parse(JSON.stringify(action ? action.steps : []))
        again = !!refused
        error = refused ? plume.t.quick_failed : ""
        open()
        nameField.forceActiveFocus()
    }
    function state() { return again ? "" + Date.now() : JSON.stringify([nameField.text, box, steps]) }
    function change(i, values) { steps = steps.map((s, k) => k === i ? Object.assign({}, s, values) : s); error = "" }
    function add(name) {
        const other = name === "markAsRead" ? "markAsUnread" : name === "markAsUnread" ? "markAsRead" : ""
        steps = steps.filter(s => s.name !== other).concat([{ name: name, tag: "", folder: "" }])
        error = ""
    }
    function save() {
        error = nameField.text.trim() === "" ? plume.t.quick_name_empty : !steps.length ? plume.t.quick_no_steps
              : steps.some(s => (s.name === "applyTag" && !s.tag) || (s.name === "moveThread" && !s.folder)) ? plume.t.quick_incomplete : ""
        if (error !== "")
            return
        const action = { id: ident, name: nameField.text.trim(), steps: steps }
        close()
        mailrules.saveQuick(box, action)
    }

    component Lab: Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium; color: theme.c.muted }
    component Pick: OComboBox {
        property var picked
        signal chosen(var value)
        onModelChanged: select(picked)
        onPickedChanged: select(picked)
        Component.onCompleted: select(picked)
        onActivated: chosen(currentValue)
    }

    Lab { text: plume.t.quick_name }
    OTextField { id: nameField; objectName: "quickName"; Layout.fillWidth: true; maximumLength: 120; placeholderText: plume.t.quick_name_ph; Accessible.name: plume.t.quick_name; onAccepted: editor.save() }
    Lab { visible: boxPick.visible; text: plume.t.quick_box; Layout.topMargin: 6 }
    Pick {
        id: boxPick
        visible: editor.ident === "" && mail.boxes.length > 0
        Layout.fillWidth: true
        Accessible.name: plume.t.quick_box
        model: [{ text: mail.boxLabel("orneos"), value: "orneos" }].concat(Array.from(mail.boxes).map(b => ({ text: mail.boxLabel(b.key), value: b.key })))
        picked: editor.box
        // the folders and the web's tags are those of one mailbox
        onChosen: value => { if (value !== editor.box) { editor.box = value; editor.steps = editor.steps.map(s => Object.assign({}, s, { folder: "", tag: /^\$label\d$/.test(s.tag) ? s.tag : "" })) } }
    }

    Lab { text: plume.t.quick_steps; Layout.topMargin: 6 }
    Repeater {
        model: editor.steps.length
        GridLayout {
            id: step
            required property int index
            readonly property var s_: editor.steps[index] || ({})
            readonly property bool asks: s_.name === "applyTag" || s_.name === "moveThread"
            Layout.fillWidth: true
            Layout.minimumHeight: 38
            columns: 5
            columnSpacing: 8; rowSpacing: 6
            Text { textFormat: Text.PlainText; Layout.preferredWidth: 16; text: String(step.index + 1); font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.faint }
            RowLayout {
                spacing: 8
                Layout.fillWidth: editor.narrow || !step.asks
                Icon { name: editor.icons[step.s_.name] || "bolt"; size: 17; color: theme.c.muted }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: plume.t["step_" + step.s_.name] || ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: theme.c.text }
            }
            Pick {
                visible: step.asks
                Layout.row: editor.narrow ? 1 : 0; Layout.column: editor.narrow ? 1 : 2; Layout.columnSpan: editor.narrow ? 4 : 1
                Layout.fillWidth: true
                Accessible.name: plume.t["step_" + step.s_.name] || ""
                readonly property string now: String((step.s_.name === "applyTag" ? step.s_.tag : step.s_.folder) || "")
                model: {
                    const all = step.s_.name === "applyTag" ? editor.labels : editor.folders
                    return now === "" || all.some(o => o.value === now) ? all : all.concat([{ text: now, value: now }])
                }
                picked: now
                onChosen: value => editor.change(step.index, step.s_.name === "applyTag" ? { tag: value } : { folder: value })
            }
            OButton {
                Layout.row: 0; Layout.column: 3
                visible: step.index > 0 && editor.last.indexOf(step.s_.name) < 0
                kind: "quiet"; iconName: "arrowUp"; iconSize: 14; implicitWidth: 34; tip: plume.t.rule_up
                onClicked: {
                    const next = editor.steps.slice()
                    next.splice(step.index - 1, 0, next.splice(step.index, 1)[0])
                    editor.steps = next
                }
            }
            OButton {
                Layout.row: 0; Layout.column: 4
                kind: "quiet"; iconName: "close"; iconSize: 12; implicitWidth: 34; tip: plume.t.rule_drop
                onClicked: editor.steps = editor.steps.filter((s, k) => k !== step.index)
            }
        }
    }
    OButton {
        id: addButton
        objectName: "quickAdd"
        visible: !editor.full
        kind: "quiet"; iconName: "plus"; text: plume.t.quick_add
        onClicked: addMenu.open()
        OMenu {
            id: addMenu
            y: addButton.height + 4
            Repeater {
                model: editor.kinds.filter(k => k === "applyTag" || !editor.steps.some(s => s.name === k))
                OMenuItem {
                    required property string modelData
                    text: plume.t["step_" + modelData]; iconName: editor.icons[modelData]
                    onTriggered: editor.add(modelData)
                }
            }
        }
    }
    Text {
        objectName: "quickError"
        visible: editor.error !== ""
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: editor.error
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium
        color: theme.c.danger
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: plume.t.cancel; onClicked: editor.close() },
        OButton { objectName: "quickSave"; kind: "primary"; text: plume.t.save; onClicked: editor.save() }
    ]
}
