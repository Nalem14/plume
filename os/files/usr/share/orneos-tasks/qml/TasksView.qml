// Tâches: the lists on the left, the page in the middle, the card of a task on the right. The window of Tâches (Main.qml) and the
// Tâches module of Plume both show this view. What it says and does comes from the engine (tasks: act, menu, read); the
// files around find here what they share: the menus, what is dragged, the row of the keyboard, the seconds that go by.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Effects
import QtQuick.Layouts
import QtQuick.Window
import "components"

FocusScope {
    id: win
    readonly property bool ready: app.connected && tasks.state === "ready"
    readonly property bool shown: ready && visible               // Plume keeps its other modules in the same window
    property bool viewKeys: true                                 // false in Plume, whose rail and Ctrl+1… lead to the modules
    property alias toast: toast
    property alias menus: menus
    signal raiseWanted()
    signal closeWanted()

    readonly property bool wide: width >= 1240                   // the card beside the page; otherwise over it
    readonly property bool narrow: width < 860                   // the lists in a drawer
    property bool drawer: false
    property real covered: 0                                     // what Ornis hides at the right, laid over a small window (Plume)
    readonly property bool carded: !!tasks.card.key
    readonly property var p: tasks.page
    property real now: Date.now() / 1000
    Timer { interval: 1000; repeat: true; running: win.shown; triggeredOnStart: true; onTriggered: win.now = Date.now() / 1000 }
    onVisibleChanged: if (visible) { now = Date.now() / 1000; Qt.callLater(takeFocus) }
    onReadyChanged: if (ready) Qt.callLater(takeFocus)
    onNarrowChanged: drawer = false
    focus: true

    function takeFocus() {                                        // the keyboard to the page, unless a window has it
        if (!win.shown || fc.on || palette.visible || sure.visible) return
        for (const k in windows.made) if (windows.made[k] && windows.made[k].visible) return
        keys.forceActiveFocus()
    }
    function say(text) { if (text) toast.show(text) }
    function pad(n) { return ("0" + n).slice(-2) }
    function iso(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) }
    function today() { return iso(new Date()) }
    function plus(day, n) { const d = new Date(day + "T12:00"); d.setDate(d.getDate() + n); return iso(d) }
    function go(r) { drawer = false; tasks.act("go", [r]) }
    function menu(name, args, item) { menus.show(name, args, item) }
    function show(kind, d) { windows.show(kind, d) }
    function openShortcuts() { tasks.act("showKeys", []) }        // Plume asks for them (F1, its menu)
    function openPalette(text) { drawer = false; palette.ask(text) }

    // ---- a click, a menu, the row of the keyboard
    property string cur: ""
    property bool byKeys: false
    HoverHandler { onPointChanged: win.byKeys = false }
    function clicked(key, inCard) {
        cur = key; byKeys = false
        const held = app.modifier()
        if (inCard) tasks.act("open", [key])
        else if (held || tasks.picked.length) tasks.act("pick", [key, held === "shift"])
        else tasks.act("toggle", [key])
        takeFocus()
    }
    function taskMenu(key, item, x, y) {
        cur = key
        const several = tasks.picked.length > 1 && tasks.picked.indexOf(key) >= 0
        menus.show(several ? "several" : "task", [several ? tasks.picked : key], item, Qt.point(x, y))
    }
    function editTitle(key) { if (tasks.sel !== key) tasks.act("open", [key]); Qt.callLater(() => card.editTitle()) }
    function order() {                                            // the tasks of a page that is not made of lines, in reading order
        const out = [], take = xs => (xs || []).forEach(t => { if (t.key) out.push(t.key) })
        ;(p.columns || []).forEach(c => take(c.tasks)); (p.days || []).forEach(d => take(d.tasks)); take(p.bars); if (p.tray) take(p.tray.tasks || p.tray); return out
    }
    function step(by, pick) {
        const lines = p.kind === "day" || p.kind === "flat" || p.kind === "list" && p.mode === "list"
        const from = cur || tasks.sel
        let next
        if (lines) next = tasks.rows.step(from, by)
        else { const all = order(), i = all.indexOf(from); next = all[i < 0 ? (by > 0 ? 0 : all.length - 1) : Math.max(0, Math.min(all.length - 1, i + by))] }
        if (!next) return
        if (pick) { if (from && tasks.picked.indexOf(from) < 0) tasks.act("pick", [from, false]); if (next !== from && tasks.picked.indexOf(next) < 0) tasks.act("pick", [next, false]) }
        else if (carded && !narrow && next !== tasks.sel) tasks.act("open", [next])
        cur = next; byKeys = true
        if (page.item) page.item.see(next)
    }

    function spotOf(key) {                                        // where the menu of a key opens: on its task, or on its card
        const find = it => { for (const x of it.children) { if (!x.visible) continue; if (x.objectName === "row:" + key) return x; const y = find(x); if (y) return y } return null }
        return (page.item && find(page.item)) || (carded ? card : main)
    }

    // ---- what is dragged
    property var dragged: []
    property string draggedList: ""
    property int draggedLong: 30
    property int grab: 0
    property url dragImage: ""
    property var grabbed: null                                    // keeps the picture alive as long as the drag
    function prepareDrag(keys) {
        const d = tasks.read("dragged", [keys])
        draggedList = d.list || ""; draggedLong = d.minutes || 30
        prepareChip(keys.length > 1 ? app.count("nTasks", keys.length) : d.title)
    }
    function prepareChip(text) {
        chipText.text = text || ""
        chip.grabToImage(r => { win.grabbed = r; win.dragImage = r.url })
    }
    function takes(d) {
        const f = d.formats || []
        if (f.indexOf("orneos/list") >= 0) return false
        return f.indexOf("orneos/tasks") >= 0 || f.indexOf("application/x-orneos-link") >= 0 || d.hasUrls || d.hasText
    }
    function dropped(drop, target, order) {
        const f = drop.formats || [], text = name => String(drop.getDataAsString(name))
        if (f.indexOf("orneos/tasks") >= 0) {
            const keys = text("orneos/tasks").split(",").filter(k => k)
            drop.accept(Qt.MoveAction)
            tasks.afterDrag("drop", order ? [keys, target, order] : [keys, target])
        } else if (f.indexOf("application/x-orneos-link") >= 0) {
            const payload = text("application/x-orneos-link")
            if (target.indexOf("into:") === 0) tasks.addLinks(target.slice(5), payload)
            else tasks.act("dropLinks", [payload, target])
            drop.accept(Qt.LinkAction)
        } else if (drop.hasUrls && drop.urls.length && String(drop.urls[0]).indexOf("file:") === 0) {
            received(drop.urls.map(String)); drop.accept(Qt.CopyAction)
        } else if (drop.hasText) { words(drop.text); drop.accept(Qt.CopyAction) }
    }
    function received(files) {
        if (ornis.usable && /\.(png|jpe?g|webp|gif|heic|bmp)$/i.test(files[0])) tasks.act("askOrnis", ["photo", files[0]])
        else tasks.act("import", [files])
    }
    function words(text) { if (/\S\r?\n\s*\S/.test(text)) tasks.act("paste", [text]); else if (text.trim()) tasks.act("addText", [text.trim()]) }
    function clipboard() { return app.clipboard() }
    function paste() {
        if (carded && tasks.pasteLinks(tasks.sel)) return
        const image = ornis.usable ? app.clipboardImage() : ""
        if (image) tasks.act("askOrnis", ["photo", image]); else words(app.clipboard())
    }

    Connections {
        target: app
        function onToast(message) { toast.show(message) }
        function onRaiseRequested() { win.raiseWanted() }
        function onShowRequested(ref) { const k = tasks.resolve(ref); if (k) { win.cur = k; tasks.act("open", [k]) } }
        function onActionRequested(action, value) {
            if (action === "new") { win.raiseWanted(); Qt.callLater(() => tasks.act("focusLine", [])) }
            else if (action === "view") { win.drawer = false; tasks.setView(value) }
            else if (action === "search") win.openPalette(value)
        }
    }
    Connections {
        target: tasks
        function onSaid(text, label, action) { if (label) toast.show(text, label, () => tasks.pressed(action), action.indexOf("undo") === 0 ? 7 : 8); else toast.show(text) }
        function onDone(what, ok, message) { if (message) toast.show(message) }
        function onOpened(kind, d) { windows.show(kind, d) }
        function onMoved() { win.cur = "" }
        function onSelChanged() { if (tasks.sel) win.cur = tasks.sel }
    }

    // ---- the keyboard
    property real gAt: 0
    Item { id: keys; focus: true }
    Keys.onPressed: event => {
        if (!win.shown) return
        const k = event.key, ctrl = event.modifiers & Qt.ControlModifier, alt = event.modifiers & Qt.AltModifier, shift = event.modifiers & Qt.ShiftModifier
        const many = tasks.picked.length ? tasks.picked : cur ? [cur] : carded ? [tasks.sel] : [], one = cur || tasks.sel
        const at = () => spotOf(one)
        event.accepted = true
        if (ctrl) {
            if (k === Qt.Key_Z && !shift) tasks.act("undo", [])
            else if (k === Qt.Key_A) tasks.act("pickAll", [])
            else if (k === Qt.Key_V) paste()
            else event.accepted = false
            return
        }
        if (alt && k !== Qt.Key_Up && k !== Qt.Key_Down) { event.accepted = false; return }
        if (k === Qt.Key_Escape) {
            if (drawer) drawer = false
            else if (tasks.picked.length) tasks.act("unpick", [])
            else if (carded) tasks.act("close", [])
            else event.accepted = false
            return
        }
        if (p.kind === "review" && !carded && page.item && page.item.key && page.item.key(event)) return
        if (k === Qt.Key_N || k === Qt.Key_Q) tasks.act("focusLine", [])
        else if (event.text === "/") openPalette("")
        else if (event.text === "?") tasks.act("showKeys", [])
        else if (k === Qt.Key_Down || k === Qt.Key_Up) { const by = k === Qt.Key_Down ? 1 : -1; if (alt) { if (one) tasks.act("nudge", [one, by]) } else step(by, shift) }
        else if ((k === Qt.Key_Left || k === Qt.Key_Right) && (p.kind === "day" || p.kind === "week")) go({ v: p.kind, day: plus(p.day, (k === Qt.Key_Left ? -1 : 1) * (p.kind === "week" ? 7 : 1)) })
        else if (!many.length) event.accepted = false
        else if (k === Qt.Key_Space) { if (many.length > 1) tasks.act("doneMany", [many]); else { const next = tasks.rows.step(one, 1); tasks.toggleDone(one); if (next && next !== one) { cur = next; byKeys = true } } }
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) { if (one) tasks.act("open", [one]) }
        else if (k === Qt.Key_D) menus.show(tasks.picked.length ? "picked" : "when", tasks.picked.length ? ["when", many] : [many], at(), null, null, true)
        else if (k === Qt.Key_L) menus.show(tasks.picked.length ? "picked" : "lists", tasks.picked.length ? ["list", many] : [many], at(), null, null, true)
        else if (k === Qt.Key_P) menus.show(tasks.picked.length ? "picked" : "priority", tasks.picked.length ? ["priority", many] : [many], at(), null, null, true)
        else if (k === Qt.Key_T) tasks.act("day", [many, today()])
        else if (k === Qt.Key_S) tasks.act("star", [many])
        else if (k === Qt.Key_K && one) tasks.act("linkCard", [one])
        else if (k === Qt.Key_F && one) tasks.act("focus", [one])
        else if (k === Qt.Key_C && one) tasks.act("work", [one])
        else if (k === Qt.Key_X && one) tasks.act("pick", [one, false])
        else if (k === Qt.Key_Delete || k === Qt.Key_Backspace) { const next = tasks.rows.step(one, 1); tasks.act("remove", [many]); cur = many.indexOf(next) < 0 ? next : "" }
        else event.accepted = false
    }
    readonly property bool open_: shown && !fc.on
    Shortcut { sequence: "Ctrl+N"; enabled: win.open_; onActivated: tasks.act("focusLine", []) }
    Shortcut { sequence: "Ctrl+Shift+N"; enabled: win.open_; onActivated: tasks.act("newList", []) }
    Shortcut { sequences: win.viewKeys ? ["Ctrl+K", "Ctrl+F"] : ["Ctrl+F"]; enabled: win.open_; onActivated: palette.visible ? palette.close() : win.openPalette("") }
    Shortcut { sequence: "Ctrl+,"; enabled: win.open_; onActivated: win.go({ v: "settings" }) }
    Shortcut { sequence: "Ctrl+1"; enabled: win.open_ && win.viewKeys; onActivated: win.go({ v: "day" }) }
    Shortcut { sequence: "Ctrl+2"; enabled: win.open_ && win.viewKeys; onActivated: win.go({ v: "week" }) }
    Shortcut { sequence: "Ctrl+3"; enabled: win.open_ && win.viewKeys; onActivated: win.go({ v: "all" }) }
    Shortcut { sequence: "Ctrl+4"; enabled: win.open_ && win.viewKeys; onActivated: win.go({ v: "important" }) }
    Shortcut { sequence: "Alt+Left"; enabled: win.open_; onActivated: tasks.act("back", []) }
    Shortcut { sequence: "F5"; enabled: win.shown; onActivated: tasks.refresh() }
    Shortcut { sequence: "Ctrl+W"; enabled: win.visible; onActivated: win.closeWanted() }
    Shortcut { sequences: ["Ctrl+/", "F1"]; enabled: win.open_; onActivated: tasks.act("showKeys", []) }

    // ---- the three columns
    Item {
        id: app_
        anchors.fill: parent
        visible: win.ready
        // the family band down the window's edge (in Plume, its rail marks the module instead)
        Band { id: band; height: parent.height; visible: win.viewKeys; color: theme.c.famOrganize; width: visible ? implicitWidth : 0 }
        Rectangle {
            id: main
            x: win.narrow ? band.width : band.width + side.width; width: parent.width - x - (win.carded && win.wide ? card.width : 0); height: parent.height - (win.narrow && tasks.bar.key ? 70 : 0)
            color: theme.c.bg
            clip: true
            // files, a text, a link dropped on the page
            DropArea { anchors.fill: parent; onEntered: drag => { drag.accepted = win.takes(drag) && drag.formats.indexOf("orneos/tasks") < 0 }; onDropped: drop => win.dropped(drop, "", null) }
            Loader {
                id: page
                anchors.fill: parent
                readonly property string kind: win.p.kind === "list" ? win.p.mode || "list" : win.p.kind || ""
                source: ({ day: "RowsPage.qml", flat: "RowsPage.qml", list: "RowsPage.qml", board: "BoardPage.qml", timeline: "TimelinePage.qml", week: "WeekPage.qml", review: "ReviewPage.qml", trash: "TrashPage.qml", settings: "SettingsPage.qml" })[kind] || "ScrollPage.qml"
            }
            Blank { visible: win.p.kind === "gone"; anchors.centerIn: parent; width: Math.min(460, parent.width - 40); e: win.p }
            Burger { visible: win.narrow && ["review", "gone", "wait"].indexOf(win.p.kind) >= 0; x: 16; y: 18; z: 5 }
        }
        TimerBar { visible: shown && win.narrow; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; x: main.x + 12; width: main.width - 24 }

        // the card of a task
        Rectangle { anchors.fill: main; visible: win.carded && win.narrow; color: theme.c.scrim; MouseArea { anchors.fill: parent; hoverEnabled: true; onClicked: tasks.act("close", []) } }
        CardPanel {
            id: card
            visible: win.carded
            floating: !win.wide
            width: Math.min(408, parent.width - win.covered - (win.narrow ? 24 : 0)); height: parent.height
            x: parent.width - win.covered - width
            z: 3
        }

        // the lists
        Rectangle { anchors.fill: parent; z: 4; visible: opacity > 0; opacity: win.narrow && win.drawer ? 1 : 0; Behavior on opacity { NumberAnimation { duration: 140 } } color: theme.c.scrim; MouseArea { anchors.fill: parent; enabled: win.drawer; hoverEnabled: true; onClicked: win.drawer = false } }
        Sidebar {
            id: side
            z: 5
            width: Math.min(win.wide || win.narrow ? 272 : 252, parent.width - 48); height: parent.height
            x: !win.narrow ? band.width : win.drawer ? band.width : -width - 4
            visible: !win.narrow || x > -width            // put away: never over the rail of Plume, left of this page
            Behavior on x { enabled: win.narrow; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
        }
        PickedBar { z: 6; x: Math.max(8, main.x + (main.width - width) / 2); anchors.bottom: parent.bottom; anchors.bottomMargin: 18 }
    }
    FocusView { id: fc; anchors.fill: parent; z: 20 }

    // ---- before there is anything to show
    Rectangle {
        anchors.fill: parent
        visible: !win.ready
        color: theme.c.chrome
        EmptyState { anchors.fill: parent; visible: !app.connected; iconName: "checklist"; title: app.t.welcome_title; lead: app.t.welcome_lead; actionText: app.t.welcome_action; onActivated: app.openConnect() }
        Skeleton { anchors.fill: parent; anchors.margins: 28; visible: app.connected && tasks.state === "loading"; tone: theme.c.line; rows: 8; Accessible.name: app.t.loading }
        EmptyState {
            readonly property bool off: tasks.state === "offline_first"
            anchors.fill: parent
            visible: app.connected && (off || tasks.state === "error_first")
            iconName: off ? "offline" : "warning"
            title: off ? app.t.first_offline_title : app.t.first_error_title
            lead: off ? app.t.first_offline_lead : app.t.first_error_lead
            actionText: app.t.retry; actionIcon: "refresh"
            onActivated: tasks.refresh()
        }
    }

    // ---- over everything
    MenuHost { id: menus }
    Palette_ { id: palette }
    Item { anchors.fill: parent; anchors.rightMargin: win.covered; z: 50; Toast { id: toast } }
    ChoiceDialog { id: sure; tint: theme.c.famOrganize; onClosed: win.takeFocus() }
    FileDialog {
        id: save
        property var then: null
        fileMode: FileDialog.SaveFile
        onAccepted: tasks.act(then[0], then[1].concat([String(selectedFile)]))
    }
    QtObject {
        id: windows
        readonly property var files: ({ date: "Date", ask: "Ask", add: "Add", keys: "Shortcuts", list: "List", share: "Share", smart: "Smart", many: "Many", tidy: "Tidy", tags: "Tags", alarms: "Alarms", repeat: "Repeat", link: "Link", card: "Link", toCard: "ToCard", ornis: "Ornis", work: "Work", "import": "Import" })
        property var made: ({})                                   // the last one opened of each kind (tests)
        function show(kind, d) {
            win.drawer = false
            if (kind === "line") { if (!(page.item && page.item.focusLine())) show("add", { text: "", ctx: null }); return }
            if (kind === "confirm") { sure.ask(d.title, d.text || "", [{ id: "cancel", text: app.words.cancel }, { id: "ok", text: d.label || app.words.done, kind: d.danger ? "danger" : "primary" }], () => tasks.act(d.do[0], d.do[1])); return }
            if (kind === "save") {
                save.then = d.do; save.defaultSuffix = d.kind
                const home = String(Std.StandardPaths.writableLocation(Std.StandardPaths.DocumentsLocation))
                save.currentFolder = home; save.selectedFile = home + "/" + encodeURIComponent(d.name); save.open(); return
            }
            if (kind === "card") d = Object.assign({ card: true }, d)
            const c = Qt.createComponent(files[kind] + "Window.qml")
            if (c.status !== Component.Ready) { console.warn(c.errorString()); return }
            const w = c.createObject(win, { d: d })
            made[kind] = w
            w.open()
        }
    }
    Item {                                                        // what follows the pointer
        id: chip
        x: -4000; width: chipFace.width + 8; height: 46
        Rectangle {
            id: chipFace
            x: 4; y: 3; width: Math.min(280, chipText.implicitWidth + 30); height: 38; radius: 8; color: theme.c.card; border.width: 1; border.color: theme.c.action
            Say { id: chipText; x: 15; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 30; font.weight: Font.DemiBold }
        }
    }
}
