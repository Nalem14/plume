// The Book mode of Notes: the shelf, then a book: its bar, its edge, and the page shown. js/livre*.js of the web, drawn natively; what the pages say and change goes
// through « books » (notes_core/books.py), each change with « Annuler ».
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Item {
    id: book
    readonly property var c: theme.c
    property string page: ""                          // "" the shelf, else today | write | plan | world | time
    property bool compact: false
    property var asked: null                          // what the page is opened on: {key, …}
    readonly property bool opened: page !== ""
    readonly property bool calm: page === "write" && stage.item !== null && stage.item.calm === true
    readonly property var head: books.head
    readonly property bool ro: !!head.readonly
    signal noteRequested(string key)
    signal foldersRequested()
    signal left()
    readonly property var tabs: [{ page: "today", text: books.t.tabToday }, { page: "write", text: books.t.tabWrite }, { page: "plan", text: books.t.tabPlan }, { page: "world", text: books.t.tabWorld }, { page: "time", text: books.t.tabTime, count: head.bad || 0 }, { page: "review", text: books.t.tabReview, count: books.ornis.open }, { page: "readers", text: books.t.tabReaders, count: books.readers.head.count }, { page: "drafts", text: books.t.tabDrafts }, { page: "publish", text: books.t.tabPublish }]

    // ---- where one is
    function shelf() { leave(); page = "" }
    // o: what the page does with the scene (find, place, focus, calm…)
    function open(key, where, scene, o) {
        if (books.key !== key || page === "") leave()
        if (!books.open(key)) { shelf(); return }
        go(where || "today", scene || "", o)
    }
    function go(where, scene, o) {
        const same = where === page && stage.item
        if (!same) leave()
        asked = Object.assign({ key: scene || "" }, o || {})
        if (same) { if (stage.item.show && scene) stage.item.show(scene, o || {}); return }
        page = where
    }
    function leave() { if (stage.item && stage.item.leave) stage.item.leave(); books.flush() }
    function fiche(key) { go("world", key) }
    // from the shelf or the home: on the sentence where one stopped
    function resume(key, scene) { open(key, scene ? "write" : "today", scene, scene ? { place: 0, resume: true } : null) }
    // the shortcuts of the window (NotesView.qml)
    function toggleCalm() { if (page === "write" && stage.item) stage.item.setCalm(!stage.item.calm); else go("write", books.cur || books.day.last || "", { place: 0, calm: true }) }
    function toggleMargin() { if (page === "write" && stage.item) stage.item.showMargin(!stage.item.marginOn) }
    function back() { if (stage.item && stage.item.key) stage.item.key({ key: Qt.Key_Escape, modifiers: 0 }) }
    onVisibleChanged: if (!visible) leave()
    Connections {
        target: books
        function onTold(text, number) { if (number) win.toast.show(text, books.t.undo, () => { books.undo(number); if (book.page === "write" && stage.item) stage.item.show(books.cur, { focus: false }) }, 9); else win.toast.show(text) }
        function onGone() { book.page = ""; book.asked = null }
        function onSaved(ok, path) { win.toast.show(ok ? books.t.saved : app.t.export_failed) }
    }

    // ---- small questions
    // one line; blank: an empty answer is an answer
    function ask(title, value, hint, fn, blank) { line.title = title; line.fn = fn; line.blank = !!blank; words.text = value || ""; words.placeholderText = hint || ""; line.open(); Qt.callLater(() => { words.forceActiveFocus(); words.selectAll() }) }
    function confirm(title, text, yes, fn) { sure.ask(title, text, [{ id: "cancel", text: books.t.cancel }, { id: "yes", text: yes, kind: "danger" }], fn) }
    ODialog {
        id: line
        property var fn: null
        property bool blank: false
        width: Math.min(460, parent ? parent.width - 48 : 460)
        function done() { const v = words.text.replace(/\s+/g, " ").trim(); if (!v && !blank) return; close(); if (fn) fn(v) }
        OTextField { id: words; Layout.fillWidth: true; maximumLength: 300; Accessible.name: line.title; Keys.onReturnPressed: line.done(); Keys.onEnterPressed: line.done() }
        footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: line.close() }, OButton { kind: "primary"; text: books.t.save; enabled: line.blank || words.text.trim() !== ""; onClicked: line.done() }]
    }
    ChoiceDialog { id: sure }
    // a day, in a small calendar
    function chooseDate(item, iso, fn) { calendar.fn = fn; const d = iso ? new Date(iso + "T00:00") : new Date(); calendar.year = d.getFullYear(); calendar.month = d.getMonth(); calendar.iso = iso || ""; calendar.parent = item; calendar.y = item.height + 4; calendar.x = item.width - calendar.width; calendar.open() }
    Popup {
        id: calendar
        property var fn: null
        property int year; property int month; property string iso
        width: 282; padding: 14; margins: 8
        background: Item { Surface { anchors.fill: parent; color: book.c.overlay } Rectangle { anchors.fill: parent; radius: 12; color: "transparent"; border.width: 1; border.color: book.c.overlayLine } }
        focus: true
        function shift(by) { const m = month + by; year += Math.floor(m / 12); month = (m + 12) % 12 }
        // the arrows go from day to day, Entrée takes it
        function step(days) { const d = iso ? new Date(iso + "T12:00") : new Date(); d.setDate(d.getDate() + days); year = d.getFullYear(); month = d.getMonth(); iso = String(year).padStart(4, "0") + "-" + String(month + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0") }
        onOpened: contentItem.forceActiveFocus()
        contentItem: Column {
            spacing: 8
            Keys.onPressed: event => { const by = ({ [Qt.Key_Left]: -1, [Qt.Key_Right]: 1, [Qt.Key_Up]: -7, [Qt.Key_Down]: 7 })[event.key]; if (by && !yearField.activeFocus) calendar.step(by); else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && calendar.iso) { calendar.close(); if (calendar.fn) calendar.fn(calendar.iso) } else return; event.accepted = true }
            RowLayout {
                width: parent.width
                Say { Layout.fillWidth: true; leftPadding: 6; text: desk.monthName(calendar.year, calendar.month + 1); size: 15; font.weight: Font.Bold }
                OButton { kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "chevronLeft"; iconSize: 13; tip: app.t.month_before; onClicked: calendar.shift(-1) }
                OButton { kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "chevronRight"; iconSize: 13; tip: app.t.month_after; onClicked: calendar.shift(1) }
            }
            // a story is seldom of this year
            RowLayout {
                width: parent.width; spacing: 2
                Item { Layout.fillWidth: true }
                OButton { kind: "quiet"; height_: 28; implicitWidth: 30; text: "−"; Accessible.name: String(calendar.year - 1); onClicked: calendar.year = Math.max(1, calendar.year - 1) }
                OTextField { id: yearField; implicitWidth: 66; implicitHeight: 30; horizontalAlignment: Text.AlignHCenter; validator: IntValidator { bottom: 1; top: 9999 } maximumLength: 4; Accessible.name: desk.monthName(calendar.year, calendar.month + 1); onTextEdited: { const v = parseInt(text); if (v > 0) calendar.year = v } Binding on text { value: String(calendar.year); when: !yearField.activeFocus } }
                OButton { kind: "quiet"; height_: 28; implicitWidth: 30; text: "+"; Accessible.name: String(calendar.year + 1); onClicked: calendar.year = Math.min(9999, calendar.year + 1) }
            }
            Grid {
                columns: 7
                Repeater { model: app.t.weekdays.split(","); Say { required property string modelData; width: 36; height: 22; horizontalAlignment: Text.AlignHCenter; text: modelData[0].toUpperCase(); size: 12; font.weight: Font.DemiBold; muted: true } }
                Repeater {
                    model: 42
                    AbstractButton {
                        id: day
                        required property int index
                        readonly property var d: { const first = new Date(2000, calendar.month, 1); first.setFullYear(calendar.year); const x = new Date(first); x.setDate(1 + index - (first.getDay() + 6) % 7); return x }
                        readonly property string iso: String(d.getFullYear()).padStart(4, "0") + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0")
                        width: 36; height: 32; hoverEnabled: true
                        Accessible.name: iso
                        onClicked: { calendar.close(); if (calendar.fn) calendar.fn(iso) }
                        background: Rectangle { anchors.fill: parent; anchors.margins: 1; radius: 7; color: day.iso === calendar.iso ? book.c.action : day.hovered ? book.c.hover : "transparent"; border.width: day.visualFocus ? 2 : 0; border.color: book.c.saffron }
                        contentItem: Say { text: day.d.getDate(); size: 13; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; color: day.iso === calendar.iso ? book.c.actionText : book.c.text; opacity: day.d.getMonth() === calendar.month ? 1 : 0.4 }
                    }
                }
            }
        }
    }

    function confirmDo(title, text, yes, fn) { sure.ask(title, text, [{ id: "cancel", text: books.t.cancel }, { id: "yes", text: yes, kind: "primary" }], fn) }

    // ---- the one Ornis, beside the page (Plume's panel, or this window's: lender.py): the book is lent to it, what is done here shows there
    property var marked: null                         // the scenes « and if… » would change, lit on the edge
    onOpenedChanged: if (!opened) marked = null
    readonly property string here: page === "write" ? books.cur : stage.item && stage.item.cur ? stage.item.cur : books.cur
    onHereChanged: books.ornis.here = here
    Component { id: turn_; OrnisTurn {} }
    Component { id: face_; Item { property var face: ({}); implicitWidth: 28; implicitHeight: 34; Cover { visible: !!parent.face.cover; anchors.centerIn: parent; width: 22; small: true; book: parent.face.cover || ({}) } CardFace { visible: !parent.face.cover; anchors.centerIn: parent; size: 28; face: parent.face.cover ? ({}) : parent.face } } }
    Component.onCompleted: lender.setViews(turn_, face_)
    // a scene named in an answer
    function follow(link) { const p = link.slice(6).split(":"); go("write", p[0], p[1] ? { find: decodeURIComponent(p[1]) } : { at: "start" }) }
    function roleRows() { return [{ head: books.t.orRole }].concat(["off", "read", "write"].map(r => ({ text: books.t["orRole_" + r], sub: books.t["orRole_" + r + "_s"], checked: books.ornis.role === r, run: () => books.ornis.setRole(r) }))) }
    function roles(item) { chooser.show(item, roleRows()) }
    function untilRows() { const w = books.ornis.speaking; return [{ text: books.t.talkEnd, checked: !w.until, run: () => books.ornis.talkUntil(w.key, "") }].concat(books.scenes().map(s => ({ text: s.text, checked: s.key === w.until, run: () => books.ornis.talkUntil(w.key, s.key) }))) }
    function talkTo(key) { books.ornis.talkTo(key) }
    // what to do with a passage chosen on the sheet
    function passage(item, scene, words, at) {
        if (!books.ornis.on) { roles(item); return }
        chooser.show(item, books.ornis.deeds().map(x => !x.what ? { line: true } : x.what === "allow" ? { icon: "sliders", text: x.text, sub: x.sub, run: () => roles(item) } : x.what === "free" ? { icon: "edit", text: x.text, run: () => ask(x.text, "", books.t.do_freePh, v => books.ornis.passage(scene, words, "free", v)) }
            : { icon: x.what === "ask" ? "chat" : "", text: x.text, sub: x.sub, run: () => books.ornis.passage(scene, words, x.what, "") }), at)
    }
    function stuck(scene) { books.ornis.stuck(scene) }
    function whatIf() { ask(books.t.whatIf, "", books.t.whatIfPh, v => books.ornis.whatIf(v)) }
    function fillPlan() { filler.start() }
    FillPlan { id: filler }
    Connections {
        target: books.ornis
        function onChanged() { if (!books.ornis.on) book.marked = null }
        function onMenuAsked(item, which) { if (book.visible) chooser.show(item, which === "until" ? book.untilRows() : book.roleRows(), { x: 0, above: true }) }
        function onFollowed(link) { book.follow(link) }
        function onMarked(keys) { book.marked = keys || null }
        function onLeaveAsked(title, text) { leaving.said = false; leaving.title = title; leaving.text = text; leaving.open() }
    }
    ODialog {
        id: leaving
        property string text
        property bool said: false
        width: Math.min(480, parent ? parent.width - 48 : 480)
        onClosed: if (!said) books.ornis.goOn(false)
        Say { Layout.fillWidth: true; text: leaving.text; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.2 }
        footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: leaving.close() }, OButton { kind: "primary"; text: books.t.rvGoOn; onClicked: { leaving.said = true; leaving.close(); books.ornis.goOn(true) } }]
    }

    // ---- the readers
    function invite(id, draft) { inviter.start(id, draft) }
    function mail(m) { app.compose("mailto:" + encodeURIComponent(m.email || "").replace("%40", "@") + "?subject=" + encodeURIComponent(m.subject) + "&body=" + encodeURIComponent(m.body)) }
    Invite { id: inviter }
    // ---- those who write in it
    ShareBook { id: sharer }
    Connections { target: books.share; function onAdopted(key) { if (book.visible && !book.opened) book.open(key, "today") } }
    LinkReady {}

    // ---- the dialogs of a book
    function newBook() { creator.start() }
    function settings(key) { settings_.start(key || books.key) }
    function importInto(key) { importer.start(key || "", []) }
    function importFiles(paths) { importer.start("", paths) }
    function askGoal() { goal.start() }
    function jot() { jotter.start() }
    function endSession() { ender.start() }
    function cuts() { cuts_.start() }
    function versions(scene) { versions_.start(scene) }
    function find() { finder.start() }
    NewBook { id: creator }
    BookSettings { id: settings_ }
    BookImport { id: importer }
    Goal { id: goal }
    Jot { id: jotter }
    EndSession { id: ender }
    Cuts { id: cuts_ }
    SceneVersions { id: versions_ }
    Finder { id: finder }
    FileDialog { id: saver; property string of; fileMode: FileDialog.SaveFile; defaultSuffix: "md"; onAccepted: books.saveText(of, String(selectedFile)) }
    function saveText(key) { saver.of = key; saver.currentFile = "file:" + encodeURIComponent(books.textName(key)); saver.open() }
    function remove(key) { confirm(books.t.bookDelete, books.removeAsk(key), books.t["delete"], () => { if (books.key === key) shelf(); books.remove(key) }) }
    function menuOf(item, key, readonly) {
        const address = books.address(key), given = books.share.owner(key)
        chooser.show(item, [{ icon: "settings", text: books.t.bookSettings, off: readonly, run: () => settings(key) }, key === books.key && opened && !readonly ? { icon: "ornis", text: books.t.orBook, sub: books.t["orRole_" + books.ornis.role], menu: roleRows } : null, address ? { icon: "people", text: books.t.bookShare, sub: books.t.bookShare_s, run: () => sharer.start(key) } : null,
            readonly ? null : { icon: "upload", text: books.t.impInto, sub: books.t.impInto_s, run: () => importInto(key) }, { icon: "download", text: books.t.bookText, sub: books.t.bookText_s, run: () => saveText(key) }, given ? { line: true } : null, given ? { icon: "close", text: books.t.bookLeave, sub: books.say("bookLeave_s", { n: given }), run: () => confirm(books.t.bookLeave, books.share.leaveAsk(key), books.t.bookLeave, () => { if (books.key === key) shelf(); books.share.leave(key) }) } : null, readonly || given ? null : { line: true }, readonly || given ? null : { icon: "trash", text: books.t.bookDelete, danger: true, run: () => remove(key) }])
    }
    Choose { id: chooser; implicitWidth: 330 }

    // ---- the page
    Rectangle { anchors.fill: parent; color: book.c.bg }
    Shelf { anchors.fill: parent; visible: !book.opened }
    ColumnLayout {
        anchors.fill: parent
        visible: book.opened
        spacing: 0
        Item {
            id: top
            visible: !book.calm
            Layout.fillWidth: true
            Layout.preferredHeight: 58
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 10; anchors.rightMargin: 12
                spacing: 4
                // the way out, said: the cover alone did not say it
                OButton { kind: "quiet"; Layout.preferredWidth: 34; implicitWidth: 34; iconName: "chevronLeft"; iconSize: 16; tip: books.t.backToBooks + "  (Alt+←)"; onClicked: book.shelf() }
                AbstractButton {
                    id: mine
                    Layout.minimumWidth: Math.min(140, implicitWidth); Layout.preferredWidth: implicitWidth; Layout.preferredHeight: 46
                    implicitWidth: Math.min(290, Math.max(called.implicitWidth, long_.implicitWidth) + 56)
                    hoverEnabled: true
                    Accessible.name: books.t.yourBooks + ", " + (book.head.title || "")
                    ToolTip.text: books.t.yourBooks; ToolTip.visible: hovered; ToolTip.delay: 450
                    onClicked: book.shelf()
                    background: Rectangle { radius: 8; color: mine.hovered ? Qt.alpha(book.c.text, 0.06) : "transparent"; border.width: mine.visualFocus ? 2 : 0; border.color: book.c.saffron }
                    contentItem: Item {
                        Cover { x: 6; anchors.verticalCenter: parent.verticalCenter; width: 25; small: true; book: books.head.cover || ({}) }
                        Column { id: said; x: 42; anchors.verticalCenter: parent.verticalCenter; Say { id: called; width: mine.width - 52; elide: Text.ElideRight; text: book.head.title || ""; serif: true; size: 17; font.weight: Font.DemiBold } Say { id: long_; width: mine.width - 52; elide: Text.ElideRight; text: book.head.sub || ""; size: 12; muted: true } }
                    }
                }
                ListView {
                    id: tabs_
                    Layout.fillWidth: true; Layout.fillHeight: true
                    orientation: ListView.Horizontal
                    clip: true; boundsBehavior: Flickable.StopAtBounds
                    model: book.tabs
                    currentIndex: book.tabs.findIndex(t => t.page === book.page)
                    highlightFollowsCurrentItem: true; highlight: null; highlightMoveDuration: 0
                    delegate: AbstractButton {
                        id: tab
                        required property var modelData
                        readonly property bool on: modelData.page === book.page
                        height: ListView.view.height; implicitWidth: label.implicitWidth + 24 + (badge.visible ? badge.width + 5 : 0)
                        hoverEnabled: true
                        Accessible.role: Accessible.PageTab; Accessible.name: modelData.text; Accessible.selected: on
                        onClicked: book.go(modelData.page)
                        background: Item { Rectangle { visible: tab.on; x: 12; width: parent.width - 24; height: 3; radius: 1.5; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; color: book.c.famOrganize } Rectangle { visible: tab.visualFocus; anchors.fill: parent; anchors.margins: 6; radius: 6; color: "transparent"; border.width: 2; border.color: book.c.saffron } }
                        contentItem: Item {
                            Say { id: label; x: 12; anchors.verticalCenter: parent.verticalCenter; text: tab.modelData.text; size: 14.5; font.weight: Font.DemiBold; color: tab.on || tab.hovered ? book.c.text : book.c.muted }
                            Rectangle { id: badge; visible: !!tab.modelData.count; anchors.left: label.right; anchors.leftMargin: 5; anchors.verticalCenter: parent.verticalCenter; width: n.implicitWidth + 10; height: 16; radius: 8; color: Ink.tint(theme, "prune"); Say { id: n; anchors.centerIn: parent; text: tab.modelData.count || ""; mono: true; size: 11; font.weight: Font.DemiBold; color: Ink.ink(theme, "prune") } }
                        }
                    }
                }
                OButton { kind: "quiet"; implicitWidth: 38; iconName: "search"; tip: books.t.findIn + "  (Ctrl+F)"; onClicked: book.find() }
                // in Plume its button is in the strip above, for every module: there is one Ornis
                OButton { visible: win.viewKeys; kind: win.beside ? "accent" : "quiet"; implicitWidth: 38; iconName: "ornis"; tip: "Ornis  (Ctrl+J)"; onClicked: lender.toggle() }
                OButton { id: more; kind: "quiet"; implicitWidth: 38; iconName: "more"; tip: books.t.more; onClicked: book.menuOf(more, books.key, book.ro) }
            }
        }
        RowLayout {
            id: band
            visible: book.opened && !book.calm && (book.marked !== null || book.page === "write" || book.page === "plan" || book.page === "time") && (book.head.scenes || 0) > 1
            Layout.fillWidth: true
            Layout.leftMargin: 18; Layout.rightMargin: 12
            Layout.preferredHeight: 60
            spacing: 14
            readonly property var layers: { books.head; return visible ? books.layers() : [] }
            readonly property string shown: { const v = books.view.layer || "state"; return layers.some(x => x.value === v) ? v : "state" }
            Edge { id: edge; objectName: "edge"; Layout.fillWidth: true; Layout.preferredHeight: 58; shows: band.shown; hits: book.marked; cur: book.page === "write" ? books.cur : stage.item && stage.item.cur ? stage.item.cur : ""; onChosen: key => book.go("write", key, { at: "start", focus: true }) }
            OButton { id: shower; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 9; Layout.maximumWidth: 190; clip: true; kind: "quiet"; height_: 30; iconName: "chevronDown"; iconSize: 13; font.pixelSize: 13; text: { const l = band.layers.find(x => x.value === band.shown); return l ? l.text : "" } tip: books.t.edgeShows; onClicked: chooser.show(shower, [{ head: books.t.edgeShows }].concat(band.layers.map(x => ({ text: x.text, checked: x.value === band.shown, run: () => books.setView("layer", x.value === "state" ? null : x.value) })))) }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: book.c.line; visible: !book.calm && book.page !== "today" }
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            Loader {
                id: stage
                objectName: "stage"
                height: parent.height; width: parent.width
                active: book.opened && books.key !== ""
                sourceComponent: ({ today: today_, write: write_, plan: plan_, world: world_, time: time_, review: review_, readers: readers_, drafts: drafts_, publish: publish_ })[book.page] || null
                onLoaded: { const a = book.asked; book.asked = null; Qt.callLater(() => { if (stage.item && stage.item.begin) stage.item.begin(a || { key: "" }) }) }
            }
        }
    }
    Component { id: today_; Today {} }
    Component {
        id: write_
        Write {
            // where one stopped, else the first scene
            function begin(a) {
                const last = books.day.last, scenes = books.scenes(), known = k => k && scenes.some(s => s.key === k)
                const key = a.key && (known(a.key) || books.go(a.key)) ? a.key : known(last) ? last : scenes.length ? scenes[0].key : books.head.readonly ? "" : books.addScene(-1, "")
                if (!key) return
                const o = Object.assign({}, a)
                if (o.place !== undefined || !a.key) { if (key === last) o.place = books.day.at; else { delete o.place; o.at = "start" } }
                show(key, o)
            }
        }
    }
    Component { id: plan_; Plan {} }
    Component { id: world_; World {} }
    Component { id: time_; Time {} }
    Component { id: review_; Review {} }
    Component { id: readers_; Readers {} }
    Component { id: drafts_; Drafts {} }
    Component { id: publish_; Publish {} }
}
