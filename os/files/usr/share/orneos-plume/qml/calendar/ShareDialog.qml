// A calendar shared: people, groups and teams of the cloud, each to read or to edit, then a page anybody can read (its link,
// the address to subscribe to, the code for a site).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property var cal: ({ id: 0, name: "" })
    readonly property var web: { agenda.web.rev; return cal.id ? agenda.web.calendar(cal.id) : ({ shares: [], pub: "" }) }
    readonly property bool busy: { agenda.web.rev; return agenda.web.working.indexOf("share") >= 0 || agenda.web.working.indexOf("publish") >= 0 }
    property var found: null                 // the people who answer, null: nothing asked
    property bool embed: false
    property var over: null                  // whose rights the menu changes
    signal said(string text)
    width: Math.min(540, parent ? parent.width - 48 : 540)
    tint: theme.c.famOrganize
    title: W.t("shareCal", { n: cal.name })
    function show(c) { cal = c; found = null; embed = false; field.text = ""; agenda.web.again("cals"); open(); field.forceActiveFocus() }
    function copy(text, word) { plume.copyText(text); said(W.t(word)) }
    function kind(s) { return s.type === "group" ? W.t("aGroup") : s.type === "circle" ? W.t("aTeam") : "" }
    Connections {
        target: agenda.web
        function onDone(what, data) {
            if (what === "sharees" && data.text === field.text)
                dialog.found = data.text.trim().length < 2 ? null : Array.from(data.list).filter(x => !dialog.web.shares.some(s => s.type === x.type && s.id === x.id))
        }
        function onFailed(what, sentence) { if (dialog.visible && ["share", "publish", "sharees"].indexOf(what) >= 0) dialog.said(sentence) }
    }

    OTextField {
        id: field
        objectName: "shareField"
        Layout.fillWidth: true
        iconName: "people"
        placeholderText: W.t("sharePh")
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
                onClicked: { agenda.web.share(dialog.cal.id, modelData.href, false); field.text = ""; dialog.found = null }
                background: Rectangle { radius: 8; color: hit.hovered || hit.visualFocus ? theme.c.hover : "transparent" }
                contentItem: WhoRow { name: hit.modelData.name; sub: dialog.kind(hit.modelData) || hit.modelData.sub || ""; type: hit.modelData.type; Icon { name: "plus"; size: 16; color: theme.c.accent } }
            }
        }
        Txt { visible: !!dialog.found && dialog.found.length === 0; Layout.fillWidth: true; Layout.margins: 6; font.pixelSize: 13; color: theme.c.muted; text: W.t("nobodyFound") }
    }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 2
        WhoRow { name: plume.profile.name || ""; sub: W.t("owner") }
        Repeater {
            model: dialog.web.shares || []
            WhoRow {
                id: line
                required property var modelData
                name: modelData.name || modelData.id
                sub: dialog.kind(modelData)
                type: modelData.type
                OButton {
                    height_: 32; text: W.t(line.modelData.write ? "canEdit" : "canRead"); enabled: !dialog.busy
                    onClicked: { dialog.over = line.modelData; rights.parent = this; rights.y = height + 4; rights.x = width - rights.implicitWidth; rights.open() }
                }
            }
        }
        Txt { Layout.fillWidth: true; Layout.topMargin: 4; font.pixelSize: 13; color: theme.c.muted; text: W.t("privateStay") }
    }
    OMenu {
        id: rights
        OMenuItem { text: W.t("canRead"); iconName: dialog.over && !dialog.over.write ? "check" : "eye"; onTriggered: agenda.web.share(dialog.cal.id, dialog.over.href, false) }
        OMenuItem { text: W.t("canEdit"); iconName: dialog.over && dialog.over.write ? "check" : "draft"; onTriggered: agenda.web.share(dialog.cal.id, dialog.over.href, true) }
        OMenuItem { danger: true; text: W.t("unshare"); iconName: "close"; onTriggered: agenda.web.unshare(dialog.cal.id, dialog.over.href) }
    }
    SetRow {
        Layout.fillWidth: true
        label: W.t("publicLink"); sub: W.t("publicLead")
        OSwitch { checked: !!dialog.web.pub; enabled: !dialog.busy; Accessible.name: W.t("publicLink"); onToggled: agenda.web.publish(dialog.cal.id, checked) }
    }
    RowLayout {
        visible: !!dialog.web.pub
        Layout.fillWidth: true
        spacing: 8
        OTextField { Layout.fillWidth: true; readOnly: true; text: dialog.web.pubUrl || ""; Accessible.name: W.t("publicLink"); onActiveFocusChanged: if (activeFocus) selectAll() }
        OButton { kind: "primary"; iconName: "copy"; text: W.t("copy"); onClicked: dialog.copy(dialog.web.pubUrl, "linkCopied") }
    }
    Flow {
        visible: !!dialog.web.pub
        Layout.fillWidth: true
        spacing: 8
        OButton { height_: 32; iconName: "link"; iconSize: 15; text: W.t("copyFeed"); onClicked: dialog.copy(dialog.web.feed, "feedCopied") }
        OButton { height_: 32; iconName: "mail"; iconSize: 15; text: W.t("sendByMail"); onClicked: { dialog.close(); plume.compose(W.mailto([], W.t("shareSubject", { n: dialog.cal.name }), W.t("shareText", { n: dialog.cal.name, u: dialog.web.pubUrl }))) } }
        OButton { height_: 32; iconName: "code"; iconSize: 15; text: W.t("embedCode"); onClicked: { dialog.embed = !dialog.embed; if (dialog.embed) dialog.copy(dialog.web.embed, "codeCopied") } }
    }
    OTextArea { visible: dialog.embed && !!dialog.web.pub; Layout.fillWidth: true; Layout.preferredHeight: 84; readOnly: true; text: dialog.web.embed || ""; Accessible.name: W.t("embedCode") }
    footer: [
        Txt { visible: dialog.busy; text: W.t("savingW"); font.pixelSize: 13; color: theme.c.muted },
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: W.t("done"); onClicked: dialog.close() }
    ]
}
