// The aids of Ornis, proposed once (as inbox-aids.js in the browser): what each one does and reads, nothing ticked for the
// person, nothing mandatory; « Plus tard » asks again in a week, the settings change them at any time. Answered here, it is
// answered in the browser too. Who had asked for summaries before finds the reading ticked.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: dialog
    objectName: "aidsDialog"
    property var on: ({})
    property bool answered
    readonly property int count: OrnisMail.aidList.filter(a => on[a[0]]).length
    title: OrnisMail.t("aidsTitle")
    tint: theme.c.famCommunicate
    width: Math.min(600, parent ? parent.width - 32 : 600)
    function propose() { on = ornis.autoSummary ? { read: true } : {}; answered = false; open() }
    function tick(k, v) { const next = Object.assign({}, on); next[k] = v; on = next }
    onClosed: if (!answered) mailornis.later()

    component Tick: AbstractButton {
        id: tick
        property string head
        property string sub
        property string glyph
        checkable: false
        Layout.fillWidth: true
        implicitHeight: row.implicitHeight + (sub ? 24 : 12)
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.role: Accessible.CheckBox
        Accessible.name: head
        Accessible.description: sub
        Accessible.checked: checked
        background: Rectangle {
            radius: 10
            color: tick.hovered && tick.sub ? theme.c.hover : tick.sub ? theme.c.bg : "transparent"
            border.width: tick.visualFocus ? 2 : tick.sub ? 1 : 0
            border.color: tick.visualFocus ? theme.c.saffron : tick.checked ? theme.c.accent : theme.c.hairline
        }
        contentItem: Item {
            RowLayout {
                id: row
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 14; rightMargin: 14 }
                spacing: 12
                Rectangle {
                    Layout.alignment: Qt.AlignTop; Layout.topMargin: 1
                    implicitWidth: 20; implicitHeight: 20; radius: 5
                    color: tick.checked ? theme.c.action : theme.c.field
                    border.width: tick.checked ? 0 : 1; border.color: theme.c.faint
                    Icon { anchors.centerIn: parent; visible: tick.checked; name: "check"; size: 14; color: theme.c.actionText }
                }
                Icon { visible: tick.glyph !== ""; Layout.alignment: Qt.AlignTop; Layout.topMargin: 1; name: tick.glyph; size: 19; color: theme.c.accent }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: tick.head; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold; color: theme.c.text }
                    Text { textFormat: Text.PlainText; visible: tick.sub !== ""; Layout.fillWidth: true; text: tick.sub; wrapMode: Text.Wrap; lineHeight: 1.15; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.muted }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 14
        Image { Layout.preferredWidth: 56; Layout.preferredHeight: 56; source: "../../../orneos/mascot/icon-v1.png"; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(112, 112) }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("aidsLead"); wrapMode: Text.Wrap; lineHeight: 1.2; font.family: "Schibsted Grotesk"; font.pixelSize: 15; color: theme.c.text }
    }
    Tick {
        head: OrnisMail.t("aidsAll")
        checked: dialog.count === OrnisMail.aidList.length
        onClicked: { const v = !checked, next = {}; OrnisMail.aidList.forEach(a => next[a[0]] = v); dialog.on = next }
    }
    Repeater {
        model: OrnisMail.aidList
        Tick {
            required property var modelData
            objectName: "aid_" + modelData[0]
            glyph: modelData[1]
            head: OrnisMail.t("aid_" + modelData[0])
            sub: OrnisMail.t("aid_" + modelData[0] + "_d")
            checked: !!dialog.on[modelData[0]]
            onClicked: dialog.tick(modelData[0], !checked)
        }
    }
    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("aidsPrivacy"); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("aidsLater"); onClicked: dialog.close() },
        OButton {
            objectName: "aidsGo"
            kind: "primary"
            text: dialog.count ? OrnisMail.n("aidsTurnOn", dialog.count) : OrnisMail.t("aidsNone")
            onClicked: { dialog.answered = true; mailornis.setAids(OrnisMail.rules.formatAids(dialog.on)); if (dialog.count) plume.toast(OrnisMail.t("aidsOn")); dialog.close() }
        }
    ]
}
