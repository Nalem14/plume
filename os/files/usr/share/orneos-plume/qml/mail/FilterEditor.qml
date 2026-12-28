// One filter of the Orneos mailbox: when a message matches (all the conditions, one of them, or every message), then what
// is done with it (inbox-settings.js › filterEditor). Saved at once and closed; what the server refuses comes back here.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: editor
    property var draft: ({})
    property var tests: []
    property var actions: []
    property string operator: "allof"
    property string error
    property bool again                       // refused by the server: nothing of it is saved, whatever was typed
    readonly property bool narrow: width < 520
    readonly property bool every: operator === "true"
    readonly property var folders: opened ? [{ text: plume.t.choose_folder, value: "" }].concat(mailrules.folderChoices("orneos")) : []
    readonly property var labels: opened ? [{ text: plume.t.choose_tag, value: "" }].concat(Array.from(mailrules.tagChoices("orneos", true)).map(x => ({ text: x.text, value: x.value, color: x.number ? theme.c["tag" + x.number] : x.color }))) : []
    guard: true
    tint: theme.c.famCommunicate
    title: draft.id && !draft.fresh ? plume.t.rule_edit : plume.t.rule_new
    width: Math.min(660, parent ? parent.width - 32 : 660)

    function openFor(filter, refused) {
        const f = JSON.parse(JSON.stringify(filter || { operator: "allof", enable: true, tests: [blankTest()], actions: [{ type: "fileinto", mailbox: "" }] }))
        draft = f
        operator = f.operator || "allof"
        tests = f.tests || []
        actions = f.actions || []
        nameField.text = f.name || ""
        again = !!refused
        error = refused ? plume.t.rule_failed : ""
        open()
        nameField.forceActiveFocus()
    }
    function blankTest() { return { id: Date.now(), field: "from", operator: "contains", values: [] } }
    function state() { return again ? "" + Date.now() : JSON.stringify([nameField.text, operator, tests, actions]) }
    function setTest(i, values) { tests = tests.map((x, k) => k === i ? Object.assign({}, x, values) : x); error = "" }
    function setAction(i, value) { actions = actions.map((x, k) => k === i ? value : x); error = "" }
    function setOperator(value) {
        operator = value
        error = ""
        if (value !== "true" && !tests.length)
            tests = [blankTest()]
    }
    function save() {
        const kept = every ? [] : tests.filter(x => x.values && x.values.length)
        if (!every && !kept.length) { error = plume.t.rule_no_test; return }
        if (!actions.length || actions.some(x => (x.type === "fileinto" && !x.mailbox) || (x.type === "addflag" && !x.flag)
                                                 || (x.type === "redirect" && !/^[^\s@]+@[^\s@]+$/.test(x.recipient || "")))) {
            error = plume.t.rule_incomplete
            return
        }
        const f = Object.assign({}, draft, { name: nameField.text.trim(), operator: operator, tests: kept, actions: actions })
        delete f.fresh
        close()
        mailrules.saveFilter(f)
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

    Lab { text: plume.t.rule_name }
    OTextField { id: nameField; objectName: "ruleName"; Layout.fillWidth: true; maximumLength: 120; placeholderText: plume.t.rule_new; Accessible.name: plume.t.rule_name; onAccepted: editor.save() }

    Lab { text: plume.t.rule_when; Layout.topMargin: 6 }
    Item {
        Layout.fillWidth: true
        implicitHeight: scope.implicitHeight
        Segments {
            id: scope
            maximum: parent.width
            label: plume.t.rule_when
            choices: [plume.t.rule_all, plume.t.rule_any, plume.t.rule_every]
            current: ["allof", "anyof", "true"].indexOf(editor.operator)
            onChosen: index => editor.setOperator(["allof", "anyof", "true"][index])
        }
    }
    Repeater {
        model: editor.every ? 0 : editor.tests.length
        GridLayout {
            id: test
            required property int index
            readonly property var x_: editor.tests[index] || ({})
            Layout.fillWidth: true
            columns: editor.narrow ? 3 : 4
            columnSpacing: 8; rowSpacing: 6
            Pick {
                Layout.preferredWidth: 140; Layout.fillWidth: editor.narrow
                Accessible.name: plume.t.rule_when
                model: ["from", "to", "subject"].map(v => ({ text: plume.t["rule_field_" + v], value: v }))
                picked: test.x_.field
                onChosen: value => editor.setTest(test.index, { field: value })
            }
            Pick {
                Layout.preferredWidth: 140; Layout.fillWidth: editor.narrow
                Accessible.name: plume.t.rule_op_contains
                model: ["contains", "is", "matches"].map(v => ({ text: plume.t["rule_op_" + v], value: v }))
                picked: test.x_.operator
                onChosen: value => editor.setTest(test.index, { operator: value })
            }
            OTextField {
                objectName: "ruleValues"
                Layout.row: editor.narrow ? 1 : 0; Layout.column: editor.narrow ? 0 : 2; Layout.columnSpan: editor.narrow ? 3 : 1
                Layout.fillWidth: true
                placeholderText: plume.t.rule_values
                Accessible.name: plume.t.rule_values
                // follows its line (another one was taken off), never what is being typed
                readonly property string now: Array.from(test.x_.values || []).join(", ")
                onNowChanged: if (!activeFocus) text = now
                Component.onCompleted: text = now
                onTextEdited: editor.setTest(test.index, { values: text.split(",").map(v => v.trim()).filter(v => v) })
                onAccepted: editor.save()
            }
            OButton {
                Layout.row: 0; Layout.column: editor.narrow ? 2 : 3
                kind: "quiet"; iconName: "close"; iconSize: 12; implicitWidth: 34; tip: plume.t.rule_drop
                onClicked: editor.tests = editor.tests.filter((x, k) => k !== test.index)
            }
        }
    }
    OButton { visible: !editor.every; kind: "quiet"; iconName: "plus"; text: plume.t.rule_add_test; onClicked: editor.tests = editor.tests.concat([Object.assign(editor.blankTest(), { field: "subject" })]) }

    Lab { text: plume.t.rule_then; Layout.topMargin: 6 }
    Repeater {
        model: editor.actions.length
        GridLayout {
            id: act
            required property int index
            readonly property var x_: editor.actions[index] || ({})
            readonly property bool alone: x_.type === "stop"
            Layout.fillWidth: true
            columns: editor.narrow ? 2 : 3
            columnSpacing: 8; rowSpacing: 6
            Pick {
                Layout.preferredWidth: 220; Layout.fillWidth: editor.narrow || act.alone
                Accessible.name: plume.t.rule_then
                model: ["fileinto", "addflag", "addsystemflag", "redirect", "stop"].map(v => ({ text: plume.t["rule_act_" + v], value: v }))
                picked: act.x_.type
                onChosen: value => editor.setAction(act.index, Object.assign({ id: act.x_.id, type: value }, value === "addsystemflag" ? { flag: "\\Seen" } : {}))
            }
            Pick {
                visible: act.x_.type === "fileinto" || act.x_.type === "addflag" || act.x_.type === "addsystemflag"
                Layout.row: editor.narrow ? 1 : 0; Layout.column: editor.narrow ? 0 : 1; Layout.columnSpan: editor.narrow ? 2 : 1
                Layout.fillWidth: true
                Accessible.name: plume.t["rule_act_" + act.x_.type] || ""
                readonly property string now: String(act.x_.mailbox || act.x_.flag || "")
                // a folder or a tag that is gone stays named, until another one is chosen
                model: {
                    const all = act.x_.type === "fileinto" ? editor.folders : act.x_.type === "addflag" ? editor.labels
                              : [{ text: plume.t.step_markAsRead, value: "\\Seen" }, { text: plume.t.step_markAsFavorite, value: "\\Flagged" }]
                    return now === "" || all.some(o => o.value === now) ? all : all.concat([{ text: now, value: now }])
                }
                picked: now
                onChosen: value => editor.setAction(act.index, Object.assign({}, act.x_, act.x_.type === "fileinto" ? { mailbox: value } : { flag: value }))
            }
            OTextField {
                visible: act.x_.type === "redirect"
                Layout.row: editor.narrow ? 1 : 0; Layout.column: editor.narrow ? 0 : 1; Layout.columnSpan: editor.narrow ? 2 : 1
                Layout.fillWidth: true
                placeholderText: plume.t.rule_email
                Accessible.name: plume.t.rule_email
                readonly property string now: act.x_.recipient || ""
                onNowChanged: if (!activeFocus) text = now
                Component.onCompleted: text = now
                onTextEdited: editor.setAction(act.index, Object.assign({}, act.x_, { recipient: text.trim() }))
                onAccepted: editor.save()
            }
            OButton {
                Layout.row: 0; Layout.column: editor.narrow ? 1 : 2
                kind: "quiet"; iconName: "close"; iconSize: 12; implicitWidth: 34; tip: plume.t.rule_drop
                onClicked: editor.actions = editor.actions.filter((x, k) => k !== act.index)
            }
        }
    }
    OButton { kind: "quiet"; iconName: "plus"; text: plume.t.rule_add_act; onClicked: editor.actions = editor.actions.concat([{ id: Date.now(), type: "addsystemflag", flag: "\\Seen" }]) }

    // every message: what it means for the inbox and for what comes after
    Lab {
        objectName: "ruleNote"
        visible: text !== ""
        text: !editor.every ? "" : [editor.actions.some(x => x.type === "fileinto") ? plume.t.rule_all_moved : "",
                                    editor.actions.some(x => x.type === "stop") ? plume.t.rule_all_stop : ""].filter(x => x).join(" ")
    }
    Text {
        objectName: "ruleError"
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
        OButton { objectName: "ruleSave"; kind: "primary"; text: plume.t.save; onClicked: editor.save() }
    ]
}
