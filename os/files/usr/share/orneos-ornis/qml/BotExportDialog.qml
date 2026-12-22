// Export a bot to a .ornisbot: « Modèle » (who it is, its skills and routines: to give to someone) or « Sauvegarde »
// (its memory too, and if asked its past turns and its own workspace: to move it to another computer). What it was
// allowed to do, its folder and the Trousseau never go in the file (ornis_bots.export_bot).
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

ODialog {
    id: dlg
    property var bot: ({})
    property var info: ({})
    property string kind: "template"
    title: app.t.bots_export_title.replace("%1", bot.title || bot.id || "")
    width: Math.min(520, Overlay.overlay ? Overlay.overlay.width - 48 : 520)

    function openFor(b) {
        bot = b
        info = bots.exportInfo(b.id)
        kind = "template"
        historySwitch.checked = false
        workspaceSwitch.checked = false
        open()
    }
    function plural(text, n) {
        const p = String(text).split("|")
        return (n === 1 ? p[0] : (p[1] || p[0])).replace("%1", n)
    }
    function sizeLabel(n) {
        return app.sizeText(n)
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.bots_export_sub
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
    }

    Repeater {
        model: [
            { key: "template", title: app.t.bots_export_template, text: app.t.bots_export_template_sub },
            { key: "backup", title: app.t.bots_export_backup, text: app.t.bots_export_backup_sub }
        ]
        AbstractButton {
            id: choice
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: choiceCol.implicitHeight + 22
            hoverEnabled: true
            checkable: false
            onClicked: dlg.kind = modelData.key
            Accessible.role: Accessible.RadioButton
            Accessible.checked: dlg.kind === modelData.key
            Accessible.name: modelData.title + ", " + modelData.text
            background: Rectangle {
                radius: 10
                color: choice.hovered ? theme.c.hover : "transparent"
                border.width: dlg.kind === choice.modelData.key ? 2 : 1
                border.color: dlg.kind === choice.modelData.key ? theme.c.accent : theme.c.line
            }
            contentItem: Item {
                ColumnLayout {
                    id: choiceCol
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                              leftMargin: 14; rightMargin: 14 }
                    spacing: 3
                    Text {
                        textFormat: Text.PlainText
                        text: choice.modelData.title
                        font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: choice.modelData.text
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
                    }
                }
            }
        }
    }

    ColumnLayout {
        visible: dlg.kind === "backup"
        Layout.fillWidth: true
        spacing: 6
        RowLayout {                          // only what it has: no « 0 échanges » to switch on
            Layout.fillWidth: true
            visible: (dlg.info.history || 0) > 0
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: dlg.plural(app.t.bots_export_history, dlg.info.history || 0)
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text
            }
            OSwitch { id: historySwitch }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: !!dlg.info.own_workspace && (dlg.info.workspace_files || 0) > 0
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: dlg.plural(app.t.bots_export_workspace, dlg.info.workspace_files || 0)
                      .replace("%2", dlg.sizeLabel(dlg.info.workspace_size || 0))
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text
            }
            OSwitch { id: workspaceSwitch }
        }
        Text {
            textFormat: Text.PlainText
            visible: !dlg.info.own_workspace
            Layout.fillWidth: true
            text: app.t.bots_export_workspace_elsewhere
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
        }
    }

    Text {
        textFormat: Text.PlainText
        Layout.fillWidth: true
        text: app.t.bots_export_never
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
    }

    FileDialog {
        id: saveDialog
        fileMode: FileDialog.SaveFile
        nameFilters: [app.t.bots_file_filter + " (*.ornisbot)"]
        defaultSuffix: "ornisbot"
        currentFile: bots.exportUrl((dlg.bot.title || dlg.bot.id || "bot")
                                    + (dlg.kind === "backup" ? " (" + app.t.bots_export_backup + ")" : ""))
        onAccepted: {
            bots.exportTo(dlg.bot.id, app.localPath(selectedFile), dlg.kind,
                          dlg.kind === "backup" && historySwitch.checked,
                          dlg.kind === "backup" && workspaceSwitch.checked && workspaceSwitch.visible)
            dlg.close()
        }
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: app.t.cancel; onClicked: dlg.close() },
        OButton {                        // into Ornis/Bots of the Drive: found again from any computer
            visible: app.connected
            iconName: "cloud"; text: app.t.bots_export_cloud
            onClicked: {
                bots.exportToCloud(dlg.bot.id, dlg.kind, dlg.kind === "backup" && historySwitch.checked,
                                   dlg.kind === "backup" && workspaceSwitch.checked && workspaceSwitch.visible)
                dlg.close()
            }
        },
        OButton { kind: "primary"; iconName: "export"; text: app.t.bots_export_go; onClicked: saveDialog.open() }
    ]
}
