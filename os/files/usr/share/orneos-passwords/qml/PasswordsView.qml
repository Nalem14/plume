// Mots de passe: the sidebar (search, category tiles, folders), the list, then the selected entry.
// Locked, signed out or loading, it shows only that state. The window of Mots de passe (Main.qml) and the
// module of Plume both show this view; they bring it up (raiseWanted) their own way.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: win
    readonly property var c: theme.c
    readonly property bool wide: width >= 1080
    property string selected: ""            // entry id, or a Wi-Fi uuid in the Wi-Fi category
    property string category: vault.category
    // looked at: what changes elsewhere then shows within seconds (Keeper.setWatching)
    readonly property bool watching: shown && Qt.application.state === Qt.ApplicationActive
    onWatchingChanged: vault.setWatching(watching)
    property string mode: "view"            // view | edit | new
    readonly property bool editing: mode !== "view"      // Plume's updates wait for it
    property var draft: ({})                // what a new entry starts with (a scanned code, a generated password)
    readonly property bool ready: app.connected && !lock.locked && (vault.state === "ready")
    // shortcuts only while the view is the one shown (Plume keeps its other modules in the same window)
    readonly property bool shown: ready && visible
    // its own window (Plume sets it to false: its rail marks the module)
    property bool viewKeys: true
    signal raiseWanted()

    Component.onCompleted: if (wifi.available) wifi.load()
    // another module of Plume in front counts as away, like a window behind (lock_minutes)
    onVisibleChanged: lock.setShown(visible)

    function select(id) {
        if (mode !== "view" && !detail.confirmLeave(() => select(id)))
            return
        mode = "view"
        selected = id
    }
    function newEntry(start) {
        if (mode !== "view" && !detail.confirmLeave(() => newEntry(start)))
            return
        mode = "view"                       // one being made already: the editor starts again
        if (vault.category === "wifi" || vault.category === "trash")
            vault.setCategory("all")
        draft = start || {}
        selected = ""
        mode = "new"
    }
    // the window closes: an entry being typed is not thrown away without a word
    function canLeave(then) { return mode === "view" || !ready || detail.confirmLeave(then) }
    // asked from outside (KRunner, a link of the browser) while locked: done once unlocked, not over the lock
    property var later: null
    function whenReady(fn) { if (ready) fn(); else later = fn }
    onReadyChanged: if (ready && later) { const fn = later; later = null; Qt.callLater(fn) }
    // what a folder or a tag of the list, a crumb or an entry opens: the search goes away with it
    function show(category) { sidebar.show(category) }
    function edit() { if (selected) mode = "edit" }
    function closeEditor(id) {
        mode = "view"
        if (id) selected = id
    }
    function copySelected(what) {
        if (!ready || !selected || vault.category === "wifi")
            return
        const d = vault.detail(selected)
        if (what === "password") app.copy(d.password || "", "password")
        else if (what === "username") app.copy(d.username || "", "username")
        else if (what === "code" && d.otp) app.copy(vault.code(selected).code, "code")
    }

    Connections {
        target: app
        function onToast(message) { toast.show(message) }
        function onCopied(what) {
            if (what === "password" || what === "code" || what === "wifi" || what === "field")
                toast.show(app.t["copied_" + (what === "field" ? "password" : what)] + " · "
                           + app.t.copied_clears.replace("%1", app.prefs.clipboard_seconds))
            else if (what !== "silent")
                toast.show(app.t.copied)
        }
        function onRaiseRequested() { win.raiseWanted() }
        function onShowRequested(id) {
            win.whenReady(() => {
                win.show(vault.category === "wifi" || vault.category === "trash" ? "all" : vault.category)
                win.select(id)
            })
        }
        function onActionRequested(action, value) {
            win.whenReady(() => {
                if (action === "new") win.newEntry()
                else if (action === "security") win.show("security")
                else if (action === "wifi") win.show("wifi")
                else if (action === "generator") generatorDialog.open()
                else if (action === "otpauth") codeSetup.openWith(value, "")
            })
        }
    }

    Connections {
        target: vault
        function onCategoryChanged() {
            const same = vault.real(win.category) === vault.category     // a folder made here got its id of the cloud
            win.category = vault.category
            if (win.mode === "view" && !same) {
                const first = vault.items.find(r => r.kind === "entry" || vault.category === "trash")
                win.selected = vault.category === "wifi" || !first ? "" : first.id
            }
        }
        function onRenamed(from, to) { if (win.selected === from) win.selected = to }
        function onActed(message, undoable) { toast.show(message, undoable ? app.t.undo : "", undoable ? () => vault.undo() : null, undoable ? 7 : 3) }
        // what the window showed done and the cloud refused: said in a dialog (the change was undone)
        function onDone(what, ok, message) {
            if (!ok && message)
                (["history", "recipients", "settings"].indexOf(what) >= 0 ? toast.show(message) : problem.tell(message))
        }
    }
    Connections {
        target: lock
        function onChanged() {
            if (lock.locked) {
                generatorDialog.close(); shareDialog.close(); settings.close(); codeSetup.close()
                importDialog.close(); ornisDialog.close(); problem.close(); shortcutSheet.close(); moveDialog.closeAll(); tagsDialog.closeAll(); qrDialog.close()
                // …and the menus: « Copier le mot de passe » left open would still answer over the lock
                sidebar.closeAll(); list.closeAll(); detail.closeAll(); toast.hide()
            }
        }
    }

    Shortcut { sequence: "Ctrl+N"; enabled: win.shown; onActivated: win.newEntry() }
    Shortcut { sequence: "Ctrl+F"; enabled: win.shown; onActivated: sidebar.focusSearch() }
    Shortcut { sequence: "Ctrl+,"; enabled: win.shown; onActivated: settings.open() }
    Shortcut { sequence: "Ctrl+L"; enabled: win.visible && lock.available && !lock.locked; onActivated: lock.lock() }
    Shortcut { sequence: "Ctrl+G"; enabled: win.shown; onActivated: generatorDialog.open() }
    // in a field, Ctrl+C stays the field's own
    Shortcut { sequence: "Ctrl+C"; enabled: win.shown && win.mode === "view"; onActivated: win.copySelected("password") }
    Shortcut { sequence: "Ctrl+Shift+C"; enabled: win.shown && win.mode === "view"; onActivated: win.copySelected("username") }
    Shortcut { sequence: "Ctrl+Alt+C"; enabled: win.shown && win.mode === "view"; onActivated: win.copySelected("code") }
    function openShortcuts() { shortcutSheet.open() }
    Shortcut { sequences: ["Ctrl+/", "F1"]; enabled: win.shown; onActivated: win.openShortcuts() }
    Shortcut { sequence: "F5"; enabled: win.shown; onActivated: vault.refresh() }

    // ---- the app ---------------------------------------------------------------------------------------
    RowLayout {
        anchors.fill: parent
        spacing: 0
        visible: win.ready

        // the family band down the window's edge (in Plume, its rail marks the module instead)
        Band { Layout.fillHeight: true; visible: win.viewKeys; color: win.c.famTools }
        Sidebar {
            id: sidebar
            Layout.fillHeight: true
            Layout.preferredWidth: win.wide ? 268 : 244
            onToList: list.focusList()
            onSettingsRequested: settings.open()
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: win.c.hairline }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Toolbar {
                Layout.fillWidth: true
                onNewRequested: win.newEntry()
                onGeneratorRequested: generatorDialog.open()
                onOpened: category => win.show(category)
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 0

                EntryList {
                    id: list
                    Layout.fillHeight: true
                    Layout.preferredWidth: win.wide ? 340 : 290
                    selected: win.selected
                    editing: win.mode !== "view"
                    onPicked: id => win.select(id)
                    onOrnisPlan: ornisDialog.plan()
                    onOpened: category => win.show(category)
                    onMoveRequested: ids => moveDialog.openFor(ids)
                    onTagsRequested: ids => tagsDialog.openFor(ids)
                    onShareRequested: ids => shareDialog.openFor(ids)
                    onQrRequested: id => qrDialog.openFor(id)
                    onEditRequested: id => { win.select(id); if (win.selected === id) win.edit() }
                    onNewRequested: win.newEntry()
                }
                Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: win.c.hairline }

                Item {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Detail {
                        id: detail
                        anchors.fill: parent
                        visible: vault.category !== "wifi"
                        entryId: win.selected
                        mode: win.mode
                        draft: win.draft
                        onEditRequested: win.edit()
                        onDone: id => win.closeEditor(id)
                        onShareRequested: id => shareDialog.openFor([id])
                        onMoveRequested: id => moveDialog.openFor([id])
                        onQrRequested: id => qrDialog.openFor(id)
                        onOpened: category => win.show(category)
                        onCodeRequested: (id, uri) => codeSetup.openWith(uri, id)
                        onOrnisTwofa: (site, label) => ornisDialog.twofa(site, label)
                        onImportRequested: importDialog.start()
                    }
                    WifiDetail {
                        anchors.fill: parent
                        visible: vault.category === "wifi"
                        uuid: win.selected
                    }
                }
            }
        }
    }

    // ---- the other states ------------------------------------------------------------------------------
    EmptyState {
        anchors.fill: parent
        visible: !app.connected
        iconName: "key"
        title: app.t.welcome_title
        lead: app.t.welcome_lead
        actionText: app.t.welcome_action
        onActivated: app.openConnect()
    }

    LockScreen {
        anchors.fill: parent
        visible: app.connected && lock.locked
    }

    Rectangle {
        anchors.fill: parent
        visible: app.connected && !lock.locked && vault.state !== "ready"
        color: win.c.bg
        ColumnLayout {
            anchors.centerIn: parent
            width: Math.min(460, parent.width - 64)
            spacing: 0
            visible: vault.state === "loading"
            Skeleton { Layout.fillWidth: true; Layout.preferredHeight: 6 * 44; tone: theme.c.line; rows: 6; Accessible.name: app.t.loading }
        }
        EmptyState {
            anchors.fill: parent
            visible: vault.state === "offline_first" || vault.state === "error_first"
            iconName: vault.state === "offline_first" ? "offline" : "warning"
            title: vault.state === "offline_first" ? app.t.first_offline_title : app.t.first_error_title
            lead: vault.state === "offline_first" ? app.t.first_offline_lead : app.t.first_error_lead
            actionText: app.t.retry
            actionIcon: "refresh"
            onActivated: vault.refresh()
        }
        EmptyState {
            anchors.fill: parent
            visible: vault.state === "cse"
            iconName: "lock"
            title: app.t.cse_title
            lead: app.t.cse_lead
            actionText: app.t.open_cloud
            actionIcon: "cloud"
            onActivated: app.openCloud("/apps/passwords/")
        }
    }

    Toast { id: toast }
    ProblemDialog { id: problem }

    GeneratorDialog {
        id: generatorDialog
        onSaveAs: password => win.newEntry({ password: password })
    }
    ShareDialog { id: shareDialog }
    // the keys are bound above and in EntryList.qml: change both together
    ShortcutSheet {
        id: shortcutSheet
        title: app.t.shortcuts_title
        groups: [
            { title: app.t.kb_all, keys: [["Ctrl+N", app.t.new_entry], ["Ctrl+F", app.t.search], [app.t.key_enter, app.t.kb_open], ["Ctrl+A", app.t.kb_select], [app.t.key_delete, app.t.kb_delete],
                ["Ctrl+G", app.t.generator], ["Ctrl+L", app.t.lock_now], ["F5", app.t.refresh], ["Ctrl+,", app.t.settings], ["Ctrl+/ · F1", app.t.kb_help]] },
            { title: app.t.kb_entry, keys: [["Ctrl+C", app.t.copy_password], ["Ctrl+" + app.t.key_shift + "+C", app.t.copy_username], ["Ctrl+Alt+C", app.t.copy_code]] }
        ]
    }
    MoveDialog { id: moveDialog }
    TagsDialog { id: tagsDialog }
    QrDialog { id: qrDialog }
    SettingsDialog {
        id: settings
        onImportRequested: importDialog.start()
    }
    CodeSetupDialog {
        id: codeSetup
        onNewEntryWith: uri => win.newEntry({ otp: uri })
        onAttached: id => { if (vault.category === "wifi" || vault.category === "trash") vault.setCategory("all"); win.select(id) }
    }
    ImportDialog { id: importDialog }
    OrnisDialog { id: ornisDialog }
}
