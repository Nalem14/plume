// The message box: Enter sends, Shift+Enter goes to the line (or Ctrl+Enter sends, per the settings); while Ornis
// writes, Stop. Up in an empty box edits my last question. Under the text, one toolbar, as in other harnesses:
// « + », the mode (Agent, Plan, Objectif, Recherche; Shift+Tab goes round them), « Réflexion », the conversation's project;
// on the right where Ornis acts (this computer, its permissions), the context gauge, the microphone and Send. The same
// frame, order, colours and buttons as Code, the groups and Ornis on the web (MessageFrame, ToolbarChip, SendButton…).
// Files for Ornis to read: the "+" (this computer or the Drive), Ctrl+V of an image or of copied files, or a drop
// anywhere on the conversation (Conversation.qml). Each shows above the text, a vignette or a pill, and leaves with
// its cross; they upload at once, so sending never waits for them.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

MessageFrame {
    id: box
    readonly property var c: theme.c
    // while Ornis answers, a written message waits for the reply (chat.later), as in Claude Code: no goal, no edit
    readonly property bool queueing: chat.occupied && input.text.trim() !== "" && !chat.workMode && !editingId
    readonly property bool canSend: (input.text.trim() !== "" || chat.attachments.length > 0) && !chat.occupied || queueing
    readonly property bool enterSends: app.prefs.enter_sends !== false
    // Échap is for the box first: its suggestions, the dictation, the question being changed
    readonly property bool takesEscape: slashPopup.opened || mentionPopup.opened || chat.voice.recording || editingId !== ""
    property string editingId: ""        // my question being changed (Ornis answers again from there)
    property string before: ""           // what was being typed when « Modifier » took the box: back once it is done
    signal typed(string text)            // for the conversation's draft (never a question being changed)
    property int mentionStart: -1        // index of the active '@' in input.text, or -1
    property int mentionIndex: 0
    property int slashStart: -1          // index of the active '/' at the start of input.text, or -1
    property int slashIndex: 0
    signal commandsRequested()
    signal connectorsRequested()          // Settings › Connecteurs
    signal editLastRequested()
    signal workRequested(string text)    // Work mode: the view shows what the job takes, then starts it
    signal workspacePickRequested()
    signal projectCreateRequested()       // « Nouveau projet… » of the project chip
    readonly property bool planMode: chat.uiMode === "plan"
    readonly property bool jobLocked: !!chat.currentJob.session          // a goal's conversation stays one
    readonly property bool roomy: width >= 640
    readonly property bool tight: width < 460            // a panel: icons, and « Projet » in « + »
    lit: input.activeFocus || dictation.on
    dashed: chat.ephemeral
    implicitHeight: dictation.on ? dictation.implicitHeight : Math.min(240, Math.max(44, input.implicitHeight)) + toolbar.implicitHeight + 8 + (files.visible ? files.implicitHeight + 10 : 0)

    // Agent → Plan → Objectif → Recherche (paid modes skipped on a free plan) → Agent
    function cycleMode() {
        if (jobLocked) return
        const order = ["agent", "plan"].concat(chat.workEstimate.allowed === false ? [] : ["goal", "research"])
        const at = order.indexOf(chat.uiMode)
        chat.setUiMode(order[(at + 1) % order.length])
    }
    function pickMode(mode) {
        if (mode === "code") { win.startCode(); return }     // its own view: a folder of the computer, kept here
        if ((mode === "goal" || mode === "research") && chat.workEstimate.allowed === false) {
            win.showWorkPlans(mode === "goal" ? "work" : "research")
            return
        }
        chat.setUiMode(mode)
        input.forceActiveFocus()
    }
    function openModes() {
        const at = modeBtn.mapToItem(box, 0, 0)
        modeMenu.x = at.x
        modeMenu.y = at.y - modeMenu.implicitHeight - 6
        modeMenu.open()
    }
    function openEnvironment() {         // where Ornis acts, and with which permissions: a menu, the window behind it
        const at = envBtn.mapToItem(box, 0, 0)
        envMenu.x = Math.max(0, at.x + envBtn.width - envMenu.implicitWidth)
        envMenu.y = at.y - envMenu.implicitHeight - 6
        envMenu.open()
    }
    function showContext() { contextGauge.openDetails() }
    function openProjects() {
        const at = (projectBtn.visible ? projectBtn : plus).mapToItem(box, 0, 0)
        projectMenu.x = at.x
        projectMenu.y = at.y - projectMenu.implicitHeight - 6
        projectMenu.open()
    }

    function focusInput() { input.forceActiveFocus() }
    function send() {
        if (!canSend) return
        if (queueing) { if (chat.send(input.text)) input.text = ""; return }
        if (chat.workMode && !editingId) {
            if (input.text.trim() === "") return
            box.workRequested(input.text)    // the box is emptied once the job is started
            return
        }
        if (editingId) {
            const changed = input.text
            const id = editingId
            cancelEdit()
            chat.edit(id, changed)
        } else if (chat.send(input.text)) input.text = ""      // refused (a file that did not go up): it stays
    }
    function text() { return input.text }
    function setText(value) { input.text = value || ""; input.cursorPosition = input.length }
    function startEdit(message) {
        if (!editingId) before = input.text
        editingId = message.id
        setText(message.content)
        input.forceActiveFocus()
    }
    function cancelEdit() {
        if (!editingId) return
        editingId = ""
        setText(before)
        before = ""
    }
    function insert(text) {
        if (!text) return
        const sep = input.text && !/\s$/.test(input.text) ? " " : ""
        input.insert(input.cursorPosition, sep + text + " ")
        input.forceActiveFocus()
    }
    function attachFromComputer() { picker.open() }
    function attachFromDrive() { drive.openAt("/") }

    function updateMentions() {
        const before = input.text.slice(0, input.cursorPosition)
        const sm = before.match(/^\s*\/([^\s/]*)$/)
        if (sm) {
            box.slashStart = before.indexOf("/")
            box.slashIndex = 0
            box.mentionStart = -1
            if (mentionPopup.opened) mentionPopup.close()
            chat.searchSlashes(sm[1] || "")
            if (!slashPopup.opened) slashPopup.open()
            return
        }
        box.slashStart = -1
        if (slashPopup.opened) slashPopup.close()
        const m = before.match(/(?:^|\s)@([^\s@]*)$/)
        if (!m) {
            box.mentionStart = -1
            if (mentionPopup.opened) mentionPopup.close()
            return
        }
        box.mentionStart = before.lastIndexOf("@")
        box.mentionIndex = 0
        chat.searchMentions(m[1] || "")
        if (!mentionPopup.opened) mentionPopup.open()
    }

    function openSlashes() {
        input.forceActiveFocus()
        if (!/^\s*\/[^\s/]*$/.test(input.text.slice(0, input.cursorPosition))) {
            input.text = "/" + input.text.replace(/^\s+/, "")
            input.cursorPosition = 1
        }
        updateMentions()
    }

    function applySlash(item) {
        if (!item) return
        if (box.slashStart >= 0 && input.cursorPosition >= box.slashStart) {
            input.remove(box.slashStart, input.cursorPosition)
        }
        box.slashStart = -1
        slashPopup.close()
        const k = item.kind || ""
        if (k === "mode_plan" || k === "mode_agent" || k === "mode_goal" || k === "mode_research") {
            box.pickMode(k.slice(5))
        } else if (k === "mode_code") {
            win.startCode()                  // the Code mode: Ornis works in a folder of the computer
        } else if (k === "commands") {
            box.commandsRequested()            // « Mes commandes »: create, change, delete the user's own
        } else if (k === "compact") {
            chat.compact()
        } else if (k === "new") {
            win.newChat()
        } else if (k === "undo") {
            app.undoLastLocalChange()
        } else if (k === "skill" || k === "mcp") {
            chat.addLink({ kind: k, label: item.label.replace(/^\//, ""), value: item.value, icon: k === "mcp" ? "devices" : "sparkle" })
        } else if (item.value) {
            input.insert(input.cursorPosition, item.value)
        }
        input.forceActiveFocus()
    }

    function openMentions() {
        input.forceActiveFocus()
        const before = input.text.slice(0, input.cursorPosition)
        if (!/(?:^|\s)@[^\s@]*$/.test(before)) {
            const sep = before && !/\s$/.test(before) ? " " : ""
            input.insert(input.cursorPosition, sep + "@")
        }
        updateMentions()
    }

    function applyMention(item) {
        if (!item) return
        if (box.mentionStart >= 0 && input.cursorPosition >= box.mentionStart) {
            input.remove(box.mentionStart, input.cursorPosition)
        }
        box.mentionStart = -1
        mentionPopup.close()
        const k = item.kind || ""
        if (k === "action_local_file") {
            box.attachFromComputer()
        } else if (k === "action_workspace") {
            box.workspacePickRequested()
        } else if (k === "action_drive") {
            box.attachFromDrive()
        } else if (k === "action_screenshot") {
            chat.captureScreenshot()
        } else if (k === "cloud_local") {
            chat.addFiles([item.value])
        } else if (k === "cloud_remote") {
            chat.addCloudFiles([{ path: item.value, name: item.label, size: item.size || 0, file_id: item.file_id || "" }])
        } else if (k === "local_file" || k === "local_folder") {
            if (k === "local_file" && app.prefs.local_tools === false && item.attachable) chat.addFiles([item.value])
            else chat.addLink({ kind: k, label: item.label, value: item.value, icon: k === "local_folder" ? "folder" : "note" })
        } else if (item.value) {
            input.insert(input.cursorPosition, item.value)
        }
        input.forceActiveFocus()
    }

    function openCamera() {              // loaded on the first use: a build without QtMultimedia never loads it
        cameraLoader.active = true
        if (cameraLoader.item) cameraLoader.item.open()
    }
    Loader {
        id: cameraLoader
        active: false
        source: "CameraDialog.qml"
        onLoaded: item.open()
    }
    Connections {
        target: cameraLoader.item
        ignoreUnknownSignals: true
        function onTaken(path) { chat.addFiles([path]); input.forceActiveFocus() }
    }

    function openPlus() {                // above « + » (an OMenu is a Popup: placed in the composer, then opened)
        const at = plus.mapToItem(box, 0, 0)
        attachMenu.x = at.x
        attachMenu.y = at.y - attachMenu.implicitHeight - 6
        attachMenu.open()
    }
    function enter(event) {
        if (slashPopup.opened && chat.slashes.length > 0) {
            box.applySlash(chat.slashes[Math.min(box.slashIndex, chat.slashes.length - 1)])
            event.accepted = true
            return
        }
        if (mentionPopup.opened && chat.mentions.length > 0) {
            box.applyMention(chat.mentions[Math.min(box.mentionIndex, chat.mentions.length - 1)])
            event.accepted = true
            return
        }
        const ctrl = event.modifiers & Qt.ControlModifier
        const shift = event.modifiers & Qt.ShiftModifier
        if (shift || (!enterSends && !ctrl)) { event.accepted = false; return }
        send()
        event.accepted = true
    }

    DictationBar { id: dictation; anchors.fill: parent; onEnded: input.forceActiveFocus() }
    ColumnLayout {
        anchors.fill: parent
        visible: !dictation.on
        spacing: 0

        Flow {                               // the files of the message, above the text
            id: files
            visible: chat.attachments.length > 0 || chat.links.length > 0 || !!chat.about.label
            Layout.fillWidth: true
            Layout.leftMargin: 10; Layout.rightMargin: 10; Layout.topMargin: 10
            spacing: 8
            Repeater {
                model: chat.attachments
                AttachmentChip {
                    required property var modelData
                    name: modelData.name; kind: modelData.kind; thumb: modelData.thumb; state_: modelData.state
                    removable: true
                    onRemoveRequested: { chat.removeFile(modelData.key); input.forceActiveFocus() }
                }
            }
            LinkBadge {                      // what Plume has open beside (a message, an event): goes with the question
                visible: !!chat.about.label
                label: chat.about.label || ""
                iconName: chat.about.icon || "link"
                tip: app.t.about_tip
                objectName: "aboutBadge"
                small: chat.about.small || ""
                face: chat.about.face || null
                faceView: chat.faceView
                menu: chat.about.menu === true
                onMenuRequested: chat.aboutMenu(this)
                onRemoveRequested: { chat.dropAbout(); input.forceActiveFocus() }
            }
            Repeater {                       // what « @ » linked and « / » chose
                model: chat.links
                LinkBadge {
                    required property var modelData
                    required property int index
                    label: modelData.label
                    iconName: modelData.icon || "note"
                    tip: modelData.value || ""
                    action: modelData.kind === "skill" || modelData.kind === "mcp"
                    onRemoveRequested: { chat.removeLink(index); input.forceActiveFocus() }
                }
            }
        }

        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: 10; Layout.rightMargin: 10
            TextArea {
                id: input
                placeholderText: chat.pending.length > 0 ? app.t.placeholder_pending : chat.about.ph ? chat.about.ph : chat.workKind === "research" ? app.t.research_placeholder
                                 : chat.workMode ? app.t.work_placeholder : box.planMode ? app.t.plan_placeholder : chat.ephemeral ? app.t.ephemeral_placeholder : app.t.placeholder
                wrapMode: TextEdit.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: app.textSize
                color: box.c.text
                placeholderTextColor: box.c.muted
                selectionColor: box.c.tint
                selectedTextColor: box.c.text
                background: null
                topPadding: 12; bottomPadding: 4; leftPadding: 8; rightPadding: 8
                onTextChanged: { box.updateMentions(); if (!box.editingId) box.typed(text) }
                onCursorPositionChanged: if (mentionPopup.opened || slashPopup.opened) box.updateMentions()
                Keys.onReturnPressed: event => box.enter(event)
                Keys.onEnterPressed: event => box.enter(event)
                Keys.onTabPressed: event => {
                    if (slashPopup.opened && chat.slashes.length > 0) {
                        box.applySlash(chat.slashes[Math.min(box.slashIndex, chat.slashes.length - 1)])
                        event.accepted = true
                    } else if (mentionPopup.opened && chat.mentions.length > 0) {
                        box.applyMention(chat.mentions[Math.min(box.mentionIndex, chat.mentions.length - 1)])
                        event.accepted = true
                    } else {
                        event.accepted = false
                    }
                }
                Keys.onPressed: event => {        // an image or files on the clipboard become attachments
                    if (event.matches(StandardKey.Paste) && chat.paste()) event.accepted = true
                }
                Keys.onBacktabPressed: event => { box.cycleMode(); event.accepted = true }
                Keys.onUpPressed: event => {
                    if (slashPopup.opened && chat.slashes.length > 0) {
                        box.slashIndex = (box.slashIndex - 1 + chat.slashes.length) % chat.slashes.length
                        event.accepted = true
                    } else if (mentionPopup.opened && chat.mentions.length > 0) {
                        box.mentionIndex = (box.mentionIndex - 1 + chat.mentions.length) % chat.mentions.length
                        event.accepted = true
                    } else if (input.text === "" && !chat.busy) {
                        box.editLastRequested()
                        event.accepted = true
                    } else {
                        event.accepted = false
                    }
                }
                Keys.onDownPressed: event => {
                    if (slashPopup.opened && chat.slashes.length > 0) {
                        box.slashIndex = (box.slashIndex + 1) % chat.slashes.length
                        event.accepted = true
                    } else if (mentionPopup.opened && chat.mentions.length > 0) {
                        box.mentionIndex = (box.mentionIndex + 1) % chat.mentions.length
                        event.accepted = true
                    } else {
                        event.accepted = false
                    }
                }
                Keys.onEscapePressed: event => {
                    if (slashPopup.opened) { slashPopup.close(); box.slashStart = -1; event.accepted = true }
                    else if (mentionPopup.opened) { mentionPopup.close(); box.mentionStart = -1; event.accepted = true }
                    else if (chat.voice.recording) { chat.voice.cancel(); event.accepted = true }
                    else if (box.editingId) { box.cancelEdit(); event.accepted = true }
                    else event.accepted = false
                }
            }
        }
        RowLayout {                          // the toolbar under the text
            id: toolbar
            Layout.fillWidth: true
            Layout.leftMargin: 8; Layout.rightMargin: 8; Layout.bottomMargin: 8
            spacing: box.tight ? 1 : 4
            OButton {                        // "+": files from this computer or from the Drive
                id: plus
                Layout.alignment: Qt.AlignVCenter
                kind: "quiet"; iconName: "plus"; iconSize: 19; height_: 32
                tip: app.t.attach
                onClicked: box.openPlus()
            }
            ToolbarChip {                    // the mode: Agent, Plan, Objectif, Recherche (on the left, as in Code)
                id: modeBtn
                readonly property string mode: box.jobLocked ? (chat.currentJob.research ? "research" : "goal") : chat.uiMode
                Layout.alignment: Qt.AlignVCenter
                enabled: !box.jobLocked
                onClicked: box.openModes()
                menuOpen: modeMenu.opened
                iconName: mode === "plan" ? "checklist" : mode === "goal" ? "target" : mode === "research" ? "globe" : "ornis"
                mascot: mode === "agent"
                label: mode === "plan" ? app.t.mode_plan : mode === "goal" ? app.t.mode_goal : mode === "research" ? app.t.research_mode : app.t.mode_agent
                detail: mode === "plan" && box.roomy ? app.t.plan_readonly : ""
                tone: mode === "plan" ? "saffron" : mode === "agent" ? "plain" : "tint"
                chevron: !box.jobLocked
                tip: (mode === "plan" ? app.t.mode_plan_sub : mode === "goal" ? app.t.mode_goal_sub : mode === "research" ? app.t.mode_research_sub : app.t.mode_agent_sub)
                     + "  ·  " + app.t.mode_cycle_tip
            }
            ToolbarChip {                    // the reasoning, on or off in one click (as ChatGPT's « Réfléchir »); paid plans
                id: thinkBtn
                readonly property bool locked: !chat.paid
                readonly property bool on: !locked && (app.prefs.reasoning || "think") !== "fast"
                visible: modeBtn.mode !== "goal" && modeBtn.mode !== "research"      // a job always reasons
                Layout.alignment: Qt.AlignVCenter
                onClicked: {
                    if (locked) { win.showWorkPlans("think"); return }
                    app.setPref("reasoning", on ? "fast" : "think")
                    input.forceActiveFocus()
                }
                Accessible.role: Accessible.CheckBox
                Accessible.checkable: !locked
                Accessible.checked: on
                iconName: locked ? "lock" : "bulb"
                label: app.t.think_chip
                showLabel: !box.tight
                chevron: false
                tone: on ? "tint" : "plain"
                tip: locked ? app.t.think_locked_tip : on ? app.t.think_on_tip : app.t.think_off_tip
            }
            ToolbarChip {                    // the conversation's project (Work mode): its instructions and files go with it
                id: projectBtn
                readonly property bool set: chat.project !== ""
                visible: set || !box.tight && (projects.items.length > 0 || box.roomy)
                Layout.alignment: Qt.AlignVCenter
                onClicked: box.openProjects()
                menuOpen: projectMenu.opened
                iconName: "folder"
                label: set ? chat.projectName : app.t.project_none
                maxLabel: box.roomy ? 130 : 80
                showLabel: !box.tight && (set || box.roomy)
                chevron: false
                tone: set ? "tint" : "plain"
                tip: set ? app.t.project_chip_tip.replace("%1", chat.projectName) : app.t.project_chip_none
            }
            Item { Layout.fillWidth: true }
            ToolbarChip {                    // what Ornis may do on its own (this computer, or the cloud only): on the right, as in Code
                id: envBtn
                readonly property bool local: !!app.prefs.local_tools
                readonly property string level: local ? app.computerMode : "cloud"
                Layout.alignment: Qt.AlignVCenter
                onClicked: box.openEnvironment()
                menuOpen: envMenu.opened
                iconName: level === "cloud" ? "cloud" : level === "full" ? "play" : level === "auto" ? "shieldCheck" : "hand"
                label: level === "cloud" ? app.t.perm_cloud : app.t["computer_" + level]
                showLabel: box.roomy || level === "full"
                tone: level === "full" ? "saffron" : level === "auto" ? "tint" : "plain"
                tip: local ? app.t.env_tip.replace("%1", app.computerEnvironment + " · " + app.t["computer_" + app.computerMode]) : app.t.cloud_only
            }
            ContextGauge { id: contextGauge; Layout.alignment: Qt.AlignVCenter; onCompactRequested: chat.compact() }
            MicButton {                      // what is said comes into the box (Voxtral, by the cloud)
                Layout.alignment: Qt.AlignVCenter
                Connections {
                    target: chat.voice
                    function onText(said) { if (box.visible) box.insert(said) }   // Code has its own box
                }
            }
            SendButton {                     // send, or while Ornis writes, stop (a square, never a cross: it closes nothing)
                Layout.alignment: Qt.AlignVCenter
                stopping: chat.occupied && !box.queueing
                waiting: box.queueing
                enabled: chat.occupied || box.canSend
                onClicked: stopping ? chat.stop() : box.send()
            }
        }
    }

    Popup {
        id: mentionPopup
        parent: box
        x: 12
        y: -height - 8
        width: Math.min(440, box.width - 24)
        height: Math.min(310, mentionList.contentHeight + 12)
        padding: 6
        visible: chat.mentions.length > 0 && box.mentionStart >= 0
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onClosed: box.mentionStart = -1
        background: Rectangle {
            radius: 12
            color: box.c.card
            border.width: 1; border.color: box.c.line
        }
        contentItem: ListView {
            id: mentionList
            clip: true
            model: chat.mentions
            currentIndex: box.mentionIndex
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: AbstractButton {
                id: mRow
                required property var modelData
                required property int index
                width: mentionList.width
                implicitHeight: 42
                hoverEnabled: true
                onHoveredChanged: if (hovered) box.mentionIndex = index
                onClicked: box.applyMention(modelData)
                background: Rectangle {
                    radius: 8
                    color: index === box.mentionIndex ? box.c.tint : mRow.hovered ? box.c.hover : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 10
                    anchors.fill: parent
                    anchors.leftMargin: 10; anchors.rightMargin: 10
                    Icon {
                        name: mRow.modelData.icon || "file"
                        size: 16
                        color: mRow.index === box.mentionIndex ? box.c.tintText : box.c.muted
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            text: mRow.modelData.label || ""
                            elide: Text.ElideRight
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                            color: mRow.index === box.mentionIndex ? box.c.tintText : box.c.text
                        }
                        Text {
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            visible: (mRow.modelData.sub || "") !== ""
                            text: mRow.modelData.sub || ""
                            elide: Text.ElideMiddle
                            font.family: "Schibsted Grotesk"; font.pixelSize: 11
                            color: mRow.index === box.mentionIndex ? box.c.tintText : box.c.muted
                            opacity: 0.85
                        }
                    }
                }
            }
        }
    }

    Popup {
        id: slashPopup
        parent: box
        x: 12
        y: -height - 8
        width: Math.min(440, box.width - 24)
        height: Math.min(310, slashList.contentHeight + 12)
        padding: 6
        visible: chat.slashes.length > 0 && box.slashStart >= 0
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onClosed: box.slashStart = -1
        background: Rectangle {
            radius: 12
            color: box.c.card
            border.width: 1; border.color: box.c.line
        }
        contentItem: ListView {
            id: slashList
            clip: true
            model: chat.slashes
            currentIndex: box.slashIndex
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            delegate: AbstractButton {
                id: sRow
                required property var modelData
                required property int index
                width: slashList.width
                implicitHeight: 42
                hoverEnabled: true
                onHoveredChanged: if (hovered) box.slashIndex = index
                onClicked: box.applySlash(modelData)
                background: Rectangle {
                    radius: 8
                    color: index === box.slashIndex ? box.c.tint : sRow.hovered ? box.c.hover : "transparent"
                }
                contentItem: Item {
                    RowLayout {
                        spacing: 10
                        anchors.fill: parent
                        anchors.leftMargin: 10; anchors.rightMargin: 10
                        Icon {
                            name: sRow.modelData.icon || "sparkle"
                            size: 16
                            color: sRow.index === box.slashIndex ? box.c.tintText : box.c.famCommunicate
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                text: sRow.modelData.label || ""
                                elide: Text.ElideRight
                                font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.DemiBold
                                color: sRow.index === box.slashIndex ? box.c.tintText : box.c.text
                            }
                            Text {
                                textFormat: Text.PlainText
                                Layout.fillWidth: true
                                visible: (sRow.modelData.sub || "") !== ""
                                text: sRow.modelData.sub || ""
                                elide: Text.ElideMiddle
                                font.family: "Schibsted Grotesk"; font.pixelSize: 11
                                color: sRow.index === box.slashIndex ? box.c.tintText : box.c.muted
                                opacity: 0.85
                            }
                        }
                    }
                }
            }
        }
    }

    OMenu {
        id: attachMenu
        OMenuItem { text: app.t.attach_computer; iconName: "devices"; onTriggered: box.attachFromComputer() }
        OMenuItem { text: app.t.attach_drive; iconName: "cloud"; onTriggered: box.attachFromDrive() }
        // the webcam (a selfie for a haircut, a document held up…): only with QtMultimedia, as the microphone
        OMenuItem { visible: !!chat.voice && chat.voice.available; text: app.t.camera_take; iconName: "camera"; onTriggered: box.openCamera() }

        OMenuItem { visible: app.prefs.local_tools !== false; text: app.t.mention_pick_workspace; iconName: "folder"; onTriggered: box.workspacePickRequested() }
        OMenuItem { visible: app.prefs.local_tools !== false; text: app.t.mention_screenshot; iconName: "image"; onTriggered: chat.captureScreenshot() }
        // typed as well (« @ » anywhere, « / » at the start): offered here so that they are found
        Rectangle { width: parent ? parent.width : 0; height: 1; color: box.c.hairline }
        OMenuItem { text: app.t.mention_menu; iconName: "link"; onTriggered: box.openMentions() }
        OMenuItem { text: app.t.slash_menu; iconName: "terminal"; onTriggered: box.openSlashes() }
        OMenuItem { visible: box.tight && !projectBtn.visible; text: app.t.menu_project; iconName: "folder"; onTriggered: Qt.callLater(box.openProjects) }
    }

    // one mode at a time: a title and what it does, the current one checked
    component ModeLine: ModeItem {
        property string mode
        property string what
        current: chat.uiMode === mode
        sub: locked ? app.t.work_plus : what
        onPicked: box.pickMode(mode)
    }
    OMenu {
        id: modeMenu
        implicitWidth: 320
        heading: app.t.mode_menu_title
        subheading: app.t.mode_cycle_tip
        ModeLine { mode: "agent"; iconName: "ornis"; text: app.t.mode_agent; what: app.t.mode_agent_sub }
        ModeLine { mode: "plan"; iconName: "checklist"; tone: "saffron"; text: app.t.mode_plan + " · " + app.t.plan_readonly; what: app.t.mode_plan_sub }
        ModeLine { mode: "goal"; iconName: "target"; text: app.t.mode_goal; what: app.t.mode_goal_sub; locked: chat.workEstimate.allowed === false }
        ModeLine { mode: "research"; iconName: "globe"; text: app.t.research_mode; what: app.t.mode_research_sub; locked: chat.workEstimate.allowed === false }
    }
    OMenu {                                  // « Demander »: what Ornis may do on this computer, changed in one click
        id: envMenu
        implicitWidth: 340
        heading: app.t.settings_computer + " · " + app.computerEnvironment
        subheading: !app.prefs.local_tools ? app.t.cloud_only
                    : app.computerUntil ? app.t.computer_until.replace("%1", app.computerUntil) : ""
        OMenuItem {
            text: app.t.local_tools
            switchable: true
            on: !!app.prefs.local_tools
            onClicked: app.setPref("local_tools", !app.prefs.local_tools)
        }
        Repeater {
            model: app.prefs.local_tools ? [["ask", "hand"], ["auto", "shieldCheck"], ["full", "play"]] : []
            ModeItem {
                required property var modelData
                text: app.t["computer_" + modelData[0]]
                sub: app.t["computer_" + modelData[0] + "_hint"]
                iconName: modelData[1]
                tone: modelData[0] === "full" ? "saffron" : modelData[0] === "auto" ? "tint" : "plain"
                current: app.computerMode === modelData[0]
                onPicked: { app.setComputerMode(modelData[0]); input.forceActiveFocus() }
            }
        }
        Rectangle { width: parent ? parent.width : 0; height: 9; color: "transparent"
            Rectangle { anchors.centerIn: parent; width: parent.width - 12; height: 1; color: box.c.line } }
        OMenuItem { text: app.t.computer_open; iconName: "devices"; onTriggered: app.openComputer() }
        OMenuItem { text: app.t.cx_menu; iconName: "link"; onTriggered: box.connectorsRequested() }
        OMenuItem { text: app.t.extensions_open; iconName: "sparkle"; onTriggered: app.openExtensions() }
    }
    OMenu {                                  // the conversation's project: one of them, a new one, none
        id: projectMenu
        heading: app.t.menu_project
        Repeater {
            model: projects.items.slice(0, 10)
            OMenuItem {
                required property var modelData
                text: modelData.name
                iconName: modelData.id === chat.project ? "check" : "folder"
                onTriggered: { chat.setProject(modelData.id); input.forceActiveFocus() }
            }
        }
        Rectangle { visible: projects.items.length > 0; width: parent ? parent.width : 0; height: 9; color: "transparent"
            Rectangle { anchors.centerIn: parent; width: parent.width - 12; height: 1; color: box.c.line } }
        OMenuItem { text: app.t.project_new; iconName: "folderPlus"; onTriggered: box.projectCreateRequested() }
        OMenuItem { visible: chat.project !== ""; text: app.t.menu_no_project; iconName: "close"; onTriggered: { chat.setProject(""); input.forceActiveFocus() } }
    }
    FileDialog {
        id: picker
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.HomeLocation)
        title: app.t.attach
        fileMode: FileDialog.OpenFiles
        onAccepted: { chat.addFiles(selectedFiles); input.forceActiveFocus() }
    }
    DrivePicker {
        id: drive
        onPicked: rows => { chat.addCloudFiles(rows); input.forceActiveFocus() }
    }
}
