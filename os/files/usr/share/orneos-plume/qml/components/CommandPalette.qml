// Ctrl+K: one field for everything. Actions first; mail, events and contacts join as the modules arrive.
// The last line always offers to ask Ornis. Arrows move, Enter runs, Escape closes.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "keys.js" as KeyNames

Popup {
    id: cmd
    objectName: "commandPalette"
    readonly property var c: theme.c
    signal action(string id)

    property var settingTabs: []             // the sections of the settings (SettingsDialog.tabs)
    readonly property bool inMail: plume.module === "mail"

    // « Aller à… »: Ctrl and the place on the rail, whatever the modules are (none in an edition: they are other apps)
    function go(module, icon) {
        const at = plume.modules.indexOf(module)
        return { id: "go_" + module, icon: icon, text: plume.t["go_" + module], module: plume.edition && ["mail", "calendar", "contacts"].indexOf(module) >= 0 ? "" : module,
                 keys: !plume.edition && at >= 0 && at < 9 ? "Ctrl+" + (at + 1) : "" }
    }
    function make(id, icon, text, module, typed) {
        return { id: id, icon: icon, text: text, module: module, keys: plume.module === module ? "Ctrl+N" : "", typed: !!typed }
    }
    readonly property var actions: [
        make("new_message", "mail", plume.t.new_message, "mail"),
        make("new_event", "calendar", plume.t.new_event, "calendar"),
        make("new_contact", "contacts", plume.t.new_contact, "contacts"),
        make("new:notes", "note", plume.t.pal_new_note, "notes"),
        make("new:tasks", "checklist", plume.t.pal_new_task, "tasks"),
        make("new:meet", "chat", plume.t.pal_new_meet, "meet", plume.module !== "meet"),
        make("new:passwords", "key", plume.t.pal_new_password, "passwords", plume.module !== "passwords"),
        { id: "morning_brief", icon: "ornis", text: plume.t.morning_brief },
        go("mail", "inbox"), go("calendar", "calendar"), go("contacts", "contacts"), go("meet", "video"), go("notes", "note"),
        go("tasks", "checklist"), go("passwords", "key"), go("ornis", "ornis"), go("photos", "image"),
        { id: "apps", icon: "apps", text: plume.t.apps },
        { id: "settings", icon: "settings", text: plume.t.settings, keys: "Ctrl+," },
        { id: "shortcuts", icon: "info", text: plume.t.pal_shortcuts, keys: "Ctrl+/" },
        { id: "add_box", icon: "plus", text: plume.t.box_add, module: "mail" },
        // Ornis: a new conversation (in a mode), Code, Activité (its own conversations come with what is typed)
        { id: "orn:--new", icon: "ornis", text: plume.t.pal_ornis_new, module: "ornis", typed: true },
        { id: "orn:--mode=plan", icon: "list", text: plume.t.pal_ornis_plan, module: "ornis", typed: true },
        { id: "orn:--mode=goal", icon: "flag", text: plume.t.pal_ornis_goal, module: "ornis", typed: true },
        { id: "orn:--mode=research", icon: "search", text: plume.t.pal_ornis_research, module: "ornis", typed: true },
        { id: "orn:--code", icon: "code", text: plume.t.pal_ornis_code, module: "ornis", typed: true },
        { id: "orn:--scheduled", icon: "repeat", text: plume.t.pal_ornis_activity, module: "ornis", typed: true }
    ].filter(a => !a.module || plume.modules.indexOf(a.module) >= 0 || (plume.edition && a.id.indexOf("new_") === 0))
     // the message opened first: that is what one has in hand
     .concat(inMail && mail.current.messageId ? [
        { id: "ornis_summary", icon: "ornis", text: plume.t.ornis + " · " + plume.t.ornis_summarize },
        { id: "ornis_replies", icon: "ornis", text: plume.t.ornis + " · " + plume.t.ornis_replies },
        { id: "ornis_mailEvent", icon: "ornis", text: plume.t.ornis + " · " + plume.t.ornis_find_event }
    ] : [])
     .concat((settingTabs || []).map(t => ({ id: "set:" + t.key, icon: t.icon, text: plume.t.pal_settings.replace("%1", t.text), typed: true })))

    function plain(text) { return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
    // every word typed, in any order, accents aside; words that begin one come first
    function rank(text, words) {
        const t = " " + plain(text)
        let score = 0
        for (const w of words) {
            if (t.indexOf(w) < 0) return -1
            if (/[\s·'’-]/.test(t[t.indexOf(w) - 1] || " ")) score += 1
        }
        return score
    }
    property string asked                    // what the apps were searched for (a breath after the typing)
    property var items: []
    Timer { id: searching; interval: 70; onTriggered: cmd.search() }
    function search() {
        searching.stop()
        const q = field.text.trim()
        if (q === asked)
            return
        asked = q
        const out = []
        if (q.length >= 2) {
            for (const it of plume.searchAll(q))
                out.push({ id: "item", kind: it.kind, ref: it.ref, url: it.url || "", icon: it.icon || "search",
                           text: it.title || plume.t.untitled, sub: [it.kindLabel, it.sub].filter(x => x).join(" · ") })
        }
        if (q && suite && suite.ornisPanel)
            for (const r of suite.ornisFind(q))
                out.push({ id: "orn:--session=" + r.id, icon: "chat", text: r.label, sub: plume.t.pal_ornis_chat + " · " + r.when })
        items = out
    }
    readonly property var results: {
        const words = plain(field.text).split(/\s+/).filter(w => w)
        if (!words.length)
            // Ornis's own lines: in its module, or once something is typed (the list stays short otherwise)
            return actions.filter(a => !a.typed || (plume.module === "ornis" && a.module === "ornis"))
        const found = actions.map((a, i) => ({ a: a, i: i, r: rank(a.text, words) })).filter(x => x.r >= 0)
                             .sort((x, y) => y.r - x.r || x.i - y.i).map(x => x.a)
        return found.concat(items, [{ id: "ornis", icon: "ornis", text: plume.t.ask_ornis + " « " + field.text.trim() + " »" }])
    }
    property int current: 0

    // Enter right after the typing: what is typed is searched first
    function enter() {
        if (searching.running) search()
        run(current)
    }
    // the words already typed elsewhere (the « Apps » panel, « Chercher plus loin »)
    function openWith(text) { open(); field.text = text; search() }
    function move(by) { const n = results.length; if (n) current = (current + by + n) % n }
    function run(index) {
        const item = results[index]
        if (!item)
            return
        if (item.id === "ornis")
            plume.askOrnis(field.text)
        else if (item.id === "item")
            plume.openItem(item.kind, item.ref, item.url)
        else
            cmd.action(item.id)
        close()
    }

    parent: Overlay.overlay
    x: Math.round((parent.width - width) / 2)
    y: 72
    width: Math.min(620, parent.width - 48)
    padding: 0
    modal: true
    focus: true
    onAboutToShow: { field.text = ""; asked = ""; items = []; current = 0; list.contentY = 0; pointer = Qt.point(-1, -1) }
    onOpened: field.forceActiveFocus()
    onResultsChanged: if (current >= results.length) current = Math.max(0, results.length - 1)
    // the list moves under a pointer that does not: only a real move of the mouse chooses a line
    property point pointer: Qt.point(-1, -1)
    function pointed(index, p) {
        const moved = pointer.x >= 0 && (Math.abs(p.x - pointer.x) > 1 || Math.abs(p.y - pointer.y) > 1)
        pointer = Qt.point(p.x, p.y)
        if (moved) current = index
    }

    Overlay.modal: Rectangle { color: cmd.c.scrim }
    enter: Transition {
        ParallelAnimation {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 140; easing.type: Easing.OutCubic }
            NumberAnimation { property: "y"; from: 64; to: 72; duration: 140; easing.type: Easing.OutCubic }
        }
    }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }

    background: Item {
        RectangularShadow {
            anchors.fill: card; radius: card.radius
            blur: 36; offset.y: 14; color: cmd.c.shadow
        }
        Rectangle {
            id: card
            anchors.fill: parent
            radius: 10
            color: cmd.c.overlay
            border.width: 1; border.color: cmd.c.overlayLine
        }
    }

    contentItem: ColumnLayout {
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 54
            Layout.leftMargin: 18; Layout.rightMargin: 18
            spacing: 12
            Icon { name: "search"; size: 20; color: cmd.c.muted }
            TextField {
                id: field
                objectName: "paletteField"
                Layout.fillWidth: true
                placeholderText: plume.t.palette_ph
                onTextChanged: { cmd.current = 0; searching.restart() }
                placeholderTextColor: cmd.c.muted
                color: cmd.c.text
                font.family: "Schibsted Grotesk"; font.pixelSize: 17
                background: null
                selectByMouse: true
                Keys.onDownPressed: cmd.move(1)
                Keys.onUpPressed: cmd.move(-1)
                Keys.onTabPressed: cmd.move(1)
                Keys.onBacktabPressed: cmd.move(-1)
                Keys.onReturnPressed: cmd.enter()
                Keys.onEnterPressed: cmd.enter()
                Keys.onPressed: event => {
                    if (event.key !== Qt.Key_PageDown && event.key !== Qt.Key_PageUp) return
                    cmd.current = Math.max(0, Math.min(cmd.results.length - 1, cmd.current + (event.key === Qt.Key_PageDown ? 8 : -8)))
                    event.accepted = true
                }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: cmd.c.hairline }
        Text {
            textFormat: Text.PlainText
            Layout.leftMargin: 18; Layout.topMargin: 12; Layout.bottomMargin: 4
            text: field.text.trim().length >= 2 ? plume.t.palette_results : plume.t.palette_actions
            font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.8
            color: cmd.c.muted
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(400, contentHeight)
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            currentIndex: cmd.current
            model: cmd.results
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: AbstractButton {
                id: row
                required property var modelData
                required property int index
                width: list.width
                leftInset: 8; rightInset: 8; leftPadding: 8; rightPadding: 8
                implicitHeight: 42
                hoverEnabled: true
                Accessible.name: modelData.text + (modelData.sub ? ", " + modelData.sub : "")
                HoverHandler { onPointChanged: cmd.pointed(row.index, point.scenePosition) }
                onClicked: cmd.run(index)
                background: Rectangle {
                    radius: 6
                    color: cmd.current === row.index ? cmd.c.tint : "transparent"
                }
                contentItem: RowLayout {
                    spacing: 12
                    Icon {
                        Layout.leftMargin: 10
                        name: row.modelData.icon; size: 18; hovered: cmd.current === row.index
                        color: row.modelData.id === "ornis" || cmd.current === row.index ? cmd.c.accent : cmd.c.muted
                    }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: row.modelData.text
                        font.family: "Schibsted Grotesk"; font.pixelSize: 15
                        color: cmd.current === row.index ? cmd.c.tintText : cmd.c.text
                        elide: Text.ElideRight
                    }
                    Text {                  // its keys, or what it is (« Courrier · Alice », « Conversation avec Ornis · hier »)
                        textFormat: Text.PlainText
                        Layout.rightMargin: 10
                        Layout.maximumWidth: 240
                        elide: Text.ElideRight
                        visible: text !== ""
                        text: row.modelData.keys ? KeyNames.keys(row.modelData.keys) : (row.modelData.sub || "")
                        font.family: row.modelData.keys ? "JetBrains Mono" : "Schibsted Grotesk"; font.pixelSize: 12
                        color: cmd.c.muted
                    }
                }
            }
        }
        Text {
            textFormat: Text.PlainText
            visible: !cmd.results || cmd.results.length === 0
            Layout.leftMargin: 18; Layout.topMargin: 6
            text: plume.t.palette_none
            font.family: "Schibsted Grotesk"; font.pixelSize: 14
            color: cmd.c.muted
        }
        Item { Layout.preferredHeight: 8 }
    }
}
