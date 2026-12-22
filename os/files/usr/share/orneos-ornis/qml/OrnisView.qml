// Ornis: the conversations on the left (search, scheduled tasks, today's allowance, settings), the open one on the
// right. Signed out or loading for the first time, it shows only that state. The window of Ornis (Main.qml) and
// the Ornis module of Plume both show this view.
// One menu serves every conversation (the « … » of a row or of the header, a right click): pin, rename, copy,
// Notes, export, the cloud, delete. A deletion is undone from the toast, the cloud only follows afterwards.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window
import "components"

Item {
    id: win
    readonly property var c: theme.c
    readonly property bool wide: width >= 980
    readonly property bool ready: app.connected && chat.state === "ready"
    // shortcuts only while the view is the one shown (Plume keeps its other modules in the same window)
    readonly property bool shown: ready && visible
    // its own window (Plume sets it to false: its rail marks the module)
    property bool viewKeys: true
    // the column folds by itself in a narrow window (its button still opens it there, until a choice is made)
    readonly property bool roomy: width >= 760
    property bool peek: false
    readonly property bool sidebarShown: roomy ? app.prefs.sidebar !== false : peek
    property string view: "chat"          // chat | scheduled | code | project | group (a group of Code bots)
    property alias toast: toast
    signal raiseWanted()

    function bringUp() { raiseWanted() }
    // Discussions | Tâches (the switch atop the list): the conversations, or the tasks Ornis runs on its own. A task
    // shows its conversation (each run's answer) under its card; going back to Discussions opens the last one again.
    property string mode: "chats"         // chats | projects | tasks
    // Bots › Atelier: the room (AtelierView), the open bot's CodeView beside it as its panel
    readonly property bool atelier: mode === "projects" && view === "code" && sidebar.codeTab === "bots" && app.prefs.bots_atelier === true
                                  && bots.roomCount > 0             // the last bot removed: back to the list
    property string atelierRoomTab: ""            // the room's own panel (AtelierBoard): asks | week; "" the open bot's
    readonly property bool atelierHasPane: atelier && (code.bot !== "" || atelierRoomTab !== "")
    readonly property bool atelierPane: atelierHasPane && app.prefs.atelier_pane === "open"
    readonly property bool atelierRail: atelierHasPane && app.prefs.atelier_pane !== "open"   // folded: its icons
    // too narrow for the room and the panel side by side (a laptop with the sidebar): the panel takes the place, a strip
    // on its left goes back to the room (the panel folds into its rail)
    readonly property bool atelierStack: atelier && codeHost.width < 340 + 480
    readonly property bool atelierBoard: atelier && atelierRoomTab !== ""
    property real atelierDrag: -1                 // the panel's width while its edge is dragged (saved on release)
    // a bot in the Atelier's panel, on a tab: its conversation, or one of BenchPanel's (the same as in Code)
    function openInAtelier(id, tab) {
        if (!id) return
        if (code.bot !== id) bots.open(id)
        atelierRoomTab = ""
        app.setPref("atelier_pane", "open")
        const known = ["routines", "files", "changes", "terminal"].concat(browser ? ["browser"] : [])
        app.setPref("bench_tab", known.indexOf(tab) >= 0 ? tab : "")
    }
    // the room's panel: the requests of all the bots (the person's desk), the week of their routines (the whiteboard)
    function openRoomTab(tab) {
        atelierRoomTab = tab
        app.setPref("atelier_pane", "open")
    }
    // what a bot is doing, the tab that shows it (as atelier/room.js deskTab, from a row of bots.room)
    function screenTab(row) {
        if (!row || !row.busy) return "chat"
        return row.tool === "web" && browser ? "browser" : row.tool === "run" ? "terminal" : row.tool === "write" ? "changes" : "chat"
    }
    // the list on the left: Chat or Code (Activité is a view over it, it does not replace it)
    property string listMode: "chats"
    onModeChanged: if (mode !== "tasks") listMode = mode
    property string taskId: ""            // the task shown in the Tasks list
    property string lastChat: ""          // the conversation to come back to from Tasks
    readonly property var task: chat.scheduled.find(t => t.id === taskId) || null
    function openChat(id) {
        const owner = chat.scheduled.find(t => t.session && t.session === id)   // a task's conversation (a notification)
        if (owner) { openTask(owner.id); return }
        if (mode !== "projects") mode = "chats"           // a conversation opened from Projects stays in Projects
        view = "chat"; lastChat = id || ""; peek = false
        chat.open(id); conversation.focusInput()
    }
    function newChat() {
        peek = false
        if (mode === "projects" || mode === "tasks" && listMode === "projects") { startCode(); return }      // the Code tab: a new Code session, in the personal folder
        mode = "chats"; view = "chat"; lastChat = ""; chat.newChat(); conversation.focusInput()
    }
    // Code: Ornis works in a folder of the computer (its conversations stay here)
    // Code is part of the paid plans (the cloud refuses its model to a free one): the plans instead
    function codeLocked() {
        if (chat.paid) return false
        showWorkPlans("code")
        return true
    }
    function openCode(folder, session) { if (codeLocked()) return; mode = "projects"; view = "code"; peek = false; bots.closeGroup(); code.open(folder, session)
                                         sidebar.codeTab = code.bot ? "bots" : "sessions" }   // a bot's conversation (a notification): the Bots tab
    // a group of bots: the room where they answer together (Bots › Groupes)
    function openGroup(id) { if (codeLocked()) return; mode = "projects"; view = "group"; peek = false; sidebar.codeTab = "bots"; bots.openGroup(id) }
    function newCode(folder) {
        if (codeLocked()) return
        if (!folder) folder = code.homeFolder          // no folder chosen: the personal folder (as Claude Code's « Cet ordinateur »)
        mode = "projects"; sidebar.codeTab = "sessions"; view = "code"; peek = false; bots.closeGroup(); code.newIn(folder); codeView.focusInput()
    }
    // the Bots tab: their list; the bot or the group already open stays on the right
    function showBots() {
        if (codeLocked()) return
        mode = "projects"; sidebar.codeTab = "bots"; peek = false
        if (app.prefs.bots_atelier === true) { view = "code"; bots.closeGroup() }
    }
    function showAtelier() {
        if (codeLocked()) return
        mode = "projects"; view = "code"; peek = false; sidebar.codeTab = "bots"; bots.closeGroup()
        app.setPref("bots_atelier", true)
    }
    function showCode() {
        if (codeLocked()) return
        mode = "projects"; sidebar.codeTab = "sessions"
        const last = code.recent.length ? code.recent[0] : null
        // the conversation already open (Ornis may be working in it) is shown again as it is: reopening it
        // cancelled the turn and replayed it under the text still streaming (« LetLet… », 04/11)
        if (code.folder && !code.bot && view !== "group") { view = "code"; return }   // a bot shown: the Code tab goes back to a session
        if (last) openCode(last.folder, last.id)
        else if (app.workspace) newCode(app.workspace)
        else view = "code"
    }
    // « Nouvelle session » (atop the list, Ctrl+N): outside any project, in the personal folder (as Claude Code's
    // « Cet ordinateur »); a folder's own « + » in the list opens one in that folder
    function startCode() { newCode("") }
    // a new conversation in a project: its folder is the workspace, nothing else is moved
    function newChatIn(path) { if (mode === "tasks") mode = "chats"; view = "chat"; lastChat = ""; chat.newChatIn(path); conversation.focusInput() }
    function ask(text) { newChat(); chat.send(text) }
    // ---- the Work mode's projects (instructions, folder, conversations), as in ChatGPT and Claude -----------------
    function openProject(pid) { peek = false; mode = "chats"; view = "project"; projects.open(pid); projectView.focusInput() }
    function createProject(session) { projectDialog.create(session || "") }
    function removeSection(id, name) {
        workDialog.ask(app.t.section_delete_title.replace("%1", name), app.t.section_delete_text,
                       [{ id: "cancel", text: app.t.cancel }, { id: "delete", text: app.t.section_delete, kind: "danger" }],
                       () => projects.removeSection(id))
    }
    function editProject(p) { projectDialog.edit(p) }
    function deleteProject(p) {
        workDialog.ask(app.t.project_delete_title.replace("%1", p.name), app.t.project_delete_text,
                       [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.project_delete, kind: "danger" }],
                       () => { projects.remove(p.id); if (view === "project") { view = "chat"; chat.open(lastChat) } })
    }
    function openPlus() { conversation.openPlus() }
    function openCommands() { commandsDialog.open() }
    function openConnectors() { settings.showConnectors() }
    function openProfile() { profileDialog.open() }
    function openEnvironment() { conversation.openEnvironment() }
    function showChats() {
        mode = "chats"; view = "chat"
        if (chat.currentTask !== "") chat.open(lastChat)
        conversation.focusInput()
    }
    function showProjects() {
        mode = "projects"; view = "chat"
        if (chat.currentTask !== "") chat.open(lastChat)
        conversation.focusInput()
    }
    function showTasks() {
        peek = false
        if (mode !== "tasks" && chat.currentTask === "") lastChat = chat.current
        mode = "tasks"
        chat.loadJobs()
        chat.loadScheduled()
        if (taskId.startsWith("job:") && chat.jobs.some(j => "job:" + j.session === taskId)) openJob(taskId.slice(4))
        else if (task) openTask(taskId); else view = "scheduled"
    }
    // ---- the Work mode: what a job takes before it starts, a free plan's way to it, a stopped job resumed ----------
    function openJob(sid) {
        peek = false
        if (mode !== "tasks" && chat.currentTask === "" && !chat.jobs.some(j => j.session === chat.current)) lastChat = chat.current
        mode = "tasks"; taskId = "job:" + sid; view = "chat"
        chat.open(sid); conversation.focusInput()
    }
    function showWorkPlans(kind) {
        const research = kind === "research"
        const other = kind === "code" || kind === "think"          // Code, the reasoning: paid plans as well
        workDialog.ask(other ? app.t[kind + "_plus_title"] : research ? app.t.research_plus_title : app.t.work_plus_title,
                       other ? app.t[kind + "_plus_text"] : research ? app.t.research_plus_text : app.t.work_plus_text,
                       [{ id: "cancel", text: app.t.cancel }, { id: "plans", text: app.t.work_see_plans, kind: "primary" }],
                       () => app.openPlans())
    }
    function lowDialog() {
        workDialog.ask(app.t.work_low_title, app.t.work_low_text,
                       [{ id: "cancel", text: app.t.work_wait }, { id: "extra", text: app.t.work_extra, kind: "primary" }],
                       () => app.openExtra())
    }
    function askWork(text) {
        const e = chat.workEstimate
        const research = chat.workKind === "research"
        if (e.allowed === false) { showWorkPlans(chat.workKind); return }
        if (e.enough === false) { lowDialog(); return }
        const lead = e.lowPercent ? app.t.work_estimate_text.replace("%1", e.lowPercent).replace("%2", e.highPercent) : ""
        workDialog.ask(research ? app.t.research_estimate_title : app.t.work_estimate_title, lead,
                       [{ id: "cancel", text: app.t.cancel }, { id: "go", text: research ? app.t.research_start : app.t.work_start, kind: "primary" }],
                       () => { if (chat.sendWork(text)) conversation.clearComposer() })
    }
    function resumeWork() {
        chat.loadEstimate()
        const e = chat.workEstimate
        if (e.remaining !== undefined && e.remaining !== null && e.remaining < 5000) { lowDialog(); return }
        chat.resumeWork()
    }
    function openTask(id) {
        peek = false
        if (mode !== "tasks" && chat.currentTask === "") lastChat = chat.current
        mode = "tasks"; taskId = id
        const t = chat.scheduled.find(x => x.id === id)
        if (t && t.session) { view = "chat"; chat.open(t.session) } else view = "scheduled"
    }
    function showScheduled() { showTasks() }
    function toggleMode() { if (mode === "tasks") showChats(); else showTasks() }
    function deleteTask(id) {
        confirmDeleteTask.ask(app.t.task_delete_title, app.t.task_delete_text,
                              [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.task_delete, kind: "danger" }],
                              () => { chat.deleteScheduled(id); if (taskId === id) { taskId = ""; view = "scheduled" } })
    }
    function remove(id) { chat.remove(id) }
    function toggleSidebar() { if (roomy) app.setPref("sidebar", !sidebarShown); else peek = !peek }
    function lastAnswer() {
        const all = chat.messages
        for (let i = all.length - 1; i >= 0; i--)
            if (all[i].role !== "human" && all[i].content) return all[i]
        return null
    }
    function copyLast(code) {
        const m = lastAnswer()
        let text = m ? m.content : ""
        if (code) {
            const blocks = [...text.matchAll(/```[^\n]*\n([\s\S]*?)```/g)]
            text = blocks.length ? blocks[blocks.length - 1][1].replace(/\n$/, "") : ""
        }
        if (!text) { toast.show(code ? app.t.no_code : app.t.no_answer); return }
        app.copy(text)
        toast.show(app.t.copied)
    }
    function readLast() {
        const m = lastAnswer()
        if (m) chat.voice.speak(String(m.id), m.content)
        else toast.show(app.t.no_answer)
    }
    // a screen reader hears the answer once it is written (the text streams in silently before)
    function announce(text) {
        try { conversation.Accessible.announce(text) } catch (e) { }
    }

    Connections {                             // a file or folder of a message: the panel on the right of the view showing it
        target: app
        function onLocalRequested(path, isDir) {
            if (!win.shown) return
            const v = win.view === "code" ? codeView : win.view === "group" ? groupView : win.view === "chat" ? conversation : null
            if (v && v.showLocal(path, isDir)) app.localTaken()
        }
    }
    Connections {                             // the browsers: the Trousseau asked once, an annotation sent to its bot
        target: browser
        ignoreUnknownSignals: true
        function onConsentRequested(owner, name) {
            win.bringUp()
            workDialog.ask(app.t.browser_keychain_title.replace("%1", name), app.t.browser_keychain_text.replace(/%1/g, name),
                           [{ id: "no", text: app.t.cancel }, { id: "yes", text: app.t.browser_keychain_allow, kind: "primary" }],
                           () => browser.allowKeychain(owner))
        }
        function onAnnotation(owner, text) {
            if (owner === "you" ? code.bot === "" && code.folder !== "" : code.bot === owner) code.send(text)
            else toast.show(app.t.browser_annotate_other)          // the panel shows the bot in front: rare
        }
    }
    Connections {
        target: app
        function onToast(message) { toast.show(message) }
        function onRaiseRequested() { win.bringUp() }
        function onNotificationClicked(id) { win.bringUp(); if (id) win.openChat(id) }
        function onActionRequested(action, value) {
            if (action === "session") win.openChat(value)
            else if (action === "ask") win.ask(value)
            else if (action === "draft") { win.newChat(); conversation.setComposerText(value) }
            else if (action === "new") win.newChat()
            else if (action === "scheduled") win.showScheduled()
            else if (action === "code") win.showCode()
            else if (action === "mode") { win.mode = "chats"; win.newChat(); conversation.pickMode(value) }
        }
    }
    Connections {
        target: cron
        function onManageRequested(id) { cronSheet.openFor(id) }
        function onOpenSession(folder, session) { win.openCode(folder, session) }
        function onShowCode() { win.showCode() }
        function onToast(message) {
            const undoable = / — /.test(message) && /Annuler|Undo|Rückgängig/i.test(message)
            if (undoable) toast.show(message.replace(/\s*—\s*.*$/, ""), app.t.undo, () => cron.undoLast(), 8)
            else toast.show(message)
        }
        function onConsentChanged() {
            if (!cron.waiting) { cronConsent.close(); return }
            const c = cron.consent
            cronConsent.title = c.title || app.t.cron_section
            cronConsentLead.text = c.detail || ""
            cronConsent.open()
        }
        function onFinished(taskId, status, summary) {
            // notification already fired from Python when the window is in the background
        }
    }
    Connections {
        target: code
        function onForgotten(name) { toast.show(app.t.code_removed, app.t.undo, () => code.undoForget(), 7) }
    }
    Connections {
        target: chat
        function onProblem(message) { toast.show(message) }
        function onExported(message) { toast.show(message) }
        function onRemoved(id, title) { toast.show(app.t.deleted, app.t.undo, () => chat.undoRemove(id), 7) }
        function onArchivedOne(id, title) { toast.show(app.t.archived_toast, app.t.undo, () => chat.archive(id, false), 7) }
        function onScheduledChanged() {
            if (win.mode === "tasks" && win.view === "scheduled" && win.task && win.task.session) {
                win.view = "chat"
                chat.open(win.task.session)
            }
        }
        function onReplied() {
            if (win.visible && win.Window.active && win.shown) {
                const m = chat.pending.length ? null : win.lastAnswer()
                win.announce(chat.pending.length ? app.t.pending_ready + " : " + chat.pending[0].title
                                                 : app.t.reply_ready + (m ? " : " + chat.voice.plainText(m.content) : ""))
            }
            if ((win.visible && win.Window.active) || chat.panelShown || !app.prefs.notify || !chat.current) return
            const last = chat.messages.length ? chat.messages[chat.messages.length - 1] : null
            app.notify(chat.pending.length ? app.t.pending_ready : chat.title,
                       chat.pending.length ? chat.pending[0].title : (last ? last.content : app.t.reply_ready), chat.current)
        }
    }

    Shortcut { sequence: "Ctrl+N"; enabled: win.shown; onActivated: win.newChat() }
    Shortcut { sequence: "Ctrl+F"; enabled: win.shown; onActivated: { if (!win.sidebarShown) win.toggleSidebar(); sidebar.focusSearch() } }
    Shortcut { sequence: "Ctrl+B"; enabled: win.shown; onActivated: win.toggleSidebar() }
    Shortcut { sequence: "Ctrl+Shift+S"; enabled: win.shown; onActivated: win.toggleMode() }
    Shortcut { sequences: ["Ctrl+,", StandardKey.Preferences]; enabled: win.shown; onActivated: settings.open() }
    Shortcut { sequence: "Esc"; enabled: win.shown && win.view === "chat" && chat.busy && !conversation.takesEscape; onActivated: chat.stop() }
    Shortcut { sequence: "F5"; enabled: win.shown; onActivated: chat.refresh(false) }
    // the same keys as the cloud and ChatGPT where they have one (list: shortcuts.js)
    Shortcut { sequence: "Ctrl+Shift+O"; enabled: win.shown; onActivated: win.newChat() }
    Shortcut { sequence: "Shift+Esc"; enabled: win.shown && win.view === "chat"; onActivated: conversation.focusInput() }
    Shortcut { sequence: "Ctrl+Shift+C"; enabled: win.shown && win.view === "chat"; onActivated: win.copyLast(false) }
    Shortcut { sequence: "Ctrl+Shift+;"; enabled: win.shown && win.view === "chat"; onActivated: win.copyLast(true) }
    Shortcut { sequence: "Ctrl+Shift+L"; enabled: win.shown && win.view === "chat" && chat.voice.canSpeak; onActivated: win.readLast() }
    Shortcut { sequence: "Ctrl+Shift+Space"; enabled: win.shown && win.view === "chat" && chat.voice.available; onActivated: { conversation.focusInput(); chat.voice.toggle() } }
    Shortcut { sequence: "Ctrl+Shift+Backspace"; enabled: win.shown && win.view === "chat" && chat.current !== "" && !chat.busy; onActivated: win.remove(chat.current) }
    function openShortcuts() { shortcutsDialog.open() }
    Shortcut { sequences: ["Ctrl+/", "F1"]; enabled: win.shown; onActivated: shortcutsDialog.open() }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        visible: win.ready

        // the family band down the window's edge (in Plume, its rail marks the module instead)
        Band { Layout.fillHeight: true; visible: win.viewKeys; color: win.c.famCommunicate }
        Sidebar {
            id: sidebar
            visible: win.sidebarShown
            Layout.fillHeight: true
            Layout.preferredWidth: win.wide ? 284 : 256
            view: win.view
            mode: win.mode
            listMode: win.listMode
            taskId: win.taskId
            onChosen: id => win.openChat(id)
            onNewChat: win.newChat()
            onNewProjectChat: path => win.newCode(path)
            onProjectChosen: id => win.openProject(id)
            onProjectCreateRequested: win.createProject("")
            onCodeChosen: (folder, session) => win.openCode(folder, session)
            onCodeMenuRequested: (session, item, x, y) => codeMenu.openFor(session, item, x, y)
            onProjectPickRequested: codeFolderDialog.open()          // the Code tab: a folder to work in
            onBotChosen: id => { if (win.codeLocked()) return; win.mode = "projects"; win.view = "code"; win.peek = false; sidebar.codeTab = "bots"; bots.closeGroup(); bots.open(id)
                                  if (win.atelier) { win.atelierRoomTab = ""; app.setPref("atelier_pane", "open") } }   // win.: the sidebar has a view of its own
            onAtelierChosen: win.showAtelier()
            onGroupChosen: id => win.openGroup(id)
            onGroupMenuRequested: (g, item, x, y) => groupMenu.openFor(g, item, x, y)
            onGroupCreateRequested: { if (codeLocked()) return; groupDialog.openNew("") }
            onBotCreateRequested: { if (win.codeLocked()) return; win.mode = "projects"; win.view = "code"; sidebar.codeTab = "bots"; botDialog.openNew() }
            onBotEditRequested: id => botDialog.openEdit(id)
            onBotImportRequested: path => { if (win.codeLocked()) return; win.mode = "projects"; win.view = "code"; sidebar.codeTab = "bots"
                                            botDialog.openNew(); botDialog.useImport(path) }
            onBotMenuRequested: (bot, item, x, y) => botMenu.openFor(bot, item, x, y)
            onModeChosen: m => m === "tasks" ? win.showTasks() : m === "projects" ? win.showCode() : m === "bots" ? win.showBots() : win.showChats()
            onTaskChosen: id => win.openTask(id)
            onJobChosen: session => win.openJob(session)
            onMenuRequested: (session, item, x, y) => sessionMenu.openFor(session, item, x, y)
            onDeleteRequested: id => win.remove(id)
            onRenameRequested: (id, title) => renameDialog.openFor(id, title)
            onSettingsRequested: settings.open()
            onUsageRequested: settings.showUsage()
            onHideRequested: win.toggleSidebar()
            onSectionCreateRequested: session => sectionDialog.openNew(session)
            onSectionRenameRequested: (id, name) => sectionDialog.openRename(id, name)
            onSectionDeleteRequested: (id, name) => win.removeSection(id, name)
        }
        Rectangle { visible: win.sidebarShown; Layout.fillHeight: true; Layout.preferredWidth: 1; color: win.c.hairline }
        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            currentIndex: win.view === "scheduled" ? 1 : win.view === "code" ? 2 : win.view === "project" ? 3 : win.view === "group" ? 4 : 0
            Conversation {
                id: conversation
                onMenuRequested: item => sessionMenu.openFor(chat.allSessions.find(s => s.id === chat.current)
                                                             || { id: chat.current, title: chat.title, pinned: false },
                                                             item, 0, item.height + 4)
            }
            Scheduled { onAskRequested: text => win.ask(text); onDraftRequested: text => { win.newChat(); conversation.setComposerText(text) } }
            Item {                                   // Code, or Bots › Atelier: the room, the open bot beside it
                id: codeHost
                // the Atelier's panel: dragged, or as it was left; never more than 60 % of the window
                readonly property real paneW: win.atelierStack ? width - 52
                                              : win.atelier ? Math.min(Math.max(340, win.atelierDrag >= 0 ? win.atelierDrag
                                                            : (app.prefs.atelier_width || 400)), width * 0.6) : width
                AtelierView {
                    id: atelierView
                    visible: win.atelier && !(win.atelierStack && win.atelierPane)
                    anchors { left: parent.left; top: parent.top; bottom: parent.bottom; right: parent.right
                              rightMargin: win.atelierPane ? codeHost.paneW : win.atelierRail ? 52 : 0 }
                    paneShown: win.atelierPane
                    paneAvailable: win.atelierHasPane
                    onRoomTabRequested: tab => win.openRoomTab(tab)
                    onBotRequested: (id, tab) => win.openInAtelier(id, tab)
                    onBotMenuRequested: (id, item, x, y) => {
                        const row = bots.room.find(b => b.id === id)
                        if (row) botMenu.openFor(row, item, x, y, true)
                    }
                    onHint: text => toast.show(text)
                    onCreateRequested: botDialog.openNew()
                    onListRequested: app.setPref("bots_atelier", false)
                    onPaneToggled: app.setPref("atelier_pane", win.atelierPane ? "rail" : "open")
                }
                // the panel folded: a rail of its tabs
                Rectangle {
                    id: atelierRail
                    visible: win.atelierRail
                    anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
                    width: 52
                    color: win.c.chrome
                    Rectangle {
                        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
                        width: 1; color: win.c.hairline
                    }
                    Column {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.top: parent.top; anchors.topMargin: 10
                        spacing: 4
                        OButton { kind: "quiet"; iconName: "sidebar"; iconSize: 16; tip: app.t.atelier_pane_show; onClicked: app.setPref("atelier_pane", "open") }
                        Repeater {                       // the room's panel folded: its two tabs
                            model: !win.atelierBoard ? [] : [{ key: "asks", label: app.t.atelier_tab_asks, icon: "inbox" },
                                                            { key: "week", label: app.t.atelier_tab_week, icon: "calendar" }]
                            OButton {
                                required property var modelData
                                kind: "quiet"; iconName: modelData.icon; iconSize: 16; tip: modelData.label
                                onClicked: win.openRoomTab(modelData.key)
                            }
                        }
                        AbstractButton {
                            visible: !win.atelierBoard
                            width: 36; height: 40
                            onClicked: win.openInAtelier(code.bot, "chat")
                            Accessible.name: (bots.current && bots.current.title) || ""
                            contentItem: Item { BotFace { anchors.centerIn: parent; size: 26; face: (bots.current && bots.current.face) || ({}) } }
                            background: null
                        }
                        Repeater {
                            model: win.atelierBoard ? [] : [{ key: "chat", label: app.t.atelier_tab_chat, icon: "chat" },
                                    { key: "routines", label: app.t.bots_routines, icon: "clock" },
                                    { key: "files", label: app.t.bench_files, icon: "folder" },
                                    { key: "changes", label: app.t.bench_changes, icon: "history" },
                                    { key: "terminal", label: app.t.bench_terminal, icon: "terminal" }]
                                   .concat(browser ? [{ key: "browser", label: app.t.bench_browser, icon: "globe" }] : [])
                            OButton {
                                required property var modelData
                                kind: "quiet"; iconName: modelData.icon; iconSize: 16; tip: modelData.label
                                onClicked: win.openInAtelier(code.bot, modelData.key)
                            }
                        }
                    }
                }
                // stacked (narrow): the strip back to the room, where the room was
                Rectangle {
                    objectName: "atelierBackStrip"
                    visible: win.atelierStack && win.atelierPane
                    anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
                    width: 52
                    color: win.c.chrome
                    OButton {
                        objectName: "atelierBackRoom"
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.top: parent.top; anchors.topMargin: 10
                        kind: "quiet"; iconName: "grid"; iconSize: 16; tip: app.t.atelier_back_room
                        onClicked: app.setPref("atelier_pane", "rail")
                    }
                }
                // the panel's edge: dragged, it widens or narrows the panel
                MouseArea {
                    visible: win.atelierPane && !win.atelierStack
                    z: 5
                    anchors { right: parent.right; rightMargin: codeHost.paneW - 3; top: parent.top; bottom: parent.bottom }
                    width: 6
                    cursorShape: Qt.SplitHCursor
                    property real startX: 0
                    property real startW: 0
                    onPressed: mouse => { startX = mapToItem(null, mouse.x, 0).x; startW = codeHost.paneW; win.atelierDrag = startW }
                    onPositionChanged: mouse => { if (pressed) win.atelierDrag = startW - (mapToItem(null, mouse.x, 0).x - startX) }
                    onReleased: { app.setPref("atelier_width", Math.round(codeHost.paneW)); win.atelierDrag = -1 }
                }
                Rectangle {
                    visible: win.atelierPane
                    anchors { right: parent.right; rightMargin: codeHost.paneW; top: parent.top; bottom: parent.bottom }
                    width: 1; color: win.c.hairline
                }
                AtelierBoard {
                    id: atelierBoard
                    objectName: "atelierBoard"
                    visible: win.atelierPane && win.atelierBoard
                    anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
                    width: codeHost.paneW
                    tab: win.atelierRoomTab || "asks"
                    onTabChosen: tab => win.openRoomTab(tab)
                    onBotRequested: (id, tab) => win.openInAtelier(id, tab)
                    onFoldRequested: app.setPref("atelier_pane", "rail")
                    onCloseRequested: win.atelierRoomTab = ""
                }
                CodeView {
                    id: codeView
                    visible: !win.atelier || win.atelierPane && !win.atelierBoard
                    anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
                    width: codeHost.paneW
                    onFolderPickRequested: codeFolderDialog.open()
                    onMenuRequested: item => codeMenu.openFor(code.recent.find(s => s.id === code.session && s.folder === code.folder)
                                                              || { id: code.session, folder: code.folder, title: code.title }, item, 0, item.height + 4)
                    // Agent, Plan, Objectif or Recherche chosen in Code's mode menu: a new conversation of the Discussion in that mode
                    onLeaveRequested: uiMode => { win.mode = "chats"; win.view = "chat"; chat.newChat(); chat.setUiMode(uiMode); conversation.focusInput() }
                }
            }
            ProjectView {
                id: projectView
                onSettingsRequested: p => win.editProject(p)
                onMenuRequested: (session, item, x, y) => sessionMenu.openFor(session, item, x, y)
            }
            GroupView {
                id: groupView
                onEditRequested: id => groupDialog.openEdit(id)
                onBotRequested: id => { win.view = "code"; bots.open(id) }
            }
        }
    }

    EmptyState {
        anchors.fill: parent
        visible: !app.connected
        iconName: "sparkle"
        title: app.t.welcome_title
        lead: app.t.welcome_lead
        actionText: app.t.welcome_action
        onActivated: app.openConnect()
    }
    Rectangle {
        anchors.fill: parent
        visible: app.connected && chat.state !== "ready"
        color: win.c.bg
        Skeleton { anchors.fill: parent; anchors.margins: 28; visible: chat.state === "loading"; tone: theme.c.line; lead: false; rows: 6; Accessible.name: app.t.loading }
        EmptyState {
            anchors.fill: parent
            visible: chat.state === "offline_first" || chat.state === "error_first"
            iconName: chat.state === "offline_first" ? "offline" : "warning"
            title: chat.state === "offline_first" ? app.t.first_offline_title : app.t.first_error_title
            lead: chat.state === "offline_first" ? app.t.first_offline_lead : app.t.first_error_lead
            actionText: app.t.retry_now
            actionIcon: "refresh"
            onActivated: chat.refresh(true)
        }
    }

    // ---- one menu for every conversation ------------------------------------------------------------------------
    OMenu {
        id: sessionMenu
        property var session: ({})
        parent: Overlay.overlay
        function openFor(s, item, px, py) {
            session = s
            const p = item.mapToItem(Overlay.overlay, px, py)
            x = Math.min(p.x, Overlay.overlay.width - implicitWidth - 8)
            y = Math.min(p.y, Overlay.overlay.height - implicitHeight - 8)
            open()
        }
        OMenuItem {
            text: sessionMenu.session.pinned ? app.t.unpin : app.t.pin; iconName: "pushpin"
            onTriggered: chat.pin(sessionMenu.session.id, !sessionMenu.session.pinned)
        }
        OMenuItem { text: app.t.rename; iconName: "edit"; onTriggered: renameDialog.openFor(sessionMenu.session.id, sessionMenu.session.title) }
        OMenuItem {             // out of the list, kept (« Archivées » in the list's views), the same on every device
            text: sessionMenu.session.archived ? app.t.unarchive : app.t.archive; iconName: "archive"
            onTriggered: chat.archive(sessionMenu.session.id, !sessionMenu.session.archived)
        }
        OMenuItem {             // only for the conversation shown (the cloud keeps it with the open one)
            visible: sessionMenu.session.id === chat.current
            text: app.t.remember_menu; iconName: chat.remembered ? "check" : "history"
            onTriggered: chat.setRemembered(!chat.remembered)
        }
        // its project (Work mode): moved into one, a new one, or out of any
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        Text {
            textFormat: Text.PlainText
            leftPadding: 10; topPadding: 6; bottomPadding: 2
            text: app.t.menu_project
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
            color: win.c.muted
        }
        Repeater {
            model: projects.items.slice(0, 8)
            OMenuItem {
                required property var modelData
                text: modelData.name
                iconName: (sessionMenu.session.project || "") === modelData.id ? "check" : "folder"
                onTriggered: projects.assign(sessionMenu.session.id, modelData.id)
            }
        }
        OMenuItem { text: app.t.project_new; iconName: "folderPlus"; onTriggered: win.createProject(sessionMenu.session.id) }
        OMenuItem {
            visible: (sessionMenu.session.project || "") !== ""
            text: app.t.menu_no_project; iconName: "close"
            onTriggered: projects.assign(sessionMenu.session.id, "")
        }
        // its section of the list: one more menu (one of them, a new one, or back to the days)
        OMenuItem {
            text: (sessionMenu.session.section || "") ? app.t.menu_section_change : app.t.menu_section_put
            iconName: "list"
            onTriggered: sectionPick.openFor(sessionMenu.session, sessionMenu.x, sessionMenu.y)
        }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem { text: app.t.copy_chat; iconName: "copy"; onTriggered: chat.export(sessionMenu.session.id, "copy") }
        OMenuItem {             // a read-only public link (the conversation as a file in the Drive), after a warning
            text: app.t.share_chat; iconName: "share"
            onTriggered: {
                const id = sessionMenu.session.id
                workDialog.ask(app.t.share_title, app.t.share_text,
                               [{ id: "cancel", text: app.t.cancel }, { id: "share", text: app.t.share_go, kind: "primary" }],
                               () => chat.export(id, "share"))
            }
        }
        OMenuItem { text: app.t.send_notes; iconName: "note"; onTriggered: chat.export(sessionMenu.session.id, "notes") }
        OMenuItem {
            text: app.t.export_file; iconName: "export"
            onTriggered: { exportDialog.sessionId = sessionMenu.session.id; exportDialog.title_ = sessionMenu.session.title || app.t.app_name; exportDialog.open() }
        }
        OMenuItem { text: app.t.open_cloud; iconName: "openExternal"; onTriggered: app.openCloud("/apps/assistant/?sessionId=" + sessionMenu.session.id) }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem { text: app.t.delete; iconName: "trash"; onTriggered: win.remove(sessionMenu.session.id) }
    }

    FileDialog {
        id: exportDialog
        property string sessionId
        property string title_
        fileMode: FileDialog.SaveFile
        nameFilters: ["Markdown (*.md)"]
        defaultSuffix: "md"
        currentFile: app.exportUrl(title_)
        onAccepted: chat.export(sessionId, "file:" + app.localPath(selectedFile))
    }

    OMenu {                                  // a Code conversation: on this computer only
        id: codeMenu
        property var session: ({})
        parent: Overlay.overlay
        function openFor(s, item, px, py) {
            session = s
            const p = item.mapToItem(Overlay.overlay, px, py)
            x = Math.min(p.x, Overlay.overlay.width - implicitWidth - 8)
            y = Math.min(p.y, Overlay.overlay.height - implicitHeight - 8)
            open()
        }
        readonly property bool open_: codeMenu.session.id === code.session && codeMenu.session.folder === code.folder
        OMenuItem {
            text: codeMenu.session.pinned ? app.t.unpin : app.t.pin; iconName: "pushpin"
            onTriggered: code.pin(codeMenu.session.folder, codeMenu.session.id, !codeMenu.session.pinned)
        }
        OMenuItem { text: app.t.rename; iconName: "edit"; onTriggered: codeRename.openFor(codeMenu.session) }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem {
            text: app.t.copy_chat; iconName: "copy"
            onTriggered: { if (!codeMenu.open_) win.openCode(codeMenu.session.folder, codeMenu.session.id); code.copyConversation() }
        }
        OMenuItem {
            text: app.t.export_file; iconName: "export"
            onTriggered: { if (!codeMenu.open_) win.openCode(codeMenu.session.folder, codeMenu.session.id)
                           codeExport.title_ = codeMenu.session.title || code.folderName; codeExport.open() }
        }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem { text: app.t.code_open_folder; iconName: "folder"; onTriggered: app.openFolder(codeMenu.session.folder) }
        OMenuItem { text: app.t.code_terminal; iconName: "terminal"; enabled: codeMenu.open_; onTriggered: code.openTerminal() }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem { text: app.t.delete; iconName: "trash"; onTriggered: code.forget(codeMenu.session.folder, codeMenu.session.id) }
    }
    FileDialog {
        id: codeExport
        property string title_
        fileMode: FileDialog.SaveFile
        nameFilters: ["Markdown (*.md)"]
        defaultSuffix: "md"
        currentFile: app.exportUrl(title_)
        onAccepted: code.exportTo(app.localPath(selectedFile))
    }
    ODialog {
        id: codeRename
        property var session: ({})
        title: app.t.rename
        width: Math.min(460, win.width - 48)
        function openFor(s) { session = s; codeField.text = s.title || s.label || ""; open(); codeField.selectAll(); codeField.forceActiveFocus() }
        OTextField { id: codeField; Layout.fillWidth: true; onAccepted: { code.rename(codeRename.session.folder, codeRename.session.id, text); codeRename.close() } }
        footer: [
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: codeRename.close() },
            OButton { kind: "primary"; text: app.t.ok; onClicked: { code.rename(codeRename.session.folder, codeRename.session.id, codeField.text); codeRename.close() } }
        ]
    }
    FolderDialog {
        id: codeFolderDialog
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.HomeLocation)
        title: app.t.code_choose_folder
        onAccepted: win.newCode(app.localPath(selectedFolder))
    }
    BotDialog { id: botDialog }
    BotExportDialog { id: botExport }
    BotMeetDialog { id: botMeet }
    GroupDialog { id: groupDialog }
    OMenu {
        id: botMenu
        property var bot: ({})
        property bool room: false             // opened from the Atelier (its quick card): its state and the panel's tabs first
        parent: Overlay.overlay
        heading: room ? (bot.title || "") : ""
        subheading: !room ? "" : (bot.paused ? app.t.bots_paused : bot.asking ? app.t.atelier_asking
                                  : bot.busy ? app.t.atelier_working : app.t.atelier_free) + (bot.description ? " · " + bot.description : "")
        maxListHeight: room ? 600 : 440
        function openFor(b, item, px, py, fromRoom) {
            bot = b
            room = fromRoom === true
            const p = item.mapToItem(Overlay.overlay, px, py)
            const place = () => {
                x = Math.max(8, Math.min(p.x, Overlay.overlay.width - implicitWidth - 8))
                y = Math.max(8, Math.min(p.y, Overlay.overlay.height - implicitHeight - 8))
            }
            place()
            open()
            Qt.callLater(place)               // its height once the room's rows are laid out
        }
        OMenuItem {
            visible: botMenu.room; height: visible ? implicitHeight : 0
            objectName: "atelierMenuChat"
            text: app.t.atelier_tab_chat; iconName: "chat"
            onTriggered: win.openInAtelier(botMenu.bot.id, "chat")
        }
        OMenuItem {
            visible: botMenu.room; height: visible ? implicitHeight : 0
            text: app.t.atelier_screen; iconName: "screen"
            onTriggered: win.openInAtelier(botMenu.bot.id, win.screenTab(botMenu.bot))
        }
        OMenuItem {
            visible: botMenu.room; height: visible ? implicitHeight : 0
            text: app.t.bots_routines; iconName: "clock"
            onTriggered: win.openInAtelier(botMenu.bot.id, "routines")
        }
        OMenuItem {
            visible: botMenu.room; height: visible ? implicitHeight : 0
            text: app.t.bench_files; iconName: "folder"
            onTriggered: win.openInAtelier(botMenu.bot.id, "files")
        }
        Item {                                 // what it wears in the room (also in its sheet)
            visible: botMenu.room
            width: parent ? parent.width : 0
            height: visible ? accFlow.implicitHeight + 30 : 0
            Text {
                textFormat: Text.PlainText
                x: 12; y: 6
                text: app.t.atelier_accessory
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: win.c.muted
            }
            Flow {
                id: accFlow
                x: 12; y: 24
                width: parent.width - 24
                spacing: 4
                Repeater {
                    model: bots.accessories()
                    AbstractButton {
                        id: accChip
                        required property string modelData
                        readonly property bool on: (botMenu.bot.accessory || "") === modelData
                        objectName: "atelierAcc_" + (modelData || "none")
                        hoverEnabled: true
                        leftPadding: 8; rightPadding: 8; topPadding: 4; bottomPadding: 4
                        onClicked: {
                            bots.setAccessory(botMenu.bot.id, modelData)
                            botMenu.bot = Object.assign({}, botMenu.bot, { accessory: modelData })
                        }
                        contentItem: Text {
                            textFormat: Text.PlainText
                            text: app.t["atelier_acc_" + (accChip.modelData || "none")] || accChip.modelData
                            font.family: "Schibsted Grotesk"; font.pixelSize: 11
                            font.weight: accChip.on ? Font.DemiBold : Font.Normal
                            color: accChip.on ? win.c.text : win.c.muted
                        }
                        background: Rectangle {
                            radius: 10
                            color: accChip.on ? win.c.card : accChip.hovered ? win.c.hover : "transparent"
                            border.width: 1; border.color: accChip.on ? win.c.famCommunicate : win.c.line
                        }
                    }
                }
            }
        }
        Rectangle { visible: botMenu.room; width: parent ? parent.width : 0; height: visible ? 1 : 0; color: win.c.hairline }
        OMenuItem {
            text: app.t.bots_edit; iconName: "edit"
            onTriggered: botDialog.openEdit(botMenu.bot.id)
        }
        OMenuItem {
            text: botMenu.bot.paused ? app.t.bots_resume : app.t.bots_pause; iconName: botMenu.bot.paused ? "play" : "stop"
            onTriggered: bots.setPaused(botMenu.bot.id, !botMenu.bot.paused)
        }
        OMenuItem {
            text: app.t.groups_new_with; iconName: "people"
            onTriggered: groupDialog.openNew(botMenu.bot.id)
        }
        OMenuItem {                           // the Trousseau: given once, taken back here
            visible: !!browser
            height: visible ? implicitHeight : 0
            text: browser && browser.keychainAllowed(botMenu.bot.id || "") ? app.t.browser_keychain_revoke : app.t.browser_keychain_grant
            iconName: "key"
            onTriggered: browser.keychainAllowed(botMenu.bot.id) ? browser.forbidKeychain(botMenu.bot.id) : browser.allowKeychain(botMenu.bot.id)
        }
        OMenuItem {
            text: botMenu.bot.hidden ? app.t.bots_unhide : app.t.bots_hide; iconName: "eye"
            onTriggered: bots.setHidden(botMenu.bot.id, !botMenu.bot.hidden)
        }
        OMenuItem {                           // a Meet conversation to talk to it from anywhere (ornis_core/gateways.py)
            visible: app.connected
            height: visible ? implicitHeight : 0
            text: app.t.bots_meet; iconName: "chat"
            onTriggered: botMeet.openFor(botMenu.bot)
        }
        OMenuItem {
            text: app.t.bots_export; iconName: "export"
            onTriggered: botExport.openFor(botMenu.bot)
        }
        OMenuItem {
            text: app.t.bots_open_folder; iconName: "folder"
            onTriggered: {
                const path = bots.profilePath(botMenu.bot.id)
                if (path) app.openFolder(path)
            }
        }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem {
            text: app.t.delete; iconName: "trash"
            onTriggered: workDialog.ask(
                app.t.bots_delete_title.replace("%1", botMenu.bot.title || botMenu.bot.id),
                app.t.bots_delete_text,
                [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.delete, kind: "danger" }],
                () => bots.remove(botMenu.bot.id))
        }
    }
    OMenu {
        id: groupMenu
        property var group: ({})
        parent: Overlay.overlay
        function openFor(g, item, px, py) {
            group = g
            const p = item.mapToItem(Overlay.overlay, px, py)
            x = Math.min(p.x, Overlay.overlay.width - implicitWidth - 8)
            y = Math.min(p.y, Overlay.overlay.height - implicitHeight - 8)
            open()
        }
        OMenuItem {
            text: app.t.groups_edit; iconName: "edit"
            onTriggered: groupDialog.openEdit(groupMenu.group.id)
        }
        OMenuItem {
            text: app.t.groups_folder_open; iconName: "folder"
            onTriggered: {
                const path = bots.groupFolder(groupMenu.group.id)
                if (path) app.openFolder(path)
            }
        }
        Rectangle { width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem {
            text: app.t.delete; iconName: "trash"
            onTriggered: workDialog.ask(
                app.t.groups_delete_title.replace("%1", groupMenu.group.title || groupMenu.group.id),
                app.t.groups_delete_text,
                [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.delete, kind: "danger" }],
                () => { const open = win.view === "group" && bots.group.id === groupMenu.group.id
                        bots.removeGroup(groupMenu.group.id)
                        if (open) win.view = "code" })
        }
    }
    ProfileDialog { id: profileDialog }
    CommandsDialog { id: commandsDialog }
    ProjectDialog { id: projectDialog }
    Shortcuts { id: shortcutsDialog }
    Settings { id: settings; onProfileRequested: profileDialog.open(); onCommandsRequested: commandsDialog.open(); onDeleteAllRequested: confirmDeleteAll.ask(app.t.delete_all_title,
                                                                         app.t.delete_all_text.replace("%1", app.plural("conversations_count", chat.count)),
                                                                         [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.delete_all, kind: "danger" }],
                                                                         () => { settings.close(); chat.removeAll() }) }
    ChoiceDialog { id: confirmDeleteAll }
    ChoiceDialog { id: confirmDeleteTask }
    ChoiceDialog { id: workDialog }
    CronSheet { id: cronSheet }
    ODialog {
        id: cronConsent
        width: Math.min(460, win.width - 48)
        Text {
            id: cronConsentLead
            textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            font.family: "Schibsted Grotesk"; font.pixelSize: 15
            color: win.c.muted
        }
        footer: [
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: { cron.answerConsent("reject"); cronConsent.close() } },
            OButton { kind: "primary"; text: app.t.ok; onClicked: { cron.answerConsent("allow"); cronConsent.close() } }
        ]
        onClosed: if (cron.waiting) cron.answerConsent("reject")
    }
    Toast { id: toast }
    OMenu {                                  // « Ranger dans une section… »: where the conversation goes
        id: sectionPick
        property var session: ({})
        parent: Overlay.overlay
        heading: app.t.menu_section
        subheading: session.label || session.title || ""
        function openFor(s, px, py) {
            session = s
            x = Math.min(px, Overlay.overlay.width - implicitWidth - 8)
            y = Math.min(py, Overlay.overlay.height - implicitHeight - 8)
            open()
        }
        Repeater {
            model: projects.sections
            OMenuItem {
                required property var modelData
                readonly property bool here: (sectionPick.session.section || "") === modelData.id
                text: modelData.name
                iconName: here ? "check" : ""
                leftPadding: here ? 10 : 38
                onTriggered: if (!here) { projects.place(sectionPick.session.id, modelData.id); toast.show(app.t.section_moved.replace("%1", modelData.name)) }
            }
        }
        Rectangle { visible: projects.sections.length > 0; width: parent ? parent.width : 0; height: 1; color: win.c.hairline }
        OMenuItem { text: app.t.section_new_in; iconName: "plus"; onTriggered: sectionDialog.openNew(sectionPick.session.id) }
        OMenuItem {
            visible: (sectionPick.session.section || "") !== ""
            text: app.t.menu_no_section; iconName: "close"
            onTriggered: projects.place(sectionPick.session.id, "")
        }
    }
    ODialog {                                // a section of the list: a new one (with the conversation it came from), or renamed
        id: sectionDialog
        property string sectionId            // "" : a new one
        property string sessionId
        title: sectionId ? app.t.section_rename : app.t.section_new_title
        width: Math.min(420, win.width - 48)
        function openNew(session) { sectionId = ""; sessionId = session || ""; sectionField.text = ""; open(); sectionField.forceActiveFocus() }
        function openRename(id, name) { sectionId = id; sessionId = ""; sectionField.text = name; open(); sectionField.selectAll(); sectionField.forceActiveFocus() }
        function done() {
            const name = sectionField.text.trim()
            if (!name) return
            if (sectionId) projects.renameSection(sectionId, name)
            else projects.createSection(name, sessionId)
            close()
        }
        OTextField {
            id: sectionField
            Layout.fillWidth: true
            placeholderText: app.t.section_name_hint
            Accessible.name: app.t.section_name
            maximumLength: 60
            onAccepted: sectionDialog.done()
        }
        footer: [
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: sectionDialog.close() },
            OButton { kind: "primary"; text: sectionDialog.sectionId ? app.t.ok : app.t.section_create
                      enabled: sectionField.text.trim() !== ""; onClicked: sectionDialog.done() }
        ]
    }
    ODialog {
        id: renameDialog
        property string sessionId
        title: app.t.rename
        width: Math.min(460, win.width - 48)
        function openFor(id, current) { sessionId = id; field.text = current; open(); field.selectAll(); field.forceActiveFocus() }
        OTextField {
            id: field
            Layout.fillWidth: true
            onAccepted: { chat.rename(renameDialog.sessionId, text); renameDialog.close() }
        }
        footer: [
            Item { Layout.fillWidth: true },
            OButton { text: app.t.cancel; onClicked: renameDialog.close() },
            OButton { kind: "primary"; text: app.t.ok; onClicked: { chat.rename(renameDialog.sessionId, field.text); renameDialog.close() } }
        ]
    }
}
