// Plume window: the quiet rail on the left, then the current module. Ctrl+K opens the palette.
// Every module keeps its account and settings at the foot of its side column (AccountBar), like the other apps.
// Notes, Tâches, Mots de passe, Ornis, Meet and the Photothèque are their own apps' views (suite.py), with their own
// sidebar and settings; the Photothèque opens from the grid of apps (the rail keeps the daily ones).
// Courrier, Agenda and Contacts of Orneos OS (plume.edition): the same window with one module, no rail, and the
// family band down its edge instead.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "components"
import "components/keys.js" as KeyNames
import "mail"
import "calendar"
import "contacts"
import "settings"
import "suite"

ApplicationWindow {
    id: win
    // the tooltips are one shared text: plain, like every other (a name or a subject with HTML would load its pictures)
    Item { Component.onCompleted: ToolTip.toolTip.contentItem.textFormat = Text.PlainText }
    readonly property var c: theme.c
    // the order of the rail and of Ctrl+1…; the views below follow the same order
    readonly property var modules: plume.modules
    readonly property var allModules: ["mail", "calendar", "contacts", "meet", "notes", "tasks", "passwords", "ornis", "photos"]
    readonly property bool ownModule: ["mail", "calendar", "contacts"].indexOf(plume.module) >= 0
    property var filesWaiting: []
    // Ornis beside the module (Ctrl+J): kept open from one session to the next
    readonly property bool ornisShown: suite.ornisPanel && !!plume.prefs.ornis_panel && plume.module !== "ornis" && plume.connected
    function toggleOrnis(open) {
        plume.setPref("ornis_panel", open === undefined ? !plume.prefs.ornis_panel : open)
        if (plume.prefs.ornis_panel) Qt.callLater(() => { ornisSide.ensure(); if (ornisSide.view) ornisSide.view.focusInput() })
    }
    // what the module shows, for Ornis beside it: {kind, icon, label, text} ({} : nothing to join)
    function ornisAbout() {
        const t = plume.t
        if (plume.module === "mail") {
            const m = mail.current || {}
            const body = m.threadText || m.text || ""
            if (!m.messageId || !body) return {}
            const from = m.from || {}
            return { kind: "mail", icon: "mail", label: m.subject || t.no_subject || "…",
                     text: "From: " + (from.name || "") + " <" + (from.email || "") + ">\nSubject: " + (m.subject || "")
                           + (m.date ? "\nDate: " + m.date : "") + "\n\n" + body + (m.inviteText ? "\n\n" + m.inviteText : "") }
        }
        if (plume.module === "contacts") {
            const card = contactsView.card || {}
            if (!card.fn) return {}
            const list = key => (card[key] || []).map(x => x.value || x).filter(x => typeof x === "string" && x).join(", ")
            return { kind: "contact", icon: "contacts", label: card.fn,
                     text: "Contact: " + card.fn + (card.org ? "\nOrganisation: " + card.org : "")
                           + (list("emails") ? "\nEmails: " + list("emails") : "") + (list("phones") ? "\nPhones: " + list("phones") : "")
                           + (card.note ? "\nNote: " + card.note : "") }
        }
        // a note, a book, a task and an event are lent as they open (lender.py): here, the days around the event
        if (plume.module === "calendar") {
            const items = calendarView.items || []
            const loc = Qt.locale(plume.locale)
            const range = loc.toString(calendarView.rangeStart, "d MMMM")
            const lines = items.slice(0, 60).map(e => "- " + loc.toString(new Date(e.startTs * 1000), e.allDay ? "ddd d MMM" : "ddd d MMM HH:mm")
                                                  + " · " + (e.title || "") + (e.location ? " (" + e.location + ")" : ""))
            return { kind: "calendar", icon: "calendar", label: t.ornis_about_calendar.replace("%1", range),
                     text: "Calendar shown in Plume from " + range + " (" + calendarView.rangeDays + " days):\n" + (lines.join("\n") || "(nothing)") }
        }
        return {}
    }
    function ornisIdeas() {
        const t = plume.t
        const about = ornisAbout()
        if (about.kind === "mail") return [{ text: t.ornis_idea_mail_summary, icon: "sparkle" }, { text: t.ornis_idea_mail_reply, icon: "reply" },
                                           { text: t.ornis_idea_mail_todo, icon: "checklist" }]
        if (about.kind === "contact") return [{ text: t.ornis_idea_contact_mail, icon: "mail" }, { text: t.ornis_idea_contact_last, icon: "history" }]
        // as on the web, whatever is open there
        if (plume.module === "tasks" || lentEvent) return [1, 2, 3].map(i => ({ text: t["ornis_idea_" + (lentEvent ? "event_" : "task_") + i], icon: ["checklist", "clock", "plus"][i - 1] }))
        if (about.kind === "calendar") return [{ text: t.ornis_idea_cal_brief, icon: "today" }, { text: t.ornis_idea_cal_free, icon: "clock" }]
        return []
    }
    // the event whose card is open: « id|occurrence »
    readonly property string lentEvent: plume.module === "calendar" && calendarView.card.visible && calendarView.card.info.eventId ? calendarView.card.info.eventId + "|" + (calendarView.card.info.rid || "") : ""
    onLentEventChanged: {
        const at = lentEvent.indexOf("|")
        suite.lendEvent(at > 0 ? parseInt(lentEvent) : 0, at > 0 ? lentEvent.slice(at + 1) : "")
        Qt.callLater(win.updateOrnis)
    }
    function updateOrnis() {
        if (!win.ornisShown || !ornisSide.view) return
        suite.setPanelAbout(plume.module, ornisAbout())
        ornisSide.view.ideas = ornisIdeas()
    }
    onOrnisShownChanged: { suite.setPanelShown(ornisShown); if (ornisShown) Qt.callLater(() => { ornisSide.ensure(); win.updateOrnis() }) }
    Connections { target: plume; function onChanged() { Qt.callLater(win.updateOrnis) } }
    Connections { target: mail; function onCurrentChanged() { Qt.callLater(win.updateOrnis) } }
    Connections { target: contactsView; function onCardChanged() { Qt.callLater(win.updateOrnis) } }
    Connections { target: calendarView; function onItemsChanged() { Qt.callLater(win.updateOrnis) } }
    // a page has something to show in it (a passage of a book corrected…): it opens, the keys stay where they are
    Connections {
        target: suite
        function onPanelWanted() { if (!win.ornisShown) { plume.setPref("ornis_panel", true); ornisSide.ensure() } }
        function onPanelLeft() { if (ornisSide.over) win.toggleOrnis(false) }
    }
    property string messageWaiting: ""
    property string composeWaiting: ""        // a mailto: link clicked while Plume was closed

    width: plume.windowSize.width
    height: plume.windowSize.height
    minimumWidth: 900
    minimumHeight: 580
    visible: !plume.startHidden           // started with the session: the tray only
    visibility: plume.windowMaximized ? Window.Maximized : Window.Windowed
    title: plume.connected && plume.unread > 0 && plume.modules.indexOf("mail") >= 0
           ? plume.appName + " · " + plume.t.unread.replace("%1", plume.unread)
           : plume.appName
    color: c.chrome
    font.family: "Schibsted Grotesk"
    font.pixelSize: 14

    // a form left open or half filled (an event, a contact, a password): an update does not go in behind it (plume.py)
    readonly property bool begun: {
        const overlay = win.Overlay.overlay
        if (overlay)
            for (let i = 0; i < overlay.children.length; i++)
                if (overlay.children[i].visible) return true
        return !!passwordsHost.view && passwordsHost.view.editing === true
    }

    property bool wasMaximized: plume.windowMaximized
    onVisibilityChanged: {
        if (visibility === Window.Maximized) wasMaximized = true
        else if (visibility === Window.Windowed) wasMaximized = false
    }

    onClosing: close => {
        if (visibility !== Window.FullScreen)  // its size is the screen's: the one before stays the window's
            plume.saveWindow(width, height, visibility === Window.Maximized)
        if (plume.keepRunning) {               // the tray keeps Plume (reminders, new mail)
            close.accepted = false
            win.hide()
        }
    }

    Connections {
        target: mail
        function onChanged() {
            if (win.composeWaiting && mail.state !== "loading") {
                const uri = win.composeWaiting
                win.composeWaiting = ""
                win.composeUri(uri)
            }
            if (mail.state === "ready" && win.messageWaiting) {
                const id = win.messageWaiting
                win.messageWaiting = ""
                mail.openByMessageId(id)
            }
            if (mail.state === "ready" && win.filesWaiting.length) {
                const paths = win.filesWaiting
                win.filesWaiting = []
                mailView.composeFiles(paths)
            }
            if (mail.state === "ready" && plume.modules.indexOf("mail") >= 0) {
                if (!win.aidsLoaded) { win.aidsLoaded = true; mailornis.load() }
                askAids.restart()
            }
        }
    }

    // the first time in Courrier: what Ornis can do there, to choose (AidsDialog). Never over something else: a window
    // open, a message being written, another module.
    property bool aidsLoaded
    Timer {
        id: askAids
        interval: 1500
        onTriggered: {
            if (!mailornis.mayAsk || aidsDialog.opened)
                return
            if (plume.module !== "mail" || win.Overlay.overlay.visible || mailView.composer.visible) { askAids.interval = 5000; askAids.start(); return }
            aidsDialog.propose()
        }
    }
    Connections { target: mailornis; function onAidsChanged() { if (mailornis.mayAsk) askAids.restart() } }
    // chosen in the browser meanwhile, cards learnt there: read again now and then
    Timer { interval: 15 * 60000; repeat: true; running: win.aidsLoaded; onTriggered: mailornis.load() }

    Connections {
        target: plume
        function onToast(message) { toast.show(message) }
        function onComposeRequested(uri) { win.composeUri(uri) }
        function onFilesToSend(paths) {
            if (mail.state === "ready")
                mailView.composeFiles(paths)
            else
                win.filesWaiting = paths          // sent once the mailbox is connected
        }
        function onMessageRequested(id) {
            if (mail.state === "ready")
                mail.openByMessageId(id)
            else
                win.messageWaiting = id           // opened once the mailbox is connected
        }
        function onSettingsRequested(section) { settings.openAt(section) }
        function onActionRequested(id) {
            if (id === "new_message")
                win.composeUri("mailto:")
            else if (id === "new_event")
                calendarView.newEvent(null, false)
            else if (id === "new_contact")
                contactsView.newContact()
        }
        function onRaiseRequested() {
            // back from the tray or the dock as it was: maximised stays maximised
            if (!win.visible || win.visibility === Window.Minimized) {
                if (win.wasMaximized) win.showMaximized()
                else win.showNormal()
            }
            win.raise()
            win.requestActivate()
        }
    }

    // a new message: here once the mailbox is connected (a second after the start), in the cloud when there is none
    function composeUri(uri) {
        if (mail.state === "ready")
            mailView.composeUri(uri)
        else if (mail.state === "loading")
            win.composeWaiting = uri
        else
            plume.composeInCloud(uri)
    }
    function openPalette() { commandPalette.open() }
    // the keys of the module in front (Notes, Tâches, Meet… keep theirs with their view)
    function openShortcuts() {
        const host = { meet: meetHost, notes: notesHost, tasks: tasksHost, passwords: passwordsHost, ornis: ornisHost, photos: photosHost }[plume.module]
        if (!host)
            shortcutSheet.open()
        else if (host.view && host.view.openShortcuts)
            host.view.openShortcuts()
    }

    function runAction(id) {
        if (id.indexOf("go_") === 0)
            plume.open(id.slice(3), "")
        else if (id === "apps")
            appsPanel.open()
        else if (id === "shortcuts")
            win.openShortcuts()
        else if (id.indexOf("set:") === 0)
            settings.openAt(id.slice(4))
        else if (id.indexOf("new:") === 0)              // Ctrl+K: « Nouvelle note », « Nouvelle tâche »… in their module
            suite.newIn(id.slice(4))
        else if (id.indexOf("orn:") === 0)              // Ctrl+K: Ornis (a conversation, a mode, Code, Activité)
            suite.ornisAction(id.slice(4))
        else if (id.indexOf("ornis_") === 0)
            mailView.askOrnis(id.slice(6))
        else if (id === "settings" || id === "add_box")
            settings.openAt(id === "add_box" ? "add_box" : "")
        else if (id === "morning_brief")
            morningBrief.openBrief()
        else if (id === "new_message" || id === "new_event" || id === "new_contact")
            plume.open({ new_message: "mail", new_event: "calendar", new_contact: "contacts" }[id], "--" + id.replace("_", "-"))
    }

    Shortcut { sequence: "Ctrl+K"; onActivated: win.openPalette() }
    // Courrier, Agenda, Contacts; the other modules have the same keys for theirs
    Shortcut { sequences: ["Ctrl+/", "F1"]; enabled: win.ownModule; onActivated: win.openShortcuts() }
    Shortcut { sequence: "?"; enabled: plume.module === "mail"; onActivated: win.openShortcuts() }
    Shortcut { sequence: "Ctrl+J"; enabled: suite.ornisPanel && plume.module !== "ornis"; onActivated: win.toggleOrnis() }
    Shortcut { sequence: "Ctrl+,"; enabled: plume.connected && win.ownModule; onActivated: settings.openAt("") }
    Shortcut { sequence: "Ctrl+1"; onActivated: plume.setModule(win.modules[0]) }
    Shortcut { sequence: "Ctrl+2"; enabled: win.modules.length > 1; onActivated: plume.setModule(win.modules[1]) }
    Shortcut { sequence: "Ctrl+3"; enabled: win.modules.length > 2; onActivated: plume.setModule(win.modules[2]) }
    Shortcut { sequence: "Ctrl+4"; enabled: win.modules.length > 3; onActivated: plume.setModule(win.modules[3]) }
    Shortcut { sequence: "Ctrl+5"; enabled: win.modules.length > 4; onActivated: plume.setModule(win.modules[4]) }
    Shortcut { sequence: "Ctrl+6"; enabled: win.modules.length > 5; onActivated: plume.setModule(win.modules[5]) }
    Shortcut { sequence: "Ctrl+7"; enabled: win.modules.length > 6; onActivated: plume.setModule(win.modules[6]) }
    Shortcut { sequence: "Ctrl+8"; enabled: win.modules.length > 7; onActivated: plume.setModule(win.modules[7]) }
    Shortcut { sequence: "Ctrl+9"; enabled: win.modules.length > 8; onActivated: plume.setModule(win.modules[8]) }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rail { Layout.fillHeight: true; visible: !plume.edition
               onAppsRequested: appsPanel.open()
               onLinkDropped: (mod, items) => {
                   const it = items[0] || {}
                   if (mod === "calendar")
                       plume.proposeEvent({ title: it.title || "", start: "", end: "", allDay: false, location: "", notes: it.url || "" })
                   else if (mod === "tasks")
                       plume.addTaskFromLink(it.title || "", it.url || "")
                   else if (mod === "mail") {
                       plume.setModule("mail")
                       if (mail.state === "ready") {
                           const f = mail.compose("new")
                           f.subject = it.title || ""
                           f.body = (it.title ? it.title + "\n" : "") + (it.url || "")
                           mailView.openComposer(f)
                       }
                   } else {
                       plume.setModule(mod)
                   }
               } }
        Band {
            Layout.fillHeight: true
            visible: !!plume.edition
            color: plume.module === "calendar" ? win.c.famOrganize : win.c.famCommunicate
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // the top strip, like a title bar, right above where Ornis opens: at its right « Ornis à côté » (Ctrl+J),
            // and before it, a new version downloaded and checked (updater.py), the pill « Mettre à jour » that glows
            // until it is clicked (Plume goes, UpdateSplash says it is going in)
            Rectangle {
                id: updateBar
                Layout.fillWidth: true
                readonly property bool on: updater.state === "ready"
                // on every module, Ornis too: a strip that came and went would push the whole view up and down
                readonly property bool strip: suite.ornisPanel && plume.connected
                visible: implicitHeight > 0
                implicitHeight: on ? 46 : strip ? 40 : 0
                Behavior on implicitHeight { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                clip: true
                color: win.c.chrome
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: win.c.hairline }
                // the way to everything (Ctrl+K), in the middle of the strip; beside an update, on its left
                AbstractButton {
                    id: searchPill
                    objectName: "searchPill"
                    readonly property real room: stripRight.x - 28
                    visible: updateBar.strip && room > 150
                    width: Math.min(420, room)
                    x: Math.max(14, Math.min((parent.width - width) / 2, stripRight.x - width - 14))
                    anchors.verticalCenter: parent.verticalCenter
                    height: 28
                    hoverEnabled: true
                    focusPolicy: Qt.TabFocus
                    Accessible.name: plume.t.palette_open
                    onClicked: win.openPalette()
                    background: Rectangle {
                        radius: 8
                        color: searchPill.hovered ? win.c.card : Qt.alpha(win.c.card, 0.55)
                        border.width: searchPill.visualFocus ? 2 : 1
                        border.color: searchPill.visualFocus ? win.c.saffron : searchPill.hovered ? win.c.accentLine : win.c.line
                        Behavior on color { ColorAnimation { duration: 120 } }
                    }
                    contentItem: Item {
                        Row {
                            anchors.centerIn: parent
                            spacing: 8
                            Icon { anchors.verticalCenter: parent.verticalCenter; name: "search"; size: 15; color: win.c.muted }
                            Text {
                                textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                text: plume.t.palette_open
                                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                                color: searchPill.hovered ? win.c.text : win.c.muted
                            }
                            Text {
                                textFormat: Text.PlainText
                                anchors.verticalCenter: parent.verticalCenter
                                visible: searchPill.width > 230
                                text: KeyNames.keys("Ctrl+K")
                                font.family: "JetBrains Mono"; font.pixelSize: 11
                                color: win.c.muted
                            }
                        }
                    }
                }
                RowLayout {
                    id: stripRight
                    anchors.right: parent.right; anchors.rightMargin: 14
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 12
                    Text {
                        visible: updateBar.on
                        textFormat: Text.PlainText
                        text: plume.t.update_ready.replace("%1", updater.version)
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium
                        color: win.c.muted
                    }
                    AbstractButton {
                        id: updatePill
                        objectName: "updatePill"
                        visible: updateBar.on
                        implicitHeight: 32
                        implicitWidth: pillRow.implicitWidth + 26
                        hoverEnabled: true
                        Accessible.name: updater.replaces ? plume.t.update_restart : plume.t.update_install
                        onClicked: updater.installNow()
                        // the glow that breathes around it
                        Rectangle {
                            anchors.centerIn: parent
                            width: parent.width + 10; height: parent.height + 10; radius: height / 2
                            color: "transparent"
                            border.width: 3; border.color: Qt.alpha(win.c.ok, 0.45)
                            SequentialAnimation on opacity {
                                running: updateBar.on && Qt.application.state === Qt.ApplicationActive; loops: Animation.Infinite
                                NumberAnimation { from: 0.15; to: 1; duration: 900; easing.type: Easing.InOutSine }
                                NumberAnimation { from: 1; to: 0.15; duration: 900; easing.type: Easing.InOutSine }
                            }
                        }
                        background: Rectangle {
                            radius: height / 2
                            gradient: Gradient {
                                GradientStop { position: 0; color: Qt.lighter(win.c.ok, updatePill.hovered ? 1.25 : 1.12) }
                                GradientStop { position: 1; color: updatePill.pressed ? Qt.darker(win.c.ok, 1.1) : win.c.ok }
                            }
                        }
                        contentItem: Item {
                            Row {
                                id: pillRow
                                anchors.centerIn: parent
                                spacing: 8
                                Icon { anchors.verticalCenter: parent.verticalCenter; name: "download"; size: 16; color: win.c.okTint }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    textFormat: Text.PlainText
                                    text: updater.replaces ? plume.t.update_now : plume.t.update_install
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold
                                    color: win.c.okTint
                                }
                            }
                        }
                        ToolTip.visible: hovered
                        ToolTip.delay: 500
                        ToolTip.text: updater.replaces ? plume.t.update_restart_hint : plume.t.update_install
                    }
                    // Ornis beside the module shown (Ctrl+J): the agent with what is open (a message, an event, a contact).
                    // On Ornis itself there is nothing to put beside: hidden, its place kept so that the search does not move
                    AbstractButton {
                        id: ornisToggle
                        objectName: "ornisToggle"
                        visible: updateBar.strip
                        enabled: plume.module !== "ornis"
                        opacity: enabled ? 1 : 0
                        implicitHeight: 34
                        implicitWidth: 34
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        Accessible.name: plume.t.ornis_beside
                        Accessible.checkable: true
                        Accessible.checked: win.ornisShown
                        ToolTip.visible: hovered
                        ToolTip.delay: 600
                        ToolTip.text: KeyNames.tip(plume.t.ornis_beside + "  (Ctrl+J)")
                        onClicked: win.toggleOrnis()
                        background: Rectangle {
                            radius: height / 2
                            color: win.ornisShown ? win.c.tint : ornisToggle.hovered ? win.c.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: 120; easing.type: Easing.OutCubic } }
                            Rectangle {
                                anchors.fill: parent; anchors.margins: -3
                                radius: height / 2; color: "transparent"
                                border.width: 2; border.color: win.c.saffron
                                visible: ornisToggle.visualFocus
                            }
                        }
                        contentItem: Item {
                            Icon { anchors.centerIn: parent; name: "ornis"; size: 20
                                   color: win.ornisShown ? win.c.tintText : ornisToggle.hovered ? win.c.text : win.c.muted }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: plume.connected || !win.ownModule
                spacing: 0
                StackLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: plume.connected || !win.ownModule
                    currentIndex: win.allModules.indexOf(plume.module)
                    MailView { id: mailView; onUndoOffered: (text, undo) => toast.show(text, plume.t.undo, undo, 6)
                        onChoiceOffered: (text, yes, run, no, refuse) => toast.show(text, yes, run, 20, no, refuse) }
                    CalendarView { id: calendarView }
                    ContactsView { id: contactsView }
                    // their own welcome when signed out: they read the same account
                    ModuleHost { id: meetHost; kind: "meet" }
                    ModuleHost { id: notesHost; kind: "notes" }
                    ModuleHost { id: tasksHost; kind: "tasks" }
                    ModuleHost { id: passwordsHost; kind: "passwords" }
                    ModuleHost { id: ornisHost; kind: "ornis" }
                    ModuleHost { id: photosHost; kind: "photos" }
                }
                // Ornis beside (Ctrl+J): the Ornis module's own conversation (suite.mountPanel), made when first opened
                Item {
                    id: ornisSide
                    property var view: null
                    visible: win.ornisShown
                    Layout.fillHeight: true
                    // no room for both on half a screen: laid over the right of the module instead of squeezing it
                    readonly property bool over: win.width < 1100
                    readonly property real room: Math.round(Math.max(340, Math.min(460, win.width * 0.3)))
                    Layout.preferredWidth: over ? 0 : room
                    z: 5
                    FocusScope { id: ornisPane; x: parent.width - width; width: ornisSide.room; height: parent.height }
                    readonly property real covers: visible && over ? room : 0      // what it hides of the module, at the right
                    function ensure() {
                        if (view || !visible) return
                        view = suite.mountPanel(ornisPane)
                        if (!view) return
                        view.anchors.fill = ornisPane
                        view.closeRequested.connect(() => win.toggleOrnis(false))
                        view.expandRequested.connect(() => suite.expandPanel())
                        win.updateOrnis()
                    }
                    onVisibleChanged: ensure()
                    // what Notes says at the bottom (« C'est dans le texte · Annuler ») stays beside it
                    Binding { target: notesHost.view; property: "covered"; value: ornisSide.covers; when: notesHost.view !== null }
                    // the card of a task, of an event, stands beside it too
                    Binding { target: tasksHost.view; property: "covered"; value: ornisSide.covers; when: tasksHost.view !== null }
                    Binding { target: calendarView; property: "covered"; value: ornisSide.covers }
                    Binding { target: calendarView.card; property: "beside"; value: ornisSide.visible ? ornisPane : null }
                }
            }

            EmptyState {
                Layout.fillWidth: true
                Layout.fillHeight: true
                // Orneos OS: Orneos Connect; elsewhere, the cloud's sign-in page in the browser (signin.start)
                readonly property bool waiting: signin.state === "waiting"
                visible: !plume.connected && win.ownModule
                iconName: waiting ? "openExternal" : "lock"
                title: !signin.own ? plume.t.welcome_title : waiting ? plume.t.signin_wait_title : plume.t.signin_title
                lead: !signin.own ? plume.t.welcome_lead : waiting ? plume.t.signin_wait_lead
                      : signin.state === "error" ? signin.error : plume.t.signin_lead
                actionText: !signin.own ? plume.t.welcome_action : waiting ? plume.t.signin_reopen : plume.t.signin_action
                actionIcon: waiting ? "openExternal" : "arrow"
                secondaryText: waiting ? plume.t.cancel : ""
                onActivated: plume.openConnect()
                onSecondary: signin.cancel()
            }
        }
    }

    Toast { id: toast }
    // said at the bottom of the window, with what can be done about it
    function say(text, label, run) { toast.show(text, label || "", run || null, label ? 8 : 0) }
    function unsay(text) { toast.drop(text) }
    UpdateSplash {}
    // back in front after hours (a computer asleep): one more look for an update
    onActiveChanged: if (active) updater.checkIfStale()

    Connections {
        target: mail
        function onDraftDiscarded() { toast.show(plume.t.draft_discarded, plume.t.undo, () => mail.restoreDraft(), 6) }
        function onOutboxDiscarded() { toast.show(plume.t.outbox_deleted, plume.t.undo, () => mail.restoreDraft(), 6) }
        function onSendQueued() { toast.show(plume.t.sending, plume.t.undo, () => mail.cancelSend(), 6) }
        // archived, deleted, moved: a few seconds to change one's mind
        function onMoveQueued(kind, count) {
            toast.show(plume.t["moved_" + kind] + (count > 1 ? " · " + plume.t.messages_count.replace("%1", count) : ""), plume.t.undo, () => mail.cancelMove(), 6)
        }
    }

    CommandPalette {
        id: commandPalette
        settingTabs: settings.tabs
        onAction: id => win.runAction(id)
    }
    MorningBriefDialog { id: morningBrief }
    PlumeShortcuts { id: shortcutSheet; objectName: "shortcutSheet" }
    TaskDialog { id: taskDialog }
    Connections { target: plume; function onTaskProposed(e) { taskDialog.propose(e) } }

    SettingsDialog { id: settings }
    AidsDialog { id: aidsDialog }
    AppsPanel { id: appsPanel; onSearchRequested: text => commandPalette.openWith(text) }
    // "Quoi de neuf": the Orneos announcements not read yet, once (news.py; Plume and Courrier only)
    NewsDialog { ready: win.visible && win.active && win.visibility !== Window.Minimized && plume.connected }
}
