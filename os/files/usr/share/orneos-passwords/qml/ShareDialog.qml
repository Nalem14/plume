// Sharing an entry with other Orneos accounts (a partner, a colleague of the same team): they find it in their
// own Mots de passe, and see each change. Read only, or they may change it too.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var ids: []
    readonly property string entryId: ids.length === 1 ? ids[0] : ""
    property var d: ({})
    property var found: []
    property string asked: ""            // the last search answered: nobody found is said, not left blank
    readonly property var lengths: [{ text: app.t.share_forever, value: 0 }, { text: app.t.share_1, value: 1 }, { text: app.t.share_7, value: 7 },
                                    { text: app.t.share_30, value: 30 }, { text: app.t.share_90, value: 90 }, { text: app.t.share_365, value: 365 }]
    property bool searching: false
    width: Math.min(520, parent ? parent.width - 48 : 520)
    title: ids.length > 1 ? app.plural("share_many", ids.length) : app.t.share_title.replace("%1", d.label || "")

    onOpened: if (!search.activeFocus) search.forceActiveFocus()      // asked from a menu: it took the keyboard back
    function openFor(list) {
        ids = list.filter(i => vault.detail(i).canShare)
        if (!ids.length) return
        d = ids.length === 1 ? vault.detail(ids[0]) : ({})
        asked = ""
        canEdit.checked = false; canShare.checked = false; howLong.currentIndex = 0
        found = []
        search.text = ""
        open()
        search.forceActiveFocus()
    }
    Connections {
        target: vault
        function onRecipientsReady(query, rows) {
            if (query.trim() !== search.text.trim())        // the answer to a search since changed
                return
            const has = (dialog.d.shares || []).map(s => s.user)
            dialog.found = rows.filter(r => has.indexOf(r.id) < 0)
            dialog.searching = false
            dialog.asked = rows.length && !dialog.found.length ? "" : query.trim()
        }
        function onChanged() { if (dialog.opened && dialog.entryId) dialog.d = vault.detail(dialog.entryId) }
        function onDone(what, ok, message) {
            if (what === "recipients") dialog.searching = false
        }
    }
    Timer { id: debounce; interval: 350; onTriggered: { dialog.searching = true; vault.findRecipients(search.text) } }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.share_lead
        wrapMode: Text.WordWrap
        lineHeight: 1.25
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    Text {
        textFormat: Text.PlainText
        visible: !vault.online
        Layout.fillWidth: true
        text: app.t.error_offline_action
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13
        color: theme.c.saffronInk
    }
    OTextField {
        id: search
        Layout.fillWidth: true
        iconName: "search"
        placeholderText: app.t.share_search
        enabled: vault.online
        onTextChanged: { if (text.trim().length >= 2) debounce.restart(); else { debounce.stop(); dialog.searching = false; dialog.found = [] } }
    }
    OSwitch { id: canEdit; text: app.t.share_allow_edit }
    OSwitch { id: canShare; text: app.t.share_allow_share }
    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: app.t.share_for; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text }
        OComboBox { id: howLong; implicitWidth: 190; model: dialog.lengths }
    }
    OrnisThinking { visible: dialog.searching; text: app.t.share_searching }
    Text {
        textFormat: Text.PlainText
        visible: !dialog.searching && dialog.asked.length >= 2 && dialog.asked === search.text.trim() && dialog.found.length === 0
        Layout.fillWidth: true
        text: app.t.share_nobody
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: theme.c.muted
    }
    Repeater {
        model: dialog.found
        AbstractButton {
            id: person
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: 44
            hoverEnabled: true
            // shown under « Partagé avec » at once; the cloud follows (a refusal comes back in a dialog)
            onClicked: { vault.share(dialog.ids, modelData.id, modelData.name || modelData.id, canEdit.checked, canShare.checked, howLong.currentValue || 0); search.text = ""; dialog.found = []; if (dialog.ids.length > 1) dialog.close() }
            background: Rectangle { radius: 8; color: person.hovered ? theme.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                Rectangle {
                    Layout.leftMargin: 8
                    implicitWidth: 30; implicitHeight: 30; radius: 15
                    color: theme.c.tint
                    Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: (w => (w[0][0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase())(String(person.modelData.name || "?").trim().split(/\s+/)); font.family: "Schibsted Grotesk"; font.weight: Font.DemiBold; color: theme.c.tintText }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; text: person.modelData.name; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; text: person.modelData.id; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
                }
                Text { textFormat: Text.PlainText; Layout.rightMargin: 10; text: app.t.share_add; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.accent }
            }
        }
    }

    Text {
        textFormat: Text.PlainText
        visible: (dialog.d.shares || []).length > 0
        Layout.topMargin: 8
        text: app.t.shared_with
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
        color: theme.c.muted
    }
    Repeater {
        model: dialog.d.shares || []
        RowLayout {
            required property var modelData
            Layout.fillWidth: true
            spacing: 10
            Icon { name: "user"; size: 18; color: theme.c.muted }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                Text { Layout.fillWidth: true; text: modelData.name; textFormat: Text.PlainText; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: [modelData.editable ? app.t.share_can_edit : app.t.share_read_only, modelData.shareable ? app.t.share_can_share : "",
                           modelData.until ? app.t.share_until.replace("%1", modelData.until) : ""].filter(x => x).join(" · ")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
                }
            }
            Rectangle {                      // on its way to the cloud
                visible: !!modelData.pending
                implicitWidth: 7; implicitHeight: 7; radius: 3.5
                color: theme.c.saffron
            }
            OButton {
                id: rights
                kind: "quiet"; implicitWidth: 32; iconName: "more"; tip: app.t.share_rights
                enabled: vault.online && String(modelData.id).indexOf("pending-") !== 0
                onClicked: rightsMenu.open()
                OMenu {
                    id: rightsMenu
                    x: rights.width - width; y: rights.height + 4
                    OMenuItem { text: app.t.share_can_edit; iconName: "edit"; switchable: true; on: modelData.editable; onTriggered: vault.changeShare(modelData.id, !modelData.editable, modelData.shareable, modelData.expires) }
                    OMenuItem { text: app.t.share_can_share; iconName: "share"; switchable: true; on: modelData.shareable; onTriggered: vault.changeShare(modelData.id, modelData.editable, !modelData.shareable, modelData.expires) }
                    Rectangle { width: parent.width; height: 1; color: theme.c.hairline }
                    Repeater {
                        model: dialog.lengths
                        OMenuItem {
                            required property var modelData
                            readonly property var share: rights.parent.modelData
                            text: modelData.text
                            iconName: modelData.value === 0 && !share.expires ? "check" : "clock"
                            onTriggered: vault.changeShare(share.id, share.editable, share.shareable, vault.inDays(modelData.value))
                        }
                    }
                }
            }
            OButton { kind: "quiet"; implicitWidth: 32; iconName: "close"; tip: app.t.share_stop; enabled: vault.online && String(modelData.id).indexOf("pending-") !== 0; onClicked: vault.unshare(modelData.id) }
        }
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.t.done; onClicked: dialog.close() }
    ]
}
