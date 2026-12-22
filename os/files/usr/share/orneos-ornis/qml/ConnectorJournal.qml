// The Connectors journal (Settings › Connecteurs › history, or « Tout voir » of an account): each action Ornis, its
// Code mode, a bot or a routine ran in a connected service, by day, never its content. Kept 90 days by the cloud;
// « Effacer » empties it at once.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"

Popup {
    id: dlg
    property var panel
    property int account: 0                 // one account, or 0 for all
    property bool confirmClear: false
    readonly property var c: theme.c
    readonly property var t: app.t
    readonly property var rows: account ? (connectors.journal || []).filter(e => e.account === account) : (connectors.journal || [])

    function openFor(id) {
        account = id || 0
        open()
    }
    function dayOf(ts) {
        const d = new Date(ts * 1000)
        const today = new Date()
        const yesterday = new Date(today.getTime() - 86400000)
        if (d.toDateString() === today.toDateString())
            return t.today
        if (d.toDateString() === yesterday.toDateString())
            return t.yesterday
        return d.toLocaleDateString(Qt.locale(app.lang), "dddd d MMMM")
    }
    onOpened: { confirmClear = false; connectors.loadJournal(account) }
    onClosed: account = 0

    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    padding: 0
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    width: Math.min(620, parent ? parent.width - 32 : 620)
    height: Math.min(640, parent ? parent.height - 32 : 640)
    Overlay.modal: Rectangle { color: dlg.c.scrim }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }
    background: Item {
        RectangularShadow { anchors.fill: jbg; radius: jbg.radius; blur: 40; offset.y: 16; color: dlg.c.shadow }
        Rectangle { id: jbg; anchors.fill: parent; radius: 16; color: dlg.c.overlay; border.width: 1; border.color: dlg.c.overlayLine }
    }

    contentItem: ColumnLayout {
        spacing: 0
        Accessible.role: Accessible.Dialog
        Accessible.name: dlg.t.cx_journal
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 22; Layout.rightMargin: 12; Layout.topMargin: 16; Layout.bottomMargin: 4
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    textFormat: Text.PlainText
                    text: dlg.t.cx_journal
                    font.family: "Schibsted Grotesk"; font.pixelSize: 20; font.weight: Font.DemiBold
                    color: dlg.c.text
                    Accessible.role: Accessible.Heading
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: dlg.t.cx_journal_lead
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: dlg.c.muted
                }
            }
            OButton { Layout.alignment: Qt.AlignTop; kind: "quiet"; iconName: "close"; tip: dlg.t.close; height_: 32; onClicked: dlg.close() }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 22; Layout.rightMargin: 22; Layout.topMargin: 8; Layout.bottomMargin: 8
            spacing: 8
            OComboBox {
                id: which
                Layout.preferredWidth: 260
                model: [{ text: dlg.t.cx_all_accounts, value: 0 }].concat((dlg.panel ? dlg.panel.accounts : [])
                           .map(a => ({ text: a.name + (a.label ? " · " + a.label : ""), value: a.id })))
                currentIndex: Math.max(0, model.findIndex(o => o.value === dlg.account))
                onActivated: index => { dlg.account = model[index].value; connectors.loadJournal(dlg.account) }
            }
            Item { Layout.fillWidth: true }
            OButton {
                visible: !dlg.account && dlg.rows.length > 0
                kind: dlg.confirmClear ? "danger" : "quiet"
                iconName: "trash"
                text: dlg.confirmClear ? dlg.t.cx_clear_sure : dlg.t.cx_clear
                onClicked: {
                    if (dlg.confirmClear) {
                        dlg.confirmClear = false
                        connectors.clearJournal()
                    } else {
                        dlg.confirmClear = true
                    }
                }
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: dlg.c.hairline }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: dlg.rows
            spacing: 2
            topMargin: 6; bottomMargin: 12; leftMargin: 14; rightMargin: 14
            ScrollBar.vertical: ScrollBar {}
            delegate: ColumnLayout {
                id: item
                required property var modelData
                required property int index
                width: list.width - 28
                spacing: 2
                Text {
                    textFormat: Text.PlainText
                    visible: item.index === 0 || dlg.dayOf(dlg.rows[item.index - 1].at) !== dlg.dayOf(item.modelData.at)
                    Layout.topMargin: item.index === 0 ? 4 : 14
                    Layout.leftMargin: 8
                    text: dlg.dayOf(item.modelData.at)
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                    font.capitalization: Font.AllUppercase; font.letterSpacing: 0.4
                    color: dlg.c.muted
                }
                ConnectorJournalRow { Layout.fillWidth: true; entry: item.modelData; panel: dlg.panel }
            }
            footer: Item {
                width: list.width - 28
                implicitHeight: connectors.journalMore ? 52 : 0
                OButton {
                    visible: connectors.journalMore
                    anchors.centerIn: parent
                    kind: "quiet"; text: dlg.t.cx_older
                    onClicked: connectors.moreJournal(dlg.account)
                }
            }
            EmptyState {
                anchors.fill: parent
                visible: dlg.rows.length === 0
                color: "transparent"
                iconName: "history"
                title: dlg.t.cx_journal_empty
                lead: dlg.t.cx_journal_empty_lead
            }
        }
    }
}
