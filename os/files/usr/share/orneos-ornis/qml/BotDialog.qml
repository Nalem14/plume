// Create or edit a Code-mode bot: face, title, description, folder, SOUL, skills. « Importer un bot… » fills the same
// window from a .ornisbot (ornis_bots.inspect_archive): the person names the new bot, reads what comes with it, then
// imports; nothing is written before.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

ODialog {
    guard: true
    id: dlg
    function fileUrl(path) {               // spaces, « # » and Windows paths too
        if (!path) return ""
        const p = String(path).replace(/\\/g, "/")
        return (p.startsWith("/") ? "file://" : "file:///") + p.split("/").map(encodeURIComponent).join("/").replace(/^([A-Za-z])%3A/, "$1:")
    }
    property string botId: ""
    property bool creating: botId === ""
    property string importPath: ""           // a .ornisbot being imported
    property var imported: ({})              // what it holds
    property bool importing: importPath !== ""
    title: importing ? app.t.bots_import_title : creating ? app.t.bots_new : app.t.bots_edit
    width: Math.min(560, Overlay.overlay ? Overlay.overlay.width - 48 : 560)
    height: Math.min(640, Overlay.overlay ? Overlay.overlay.height - 48 : 640)

    property string shape: "hexagon"
    property string color: "#7C5CFF"
    property bool lockFace: false
    property string accessory: ""          // what it wears in the Atelier
    property bool advanced: false

    function randomizeFace() {
        const f = bots.randomFace()
        shape = f.shape; color = f.color
        lockFace = true   // keep this look until the person picks another
    }
    function openNew() {
        botId = ""; importPath = ""; imported = ({}); titleField.text = ""; badgeField.text = ""; descField.text = ""; folderField.text = ""
        soulField.text = ""
        idField.text = Qt.binding(() => dlg.slug(titleField.text))
        // the face follows the name as it is typed, until a shape, a colour or a model is chosen
        const f = bots.faceFor("bot"); shape = f.shape; color = f.color; lockFace = false
        advanced = false
        skillList.model = bots.skills("")
        open()
        titleField.forceActiveFocus()
    }
    // « Équipe Rédac » → equipe-redac (accents kept as letters, as the groups)
    function slug(text) {
        return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
               .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40)
    }
    function useTemplate(t) {
        titleField.text = t.title; descField.text = t.description; soulField.text = t.soul
        shape = t.face.shape; color = t.face.color; lockFace = true
        advanced = true
    }
    function useImport(path) {
        const info = bots.inspectBot(path)
        if (!info || !info.title) return
        imported = info
        importPath = path
        titleField.text = info.title; badgeField.text = info.badge || ""; descField.text = info.description || ""
        soulField.text = info.soul || ""
        shape = info.face.shape; color = info.face.color; lockFace = true
        advanced = info.kind !== "backup"         // someone else's bot: its SOUL in sight before importing
        titleField.forceActiveFocus(); titleField.selectAll()
    }
    // « une routine|%1 routines »
    function plural(text, n) {
        const p = String(text).split("|")
        return (n === 1 ? p[0] : (p[1] || p[0])).replace("%1", n)
    }
    function importSummary() {
        const i = imported, t = app.t, parts = []
        if (i.skills && i.skills.length) parts.push(dlg.plural(t.bots_import_skills, i.skills.length))
        if (i.routines && i.routines.length) parts.push(dlg.plural(t.bots_import_routines, i.routines.length))
        if (i.memory) parts.push(dlg.plural(t.bots_import_memory, i.memory))
        if (i.history) parts.push(dlg.plural(t.bots_import_history, i.history))
        if (i.workspace_files) parts.push(dlg.plural(t.bots_import_workspace, i.workspace_files))
        return parts.length ? t.bots_import_has.replace("%1", parts.join(", ")) : t.bots_import_soul_only
    }
    function openEdit(id) {
        botId = id; importPath = ""; imported = ({})
        const row = bots.list.concat(bots.hidden).find(b => b.id === id) || bots.current
        titleField.text = (row && row.title) || id
        descField.text = (row && row.description) || ""
        badgeField.text = (row && row.badge) || ""
        folderField.text = (row && row.folder) || ""
        soulField.text = bots.soul(id)
        const f = (row && row.face) || {}
        shape = f.shape || "hexagon"; color = f.color || "#7C5CFF"; lockFace = !!f.locked
        accessory = (row && row.accessory) || ""
        advanced = false
        skillList.model = bots.skills(id)
        open()
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 14
        BotFace { face: ({ shape: dlg.shape, color: dlg.color }); size: 52 }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            Text {
                textFormat: Text.PlainText
                text: importing ? (imported.kind === "backup" ? app.t.bots_import_sub_backup : app.t.bots_import_sub)
                    : creating ? app.t.bots_new_sub : app.t.bots_edit_sub.replace("%1", titleField.text || botId)
                wrapMode: Text.Wrap; Layout.fillWidth: true
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
            }
        }
    }

    Flow {                               // starting points: a role, a face and a SOUL, all editable
        visible: dlg.creating && !dlg.importing
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: dlg.creating ? bots.templates() : []
            AbstractButton {
                id: tpl
                required property var modelData
                implicitHeight: 30
                implicitWidth: tplRow.implicitWidth + 18
                hoverEnabled: true
                onClicked: dlg.useTemplate(modelData)
                Accessible.name: modelData.title + ", " + modelData.description
                ToolTip.text: modelData.description; ToolTip.delay: 400; ToolTip.visible: hovered
                background: Rectangle { radius: 15; color: tpl.hovered ? theme.c.hover : "transparent"
                                        border.width: 1; border.color: titleField.text === tpl.modelData.title ? theme.c.accentLine : theme.c.line }
                contentItem: Item {
                    Row {
                        id: tplRow
                        anchors.centerIn: parent
                        spacing: 6
                        BotFace { anchors.verticalCenter: parent.verticalCenter; face: tpl.modelData.face; size: 16 }
                        Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: tpl.modelData.title
                               font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium; color: theme.c.text }
                    }
                }
            }
        }
        AbstractButton {                 // a bot exported elsewhere (.ornisbot)
            id: importBtn
            implicitHeight: 30
            implicitWidth: importRow.implicitWidth + 18
            hoverEnabled: true
            // from this computer, or from Ornis/Bots in the cloud (where « Exporter › Dans le cloud » writes)
            onClicked: app.connected ? importMenu.openAt(importBtn, 0, importBtn.height + 4) : openDialog.open()
            Accessible.name: app.t.bots_import
            background: Rectangle { radius: 15; color: importBtn.hovered ? theme.c.hover : "transparent"
                                    border.width: 1; border.color: theme.c.line }
            contentItem: Item {
                Row {
                    id: importRow
                    anchors.centerIn: parent
                    spacing: 6
                    Icon { anchors.verticalCenter: parent.verticalCenter; name: "import"; size: 14; color: theme.c.muted }
                    Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: app.t.bots_import
                           font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium; color: theme.c.text }
                }
            }
        }
    }
    OMenu {
        id: importMenu
        function openAt(item, px, py) {
            const p = item.mapToItem(Overlay.overlay, px, py)
            x = Math.min(p.x, Overlay.overlay.width - implicitWidth - 8)
            y = Math.min(p.y, Overlay.overlay.height - implicitHeight - 8)
            open()
        }
        parent: Overlay.overlay
        OMenuItem { text: app.t.bots_import_local; iconName: "folder"; onTriggered: openDialog.open() }
        OMenuItem { text: app.t.bots_import_cloud; iconName: "cloud"; onTriggered: cloudPicker.openList() }
    }
    BotCloudPicker {
        id: cloudPicker
        objectName: "botCloudPicker"
        onPicked: path => dlg.useImport(path)
    }
    FileDialog {
        id: openDialog
        fileMode: FileDialog.OpenFile
        nameFilters: [app.t.bots_file_filter + " (*.ornisbot)"]
        onAccepted: dlg.useImport(app.localPath(selectedFile))
    }

    Rectangle {                          // what the file brings: read before anything is written
        visible: dlg.importing
        Layout.fillWidth: true
        implicitHeight: importCol.implicitHeight + 20
        radius: 10
        color: "transparent"
        border.width: 1; border.color: theme.c.line
        ColumnLayout {
            id: importCol
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10 }
            spacing: 4
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: dlg.importing ? dlg.importSummary() : ""
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text
            }
            Repeater {
                model: dlg.importing ? (dlg.imported.routines || []) : []
                Text {
                    textFormat: Text.PlainText
                    required property var modelData
                    Layout.fillWidth: true
                    text: "· " + modelData.title + " — " + modelData.scheduleLabel
                          + (modelData.kind === "script" ? "\n   $ " + modelData.text : "")
                    wrapMode: Text.Wrap
                    font.family: modelData.kind === "script" ? "JetBrains Mono" : "Schibsted Grotesk"
                    font.pixelSize: 12; color: theme.c.muted
                }
            }
            Text {
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: app.t.bots_import_safe
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: theme.c.muted
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Text {
            textFormat: Text.PlainText
            Layout.fillWidth: true
            text: app.t.bots_face
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        OButton {
            kind: "quiet"; iconName: "dice"; iconSize: 15; height_: 26
            tip: app.t.bots_face_random
            onClicked: dlg.randomizeFace()
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: bots.shapes()
            Rectangle {
                required property string modelData
                width: 34; height: 34; radius: 8
                color: "transparent"
                border.width: dlg.shape === modelData ? 2 : 1
                border.color: dlg.shape === modelData ? theme.c.saffron : theme.c.line
                Accessible.role: Accessible.Button
                Accessible.name: app.t["bot_bird_" + modelData] || modelData
                BotFace {
                    anchors.centerIn: parent
                    face: ({ shape: modelData, color: dlg.color }); size: 26
                }
                MouseArea {
                    id: birdArea
                    anchors.fill: parent; hoverEnabled: true
                    onClicked: { dlg.shape = modelData; dlg.lockFace = true }
                }
                ToolTip.visible: birdArea.containsMouse
                ToolTip.text: app.t["bot_bird_" + modelData] || ""
                ToolTip.delay: 400
            }
        }
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: bots.colors()
            Rectangle {
                required property string modelData
                width: 22; height: 22; radius: 11
                color: modelData
                border.width: dlg.color === modelData ? 3 : 0
                border.color: theme.c.text            // the chosen one: a ring that shows on both themes
                MouseArea { anchors.fill: parent; onClicked: { dlg.color = modelData; dlg.lockFace = true } }
            }
        }
    }

    // what it wears in the Atelier (also chosen from its quick card there)
    RowLayout {
        visible: !dlg.creating && !dlg.importing
        Layout.fillWidth: true
        spacing: 8
        Text {
            textFormat: Text.PlainText
            text: app.t.atelier_accessory
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        OComboBox {
            id: accBox
            Layout.fillWidth: true
            model: bots.accessories().map(a => ({ value: a, text: app.t["atelier_acc_" + (a || "none")] || a }))
            textRole: "text"
            valueRole: "value"
            currentIndex: Math.max(0, bots.accessories().indexOf(dlg.accessory))
            onActivated: dlg.accessory = currentValue
        }
    }

    OTextField {
        id: titleField
        Layout.fillWidth: true
        placeholderText: app.t.bots_title_ph
        onTextChanged: if (!dlg.lockFace && creating) {
            const f = bots.faceFor(text || "bot"); dlg.shape = f.shape; dlg.color = f.color
        }
    }
    OTextField {                               // « Secrétaire »: shown as a badge next to the name
        id: badgeField
        Layout.fillWidth: true
        maximumLength: 30
        placeholderText: app.t.bots_badge_ph
    }
    OTextField {
        id: idField
        visible: creating && !importing          // an import takes its id from the name (another one if taken)
        Layout.fillWidth: true
        placeholderText: app.t.bots_id_ph
        text: dlg.slug(titleField.text)
    }
    OTextArea {
        id: descField
        Layout.fillWidth: true
        Layout.preferredHeight: Math.max(72, implicitHeight)     // grows with the role: the dialog scrolls, never the text cut
        placeholderText: app.t.bots_desc_ph
    }
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        OTextField {
            id: folderField
            Layout.fillWidth: true
            placeholderText: app.t.bots_folder_ph
        }
        OButton {
            kind: "quiet"; iconName: "folder"; iconSize: 15; height_: 34
            tip: app.t.bots_folder_pick
            onClicked: folderPick.open()
        }
        OButton {
            visible: folderField.text !== ""
            kind: "quiet"; iconName: "close"; iconSize: 14; height_: 34
            tip: app.t.bots_folder_clear
            onClicked: folderField.text = ""
        }
    }
    FolderDialog {
        id: folderPick
        title: app.t.bots_folder_pick
        currentFolder: dlg.fileUrl(folderField.text)
        onAccepted: folderField.text = app.localPath(selectedFolder)
    }

    AbstractButton {
        Layout.fillWidth: true
        implicitHeight: 36
        onClicked: dlg.advanced = !dlg.advanced
        contentItem: Text {
            textFormat: Text.PlainText
            text: (dlg.advanced ? "▾ " : "▸ ") + app.t.bots_advanced
            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
            color: theme.c.accent; verticalAlignment: Text.AlignVCenter
        }
    }
    ColumnLayout {
        visible: dlg.advanced
        Layout.fillWidth: true
        spacing: 8
        Text {
            textFormat: Text.PlainText
            text: "SOUL.md"
            font.family: "JetBrains Mono"; font.pixelSize: 11; color: theme.c.muted
        }
        OTextArea {
            id: soulField
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(140, implicitHeight)
            font.family: "JetBrains Mono"; font.pixelSize: 12
        }
        Text {
            textFormat: Text.PlainText
            visible: !dlg.importing
            text: app.t.bots_skills
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; color: theme.c.muted
        }
        ListView {
            id: skillList
            visible: !dlg.importing
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(140, contentHeight)
            clip: true
            model: []
            delegate: RowLayout {
                required property var modelData
                width: skillList.width
                spacing: 8
                OSwitch {
                    visible: !modelData.owned
                    checked: modelData.on
                    onToggled: {
                        skillList.model = skillList.model.map(s => Object.assign({}, s,
                            s.name === modelData.name ? { on: checked } : {}))
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: modelData.name + (modelData.owned ? " · " + app.t.bots_skill_owned : "")
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.text
                }
            }
        }
        OButton {
            visible: !creating
            kind: "quiet"
            text: app.t.bots_open_memory
            onClicked: {
                const path = bots.memoryPath(botId)
                if (path) app.openFolder(path)
            }
        }
    }

    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: app.t.cancel; onClicked: dlg.close() },
        OButton {
            kind: "primary"
            text: importing ? app.t.bots_import_go : creating ? app.t.bots_create : app.t.save
            onClicked: {
                if (importing) {
                    const fields = { id: dlg.slug(idField.text || titleField.text), title: titleField.text,
                                     description: descField.text, badge: badgeField.text, folder: folderField.text,
                                     soul: soulField.text, shape: dlg.shape, color: dlg.color }
                    bots.importBot(dlg.importPath, fields)
                    dlg.close()
                } else if (creating) {
                    const id = dlg.slug(idField.text || titleField.text)
                    const created = bots.create(id, titleField.text, descField.text, folderField.text)
                    if (created && created.id) {
                        if (soulField.text.trim()) bots.setSoul(created.id, soulField.text)
                        // a face chosen (or a model's) is kept; one from the name follows a later rename
                        const fields = { enabled_skills: skillList.model.filter(s => !s.owned && s.on).map(s => s.name),
                                         badge: badgeField.text }
                        if (dlg.lockFace) Object.assign(fields, { shape: dlg.shape, color: dlg.color, lock_face: true })
                        bots.update(created.id, fields)
                        dlg.close()
                    }
                } else {
                    const saved = bots.update(botId, {
                        title: titleField.text, badge: badgeField.text, description: descField.text, folder: folderField.text,
                        shape: dlg.shape, color: dlg.color, lock_face: dlg.lockFace,
                        enabled_skills: skillList.model.filter(s => !s.owned && s.on).map(s => s.name)
                    })
                    if (!saved || !saved.id) return
                    if ((saved.accessory || "") !== dlg.accessory) bots.setAccessory(botId, dlg.accessory)
                    bots.setSoul(botId, soulField.text)
                    dlg.close()
                }
            }
        }
    ]
}
