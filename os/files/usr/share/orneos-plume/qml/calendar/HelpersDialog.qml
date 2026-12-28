// Who looks after my agenda in my place: found by their exact name or address, each to read or to edit.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    readonly property var got: { agenda.web.rev; return visible ? agenda.web.page("helpers") : ({ state: "reading", why: "", list: [] }) }
    readonly property var people: Array.from(got.list)
    readonly property bool busy: agenda.web.working.indexOf("helpers") >= 0
    property var found: null
    property var over: null
    width: Math.min(540, parent ? parent.width - 48 : 540)
    tint: theme.c.famOrganize
    title: W.t("helpers")
    function show() { found = null; field.text = ""; agenda.web.again("helpers"); open(); field.forceActiveFocus() }
    function put(list) { agenda.web.setHelpers(list.map(k => ({ id: k.id, name: k.name || k.id, write: !!k.write }))) }
    Connections {
        target: agenda.web
        enabled: dialog.visible
        function onDone(what, data) {
            if (what === "sharees" && data.text === field.text)
                dialog.found = data.text.trim().length < 2 ? null : Array.from(data.list).filter(k => k.type === "user" && !dialog.people.some(s => s.id === k.id))
        }
    }
    OTextField {
        id: field
        objectName: "helperField"
        Layout.fillWidth: true
        enabled: dialog.got.state === "ready"
        iconName: "people"
        placeholderText: W.t("helperPh")
        Accessible.name: placeholderText
        onTextChanged: { if (text.trim().length < 2) dialog.found = null; seek.restart() }
        Timer { id: seek; interval: 260; onTriggered: if (field.text.trim().length > 1) agenda.web.sharees(field.text) }
    }
    ColumnLayout {
        visible: dialog.found !== null
        Layout.fillWidth: true
        spacing: 2
        Repeater {
            model: dialog.found || []
            AbstractButton {
                id: hit
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: 48
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: { dialog.put(dialog.people.concat([{ id: modelData.id, name: modelData.name, write: true }])); field.text = ""; dialog.found = null }
                background: Rectangle { radius: 8; color: hit.hovered || hit.visualFocus ? theme.c.hover : "transparent" }
                contentItem: WhoRow { name: hit.modelData.name; sub: hit.modelData.sub || ""; Icon { name: "plus"; size: 16; color: theme.c.accent } }
            }
        }
        Txt { visible: !!dialog.found && dialog.found.length === 0; Layout.fillWidth: true; Layout.margins: 6; font.pixelSize: 13; color: theme.c.muted; text: W.t("nobodyFound") }
    }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2
        Txt { visible: dialog.got.state !== "ready" || dialog.people.length === 0; Layout.fillWidth: true; color: theme.c.muted
              text: dialog.got.state === "error" ? dialog.got.why : W.t(dialog.got.state === "ready" ? "helpersNone" : "reading") }
        Repeater {
            model: dialog.people
            WhoRow {
                id: line
                required property var modelData
                name: modelData.name || modelData.id
                OButton {
                    height_: 32; enabled: !dialog.busy; text: W.t(line.modelData.write ? "canEdit" : "canRead")
                    onClicked: { dialog.over = line.modelData; rights.parent = this; rights.y = height + 4; rights.x = width - rights.implicitWidth; rights.open() }
                }
            }
        }
        Txt { Layout.fillWidth: true; Layout.topMargin: 6; font.pixelSize: 13; color: theme.c.muted; text: W.t("helpersSub") }
    }
    OMenu {
        id: rights
        function to(write) { dialog.put(dialog.people.map(k => k.id === dialog.over.id ? { id: k.id, name: k.name, write: write } : k)) }
        OMenuItem { text: W.t("canRead"); iconName: dialog.over && !dialog.over.write ? "check" : "eye"; onTriggered: rights.to(false) }
        OMenuItem { text: W.t("canEdit"); iconName: dialog.over && dialog.over.write ? "check" : "draft"; onTriggered: rights.to(true) }
        OMenuItem { danger: true; text: W.t("remove"); iconName: "close"; onTriggered: dialog.put(dialog.people.filter(k => k.id !== dialog.over.id)) }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: W.t("done"); onClicked: dialog.close() }
    ]
}
