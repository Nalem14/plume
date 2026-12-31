// Notes: the sidebar, then the page shown: the home (where one writes at once, and the notes as cards), an open note with the
// list of its folder and its margin, the journal, or « Demander ». The side columns step aside to write
// (Ctrl+Maj+E), and the sidebar on its own when the window is narrow.
// Signed out or loading for the first time, it shows only that state. The window of Notes (Main.qml) and the
// Notes module of Plume both show this view; they bring it up (raiseWanted) and close it their own way.
import QtCore as Std
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtQuick.Window
import "book"
import "components"

Item {
    id: win
    readonly property var c: theme.c
    readonly property bool wide: width >= 1120
    readonly property bool narrow: width < 900
    readonly property bool focusMode: !!app.prefs.focus_mode
    readonly property bool ready: app.connected && notes.state === "ready"
    // shortcuts only while the view is the one shown (Plume keeps its other modules in the same window)
    readonly property bool shown: ready && visible
    // its own window (Plume sets it to false: its rail marks the module, and Ctrl+1… switch modules)
    property bool viewKeys: true
    // what Ornis hides on the right, laid over the page on half a screen: what is said at the bottom stays beside it
    property real covered: 0
    property string selected: ""
    // home | note | journal | ask; « À l'ouverture : dernière note » starts on that note, as before there was a home
    property string page: ""
    readonly property bool writing: page === "note"
    // a book is open: its pages have the whole window (qml/book)
    readonly property bool inBook: page === "books" && bookMode.opened
    function begin() {
        if (page !== "" || !ready) return
        if (desk.prefs.start === "last") {
            const last = notes.resolve(app.prefs.last_note || "") || (notes.items.length ? notes.items[0].key : "")
            if (last) { openNote(last); return }
        }
        page = "home"
    }
    onReadyChanged: begin()
    Component.onCompleted: begin()
    onSelectedChanged: if (selected) { page = "note"; if (selected.indexOf(":") < 0) app.setPref("last_note", selected) }
    onPageChanged: { if (page !== "note" && selected) { editor.flush(); selected = "" } if (page !== "journal") journal.flush(); if (page !== "books") bookMode.leave() }
    function goHome() { editor.flush(); if (notes.folder === "trash") notes.setFolder("all"); page = "home" }
    function openJournal(day) { page = "journal"; journal.open(day || "") }
    function show(p) { sidebarMenu.close(); if (p === "journal") openJournal(""); else if (p === "ask") askNotes(""); else if (p === "books") { page = "books"; bookMode.shelf() } else goHome() }
    // a folder, a tag, a view: its notes as cards; the bin keeps its list beside the text
    function place() { page = notes.folder === "trash" ? "note" : "home" }
    property alias toast: toast
    property alias quickNoteOpen: quickNote.visible
    signal raiseWanted()
    signal quickClosed()

    function bringUp() { raiseWanted() }
    function flush() { editor.flush(); books.flush() }
    // a scene, a card, a book open in their book; plain: as a note all the same
    function inItsBook(key) {
        const at = books.placeOf(key)
        if (!at.book) return false
        editor.flush()
        page = "books"
        bookMode.open(at.book, at.page, at.key, { at: "start", focus: false })
        return true
    }
    function resumeBook(key, scene) { editor.flush(); page = "books"; bookMode.resume(key, scene) }
    function openPlain(key) { bookMode.leave(); selected = key; if (page !== "note") page = "note" }
    function putInBook(key, item) {
        const list = books.writable(), into = b => [{ head: books.say("inBookAs", { t: b.title }) }, { icon: "note", text: books.t.asScene, sub: books.t.asScene_s, run: () => { books.put(key, b.key, "scene"); inItsBook(key) } }, { icon: "folder", text: books.t.asResearch, run: () => { if (selected === key) goHome(); books.put(key, b.key, "research") } }, { icon: "cut", text: books.t.asCut, run: () => { if (selected === key) goHome(); books.put(key, b.key, "cut") } }]
        editor.flush()
        bookChooser.show(item, !list.length ? [{ icon: "plus", text: books.t.newBook, run: () => { page = "books"; bookMode.shelf(); bookMode.newBook() } }] : list.length === 1 ? into(list[0]) : [{ head: books.t.inBook }].concat(list.map(b => ({ icon: "book", text: b.title, menu: () => into(b) }))))
    }
    Choose { id: bookChooser }
    function openNote(key) {
        if (!key) return
        if (inItsBook(key)) return
        const d = notes.detail(key)
        if (!d.key) return
        if (notes.folder === "trash" || (notes.folder !== "all" && notes.folder !== "folder:" + d.folder))
            notes.setFolder("all")
        notes.setQuery("")
        sidebar.setSearch("")
        selected = key
    }
    // from the home: the note opens beside the list it comes from
    function openHere(key) { if (key && !inItsBook(key)) selected = key }
    function newNote() {
        if (notes.folder === "trash")
            notes.setFolder("all")
        editor.flush()
        const tagged = notes.folder.indexOf("tag:") === 0
        selected = notes.create("")
        if (tagged) Qt.callLater(editor.focusStart)       // the tag is below: the title is typed above it
    }
    function newFrom(template) {
        if (notes.folder === "trash") notes.setFolder("all")
        editor.flush()
        selected = notes.createFrom(template)
        Qt.callLater(editor.focusText)
    }
    function daily() { editor.flush(); openJournal("") }
    function toggleFocus() { if (inBook) { bookMode.toggleCalm(); return } app.setPref("focus_mode", !focusMode) }
    // Ctrl+F: in the note when it is being written, else among all the notes
    function find(withReplace) {
        if (inBook) { bookMode.find(); return }
        if (selected && (editor.textFocused || editor.findOpen || withReplace)) editor.openFind(withReplace)
        else searchAll()
    }
    function searchAll() {
        if (page === "journal" || page === "ask" || page === "books") goHome()
        if (focusMode) app.setPref("focus_mode", false)
        if (narrow) { sidebarMenu.open(); Qt.callLater(() => { if (sidebarLoader.item) sidebarLoader.item.focusSearch() }) }
        else sidebar.focusSearch()
    }
    // what is lent to the one Ornis, the panel beside (Ctrl+J; lender.py): the book open, or the note
    property bool beside: false                 // it is open (the window of Notes alone: Main.qml)
    readonly property string lent: !app.connected ? "" : inBook ? "book:" + books.key : page === "note" && selected && selected.indexOf(":") < 0 ? "note:" + selected : ""
    onLentChanged: lender.show(lent)
    function lendChosen() { if (page === "note" && selected) lender.choose(selected, editor.selection().text) }
    Connections {
        target: lender
        function onLookAsked() { editor.flush() }
        function onMissing(message) { toast.show(message) }
    }
    // « Poser une question sur cette note »: Ornis beside, on a new conversation (without a panel, the page « Demander »)
    function askNote(key) { editor.flush(); if (!lender.ask()) askNotes("", "note:" + key) }
    function askNotes(q, scope) { editor.flush(); page = "ask"; asks.start(q, scope) }
    // what is said, photographed or drawn goes in the open note, or makes one
    function voice() { voiceDialog.start(writing ? editor : null) }
    function photo() { photoDialog.start(writing ? editor : null) }
    function draw(ref) { drawDialog.start(writing ? editor : null, ref) }
    function noted(key) { toast.show(app.t.noted, app.t.open, () => win.openNote(key)) }
    // several notes at once, and what a note is given to
    function tagNotes(keys) { editor.flush(); tagDialog.openFor(keys) }
    function mergeNotes(keys) { editor.flush(); const n = keys.length, key = desk.merge(keys); if (key) toast.show(app.plural("merged", n), app.t.open, () => win.openNote(key)) }
    property var summing: ({})                      // the summaries on their way: {request: keys}
    function sumNotes(keys) {
        editor.flush()
        toast.show(app.t.ornis_reads.replace("%1", app.plural("notes_count", keys.length)))
        summing[ornis.ask("summary", { text: desk.together(keys) })] = keys
    }
    function exportNotes(keys, folder) { editor.flush(); archive.keys = keys; archive.folder = folder; archive.open() }
    function sendNote(key) { sendDialog.openFor(key) }
    function makeCard(key, line) { cardDialog.start(key, line) }
    function showDetails(key) { editor.flush(); detailsDialog.openFor(key) }
    function readImage(key, ref) { notes.imageFile(key, ref) }
    function askOrnis(kind) { if (selected) editor.propose(kind) }
    function findTasks(key) { tasksDialog.find(key) }
    function openSettings() { settings.open() }
    // Delete: to « Récemment supprimées » with « Annuler »; from there, for good after a question
    function remove(keys) {
        if (!keys.length) return
        if (keys[0].indexOf("trash:") === 0 || keys[0].indexOf("deleted:") === 0) {
            purgeDialog.ask(keys.length > 1 ? app.plural("purge_many", keys.length) : app.t.purge_title, app.t.purge_text,
                            [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.delete_forever, kind: "danger" }],
                            () => { notes.purge(keys); list.chosen = [] })
            return
        }
        editor.flush()
        notes.delete(keys)
        list.chosen = []
    }

    function emptyTrash() {
        purgeDialog.ask(app.t.trash_empty_title, app.plural("trash_empty_text", notes.items.length),
                        [{ id: "cancel", text: app.t.cancel }, { id: "yes", text: app.t.delete_forever, kind: "danger" }],
                        () => { notes.emptyTrash(); list.chosen = [] })
    }

    Connections {
        target: app
        function onToast(message) { toast.show(message) }
        function onRaiseRequested() { win.bringUp() }
        function onShowRequested(ref) { const k = notes.resolve(ref); if (k) { win.openNote(k); win.bringUp() } }
        // a link to one line of it
        function onLineRequested(ref, words) { const k = notes.resolve(ref); if (k) { win.openNote(k); Qt.callLater(() => editor.showLine(words)); win.bringUp() } }
        function onActionRequested(action, value) {
            if (action === "new") { win.bringUp(); win.newNote() }
            else if (action === "daily") { win.bringUp(); win.daily() }
            else if (action === "quick") quickNote.start()
            else if (action === "folder") notes.setFolder("folder:" + value)
            else if (action === "search") { sidebar.setSearch(value); win.bringUp() }
            else if (action === "files") { const k = notes.from_files(JSON.parse(value)); if (k) { win.openNote(k); win.bringUp() } }
        }
    }
    Connections {
        target: notes
        function onFolderChanged() {
            if (notes.query !== "" && (win.page === "journal" || win.page === "ask" || win.page === "books")) win.page = "home"
            if (notes.folder === "trash" && win.page === "home") win.page = "note"
            if (win.page !== "note") return
            if (notes.items.length && !notes.items.some(r => r.key === win.selected))
                win.selected = notes.items[0].key
            else if (!notes.items.length && notes.folder !== "trash")
                win.selected = ""
        }
        function onCreated(key) { win.openNote(key) }
        function onStateChanged() { aboutTimer.restart() }
        // the first note opens with the window, and after the open one left the list
        function onChanged() {
            if (win.page === "note" && win.selected === "" && notes.items.length && notes.folder !== "trash")
                win.selected = notes.items[0].key
        }
        function onDone(what, ok, message) {
            if (!ok) problem.tell(message)
            else if (what === "deleted") toast.show(message, app.t.undo, () => notes.undoDelete(), 6)
            else if (message) toast.show(message)
        }
    }

    Connections {
        target: ornis
        function onAnswered(id, kind, value) {
            const keys = win.summing[id]
            if (!keys) return
            delete win.summing[id]
            const key = desk.summed(keys, String(value || ""))
            if (key) win.openNote(key)
        }
        function onFailed(id, kind, message) { if (win.summing[id]) { delete win.summing[id]; problem.tell(message) } }
    }
    Connections { target: notes; function onImageReady(key, path) { photoDialog.editor = key === win.selected && editor.editable ? editor : null; photoDialog.take("file://" + (path[0] === "/" ? "" : "/") + path) } }

    Shortcut { sequence: "Ctrl+N"; enabled: win.shown; onActivated: win.newNote() }
    Shortcut { sequence: "Ctrl+F"; enabled: win.shown; onActivated: win.find(false) }
    Shortcut { sequence: "Ctrl+H"; enabled: win.shown && win.selected !== ""; onActivated: win.find(true) }
    Shortcut { sequence: "Ctrl+Shift+F"; enabled: win.shown; onActivated: win.searchAll() }
    Shortcut { sequence: "F3"; enabled: win.shown && editor.findOpen; onActivated: editor.findStep(false) }
    Shortcut { sequence: "Shift+F3"; enabled: win.shown && editor.findOpen; onActivated: editor.findStep(true) }
    Shortcut { sequence: "Escape"; enabled: win.shown && editor.findOpen; onActivated: editor.closeFind() }
    Shortcut { sequences: ["Alt+Left", "Alt+Home"]; enabled: win.shown && win.page !== "home"; onActivated: if (win.inBook) bookMode.shelf(); else win.goHome() }
    Shortcut { sequence: "Ctrl+,"; enabled: win.shown && win.viewKeys; onActivated: settings.open() }
    Shortcut { sequence: "Ctrl+Shift+N"; enabled: win.shown; onActivated: quickNote.start() }
    Shortcut { sequence: "Ctrl+Shift+D"; enabled: win.shown; onActivated: win.daily() }
    Shortcut { sequence: "Ctrl+Shift+E"; enabled: win.shown; onActivated: win.toggleFocus() }
    // Ornis beside, as in Plume (which has its own Ctrl+J); « Demander à vos notes » stays a button
    Shortcut { sequence: "Ctrl+J"; enabled: win.shown && win.viewKeys; onActivated: if (!lender.toggle()) win.askNotes("") }
    Shortcut { sequence: "Ctrl+P"; enabled: win.shown && win.selected !== ""; onActivated: { editor.flush(); notes.printNote(win.selected) } }
    Shortcut { sequence: "Ctrl+Shift+P"; enabled: win.shown && win.selected !== ""; onActivated: notes.togglePin(win.selected) }
    function openShortcuts() { shortcutSheet.open() }
    Shortcut { sequences: ["Ctrl+/", "F1"]; enabled: win.shown; onActivated: win.openShortcuts() }
    Shortcut { sequence: "Ctrl+Shift+M"; enabled: win.shown && win.inBook; onActivated: bookMode.toggleMargin() }
    Shortcut { sequence: "Escape"; enabled: win.shown && win.inBook && !editor.findOpen; onActivated: bookMode.back() }
    Repeater { model: bookMode.tabs.length; Item { required property int index; Shortcut { sequence: "Alt+" + (index + 1); enabled: win.shown && win.inBook; onActivated: bookMode.go(bookMode.tabs[index].page) } } }
    Shortcut { sequence: "F5"; enabled: win.shown; onActivated: notes.refresh() }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        visible: win.ready

        // the family band down the window's edge (in Plume, its rail marks the module instead)
        Band { Layout.fillHeight: true; visible: win.viewKeys; color: win.c.famOrganize }
        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: win.wide ? 280 : 248
            visible: !(win.focusMode && win.writing) && !win.narrow && !win.inBook
            page: win.page
            onPageRequested: p => win.show(p)
            onPlaceChosen: win.place()
            onToList: win.writing ? list.focusList() : homePage.focusCards()
            onSettingsRequested: settings.open()
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: win.c.hairline; visible: sidebar.visible }
        NoteList {
            id: list
            Layout.fillHeight: true
            Layout.preferredWidth: win.wide ? 330 : 280
            // a small window with the margin open: the list leaves its place to the text
            visible: win.writing && !win.focusMode && !(editor.marginWanted === true && win.width < 1000 && win.selected !== "" && notes.folder !== "trash")
            // narrow: the sidebar is a menu at the top of the list
            compact: win.narrow
            onFolderMenuRequested: item => sidebarMenu.openAt(item)
            selected: win.selected
            onPicked: key => { editor.flush(); win.selected = key }
            onNewNote: win.newNote()
            onNewFrom: template => win.newFrom(template)
            onDailyRequested: win.daily()
            onDeleteRequested: keys => win.remove(keys)
            onEmptyRequested: win.emptyTrash()
            onMoveRequested: keys => moveDialog.openFor(keys)
            onTasksRequested: key => tasksDialog.openFor(key)
            onShareRequested: key => shareDialog.openFor(key)
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: win.c.hairline; visible: list.visible }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Home {
                id: homePage
                anchors.fill: parent
                visible: win.page === "home"
                compact: win.narrow
                onPicked: key => win.openHere(key)
                onNewNote: win.newNote()
                onNewFrom: template => win.newFrom(template)
                onJournalRequested: iso => win.openJournal(iso)
                onVoiceRequested: win.voice()
                onPhotoRequested: win.photo()
                onDrawingRequested: win.draw("")
                onTidyRequested: tidyDialog.start()
                onDeleteRequested: keys => win.remove(keys)
                onMoveRequested: keys => moveDialog.openFor(keys)
                onTasksRequested: key => tasksDialog.openFor(key)
                onShareRequested: key => shareDialog.openFor(key)
                onFoldersRequested: sidebarMenu.openAt(homePage)
                onNoted: key => win.noted(key)
            }
            BookMode {
                id: bookMode
                objectName: "bookMode"
                anchors.fill: parent
                visible: win.page === "books"
                compact: win.narrow
                onNoteRequested: key => win.openPlain(key)
                onFoldersRequested: sidebarMenu.openAt(bookMode)
            }
            Journal { id: journal; anchors.fill: parent; visible: win.page === "journal"; compact: win.narrow; onPicked: key => win.openNote(key); onFoldersRequested: sidebarMenu.openAt(journal) }
            AskView { id: asks; anchors.fill: parent; visible: win.page === "ask"; compact: win.narrow; onOpenAt: (key, words) => { win.openNote(key); Qt.callLater(() => editor.showLine(words)) } onFoldersRequested: sidebarMenu.openAt(asks) }
            Editor {
                id: editor
                visible: win.writing
                homeButton: true
                onHomeRequested: win.goHome()
                onVoiceRequested: win.voice()
                onPhotoRequested: win.photo()
                onDrawingRequested: ref => win.draw(ref)
                focusMode: win.focusMode
                onFocusToggled: win.toggleFocus()
                onOpenRequested: key => win.openNote(key)
                onVersionsRequested: key => versionsDialog.openFor(key)
                onConflictRequested: copy => conflictDialog.openFor(copy)
                anchors.fill: parent
                key: win.selected
                onDeleteRequested: keys => win.remove(keys)
                onAskRequested: win.askNotes("")
                onPickedChanged: aboutTimer.restart()
                onTasksRequested: key => tasksDialog.openFor(key)
                onShareRequested: key => shareDialog.openFor(key)
                onNewNoteRequested: win.newNote()
                onToastRequest: message => toast.show(message)
                onToastAction: (message, back) => toast.show(message, app.t.undo, back)
            }
        }
    }

    EmptyState {
        anchors.fill: parent
        visible: !app.connected
        iconName: "notes-app"
        title: app.t.welcome_title
        lead: app.t.welcome_lead
        actionText: app.t.welcome_action
        onActivated: app.openConnect()
    }
    Rectangle {
        anchors.fill: parent
        visible: app.connected && notes.state !== "ready"
        color: win.c.bg
        Skeleton { anchors.fill: parent; anchors.margins: 28; visible: notes.state === "loading"; tone: win.c.line; lead: false; rows: 8; Accessible.name: app.t.loading }
        EmptyState {
            anchors.fill: parent
            visible: notes.state === "offline_first" || notes.state === "error_first"
            iconName: notes.state === "offline_first" ? "offline" : "warning"
            title: notes.state === "offline_first" ? app.t.first_offline_title : app.t.first_error_title
            lead: notes.state === "offline_first" ? app.t.first_offline_lead : app.t.first_error_lead
            actionText: app.t.retry
            actionIcon: "refresh"
            onActivated: notes.refresh()
        }
    }

    // the window narrow: the sidebar opens over the list
    Popup {
        id: sidebarMenu
        property string folderShown
        function openAt(item) { open() }
        onAboutToShow: folderShown = notes.folder
        x: 0; y: 0
        width: 280; height: win.height
        padding: 0
        modal: true
        focus: true                       // Échap closes it, also once a dialog opened from it is closed
        Overlay.modal: Rectangle { color: win.c.scrim }
        contentItem: Item {
            Loader {
                id: sidebarLoader
                anchors.fill: parent
                active: sidebarMenu.opened
                sourceComponent: Sidebar {
                    page: win.page
                    onPageRequested: p => win.show(p)
                    onPlaceChosen: { sidebarMenu.close(); win.place() }
                    onToList: { sidebarMenu.close(); if (win.writing) list.focusList(); else homePage.focusCards() }
                    onSettingsRequested: { sidebarMenu.close(); settings.open() }
                }
            }
        }
        Connections { target: notes; function onFolderChanged() { if (notes.folder !== sidebarMenu.folderShown) sidebarMenu.close() } }
    }
    // a note opened from search results: the words found are shown in it
    Connections {
        target: win
        function onSelectedChanged() { Qt.callLater(() => editor.showWords(notes.query)) }
    }

    Timer { id: aboutTimer; interval: 400; onTriggered: win.lendChosen() }
    Item { anchors.fill: parent; anchors.rightMargin: win.covered; z: 50; Toast { id: toast } }
    VersionsDialog { id: versionsDialog; editor: editor }
    ConflictDialog { id: conflictDialog; onOpenRequested: key => win.openNote(key) }
    ChoiceDialog { id: purgeDialog }
    ProblemDialog { id: problem }
    VoiceDialog { id: voiceDialog; onNoted: key => win.noted(key) }
    PhotoDialog { id: photoDialog; onNoted: key => win.noted(key) }
    DrawDialog { id: drawDialog; onNoted: key => win.noted(key) }
    TidyDialog { id: tidyDialog }
    TasksDialog { id: tasksDialog }
    MoveDialog { id: moveDialog }
    ShareDialog { id: shareDialog }
    TagDialog { id: tagDialog; onAdded: { list.chosen = []; homePage.chosen = [] } }
    SendDialog { id: sendDialog }
    CardDialog { id: cardDialog }
    DetailsDialog { id: detailsDialog }
    FileDialog {
        id: archive
        property var keys: []
        property string folder
        fileMode: FileDialog.SaveFile
        title: app.t.export_many.replace("…", "")
        nameFilters: ["ZIP (*.zip)"]
        defaultSuffix: "zip"
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DocumentsLocation)
        selectedFile: Std.StandardPaths.writableLocation(Std.StandardPaths.DocumentsLocation) + "/" + encodeURIComponent(desk.archiveName())
        onAccepted: desk.export(keys, folder, selectedFile.toString())
    }
    SettingsDialog { id: settings }
    // the keys are bound above and in NoteText.qml: change both together
    ShortcutSheet {
        id: shortcutSheet
        title: app.t.shortcuts_title
        groups: [
            { title: app.t.kb_notes, keys: [["Ctrl+N", app.t.new_note], ["Ctrl+Maj+N", app.t.quick_note], ["Ctrl+Maj+D", app.t.daily_note], ["Alt+←", app.t.back_home],
                ["Ctrl+Maj+P", app.t.kb_pin], ["Suppr", app.t.kb_delete], ["Ctrl+Maj+E", app.t.focus_on], ["Ctrl+P", app.t.print.replace("…", "")],
                ["Ctrl+Maj+F", app.t.kb_find_all], ["Ctrl+,", app.t.settings], ["Ctrl+/ · F1", app.t.kb_help]] },
            { title: app.t.kb_writing, keys: [["Ctrl+B · Ctrl+I · Ctrl+U · Ctrl+Maj+X", app.t.kb_format], ["Ctrl+Maj+T · Ctrl+Maj+H · Ctrl+Maj+B", app.t.kb_blocks],
                ["Ctrl+Maj+L", app.t.checklist], ["Ctrl+Maj+7 · Ctrl+Maj+8", app.t.kb_lists], ["Tab · Maj+Tab", app.t.kb_indent], ["Alt+↑ · Alt+↓", app.t.kb_move_line],
                ["Ctrl+K", app.t.kb_link], ["Ctrl+Maj+K", app.t.link_to], ["Ctrl+Maj+M", app.t.margin], ["Ctrl+Alt+M", app.t.comment], ["Ctrl+Alt+← · Ctrl+Alt+→", app.t.comment_prev + " · " + app.t.comment_next.toLowerCase()], ["Ctrl+Alt+R", app.t.remind.replace("…", "")], ["Ctrl+F", app.t.kb_find], ["Ctrl+H", app.t.replace]] }
        ]
    }
    QuickNote { id: quickNote }
}
