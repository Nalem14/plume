// A last look before a message leaves (aid « check »; js/inbox-proof.js in the browser): something asked and left without a
// word, an attachment announced and not there, a time already taken in the calendar, a day or an amount that does not match.
// Only when there is something to say, and one can always send as it is; « Envoyer » again while it reads sends at once.
// An attachment announced also proposes the right file of the Drive while one writes. What the words say by themselves
// (announced, wrongDays) asks nothing to Ornis; the rest is one request, begun when the pointer reaches the button and
// dropped after a few seconds: a message is never held back for that. Never someone excluded.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: proof
    readonly property var c: theme.c
    readonly property var rules: OrnisMail.rules
    // the composer's
    property var writer
    property var editor
    property var hint: null              // OrnisHint: the language of the message answered
    property var addressees: []              // every recipient, addresses
    property var names: []               // of the attachments
    property string mailSubject
    property bool sending                // a check may start
    signal send()                        // looked at, or sent as it is
    signal attach(var paths)
    signal pick()                        // a file of this computer
    signal pickDrive(var files, string words)

    readonly property bool on: OrnisMail.aid("check")
    property var items: []               // what is said: {type: missed | file | lang | meeting | date | wrong, …}
    property bool checking               // « Envoyer » waits for it
    property bool waiting                // …and it shows
    property var look: null              // {key, request, found, done}: the last request
    property int looks: 0
    property string passed               // sent as it is, unchanged since
    property var file: null              // of the Drive, proposed while one writes: {query, files}
    property var refused: ({})
    property var drive: ({})             // the words looked for: what was found
    readonly property int most: 2        // requests by message: a corrected one is read once more, then it goes

    visible: waiting || items.length > 0 || !!file
    implicitHeight: visible ? col.implicitHeight : 0

    function key() { return JSON.stringify([writer.own(), addressees, names.length]) }
    function announced() { return names.length ? null : rules.announced(writer.own()) }
    function reset() {
        drop()
        looks = 0; passed = ""; file = null; refused = ({}); looked.stop()
    }
    // nothing on screen, nothing waited for
    function drop() {
        items = []; checking = false; waiting = false
        late.stop(); show_.stop()
        if (look && !look.done) OrnisMail.cancel(look.request)
        look = null
    }

    // ---- the request ----
    function read() {
        const k = key(), text = writer.own()
        if (look && look.key === k) return
        if (look && !look.done) OrnisMail.cancel(look.request)
        const mine = look = { key: k, request: 0, found: [], done: true }
        if (looks >= most || rules.plain(text).trim().length < 25 || !mailornis.ready || OrnisMail.neverRead(addressees)) return
        looks++
        mine.done = false
        const one = OrnisMail.aid("tone") && writer.tone.one ? rules.toneNames(writer.tone.known, writer.tone.one) : {}
        const d = { uiLang: plume.lang, called: one.said ? one.name : "", now: new Date(), to: addressees.map(a => OrnisMail.who(OrnisMail.person(a))).join(", "), subject: mailSubject, text: text, context: writer.context, files: names }
        mine.request = OrnisMail.ask(rules.proofPrompt(d), 20, answer => {
            mine.found = (rules.parseProof(rules.clean(answer), d) || []).filter(x => x.type !== "meeting" || agenda.clash(x.start, x.end || ""))
            mine.done = true
            if (look === mine) arrived()
        }, e => {
            mine.done = true
            if (e.kind === "quota" && !OrnisMail.limitTold) { OrnisMail.limitTold = true; plume.toast(OrnisMail.t("proofLimit") + " " + OrnisMail.why(e)) }
            if (look === mine) arrived()
        })
    }
    // the pointer is on « Envoyer »: read now, there will be less to wait
    function soon() { if (on && addressees.length && !checking && !writer.reviewing && writer.mode === "") soonTimer.restart() }
    Timer { id: soonTimer; interval: 120; onTriggered: if (!proof.checking && proof.sending) proof.read() }

    // ---- before it leaves ----
    // true: it may leave now; false: send() comes later, or something is said
    function allows() {
        if (!on || passed === key()) { drop(); return true }
        if (checking) { drop(); return true }          // « Envoyer » again: without waiting
        items = []
        read()
        if (look.done) return verdict()
        checking = true
        show_.restart(); late.restart()
        return false
    }
    Timer { id: show_; interval: 250; onTriggered: proof.waiting = proof.checking }
    Timer { id: late; interval: 9000; onTriggered: { OrnisMail.cancel(proof.look.request); proof.look.done = true; proof.arrived() } }
    function arrived() {
        if (!checking) return
        checking = false; waiting = false
        late.stop(); show_.stop()
        // changed meanwhile: what was read is no longer what would leave
        if (!sending || look.key !== key()) return
        if (verdict()) send()
    }
    function verdict() {
        const text = writer.own(), missing = announced(), days = rules.wrongDays(text, new Date()), said = {}, lang = hint ? hint.gap() : null
        const all = (missing ? [{ type: "file", quote: missing.quote, query: missing.query }] : []).concat(lang ? [{ type: "lang", quote: "", gap: lang }] : [], days, look.found).filter(x => {
            // the day said twice, by the words and by Ornis
            if (x.type === "wrong" && days.some(d => x.quote.indexOf(d.date) >= 0 || d.quote.indexOf(x.quote) >= 0)) return false
            const k = x.type + (x.title || x.quote)
            return said[k] ? false : (said[k] = true)
        })
        if (!all.length) return true
        passed = look.key                                // « Envoyer » again, unchanged: it goes
        file = null
        items = all
        if (missing && missing.query) search(missing.query, () => {})
        Qt.callLater(() => rows.focusFirst())
        return false
    }
    function sendAnyway() { passed = key(); items = []; send() }
    // x comes from its line, where it is a copy
    function away(x) { items = items.filter(y => y.type !== x.type || y.quote !== x.quote || y.title !== x.title) }

    // ---- what can be done ----
    function complete(x) { away(x); writer.tell({ text: OrnisMail.t("proofAbout", { s: x.title }) + " " }) }
    function translate(x) { away(x); hint.translate(x.gap) }
    function fixDay(x) {
        const md = writer.own(), day = x.quote.split(/[\s,]/)[0], i = md.indexOf(x.quote)
        if (i >= 0) writer.put(md.slice(0, i) + (day.charAt(0) === day.charAt(0).toUpperCase() ? x.day.charAt(0).toUpperCase() + x.day.slice(1) : x.day) + md.slice(i + day.length))
        away(x)
    }
    function see(x) {
        const a = editor.area, spot = rules.locate(a.getText(0, a.length), x.quote)
        a.forceActiveFocus()
        if (spot) a.select(spot.start, spot.end)
    }
    function join(path) {
        OrnisMail.wait(mailornis.fetchFiles([path]), got => {
            if (got.files.length) proof.attach(got.files)
            else plume.toast(plume.t.drive_fetch_failed.replace("%1", got.lost.join(", ")))
        }, () => {})
    }

    // ---- the right file, while one writes ----
    function search(query, done) {
        if (drive[query]) { done(drive[query]); return }
        OrnisMail.wait(mailornis.findFiles(query.split(/\s+/)), found => { const next = Object.assign({}, drive); next[query] = found; drive = next; done(found) }, () => {})
    }
    function changed() { if (on) looked.restart() }
    onNamesChanged: { if (names.length) { file = null; items = items.filter(x => x.type !== "file") } changed() }
    Timer {
        id: looked
        interval: 900
        onTriggered: {
            const a = proof.on && proof.sending && !proof.writer.reviewing && !proof.items.length ? proof.announced() : null
            if (!a || !a.query || proof.refused[a.query]) { proof.file = null; return }
            if (proof.file && proof.file.query === a.query) return
            proof.search(a.query, found => {
                const still = proof.sending ? proof.announced() : null
                if (found.length && still && still.query === a.query && !proof.items.length) proof.file = { query: a.query, files: found }
            })
        }
    }

    ColumnLayout {
        id: col
        anchors { left: parent.left; right: parent.right; top: parent.top }
        spacing: 0
        // « Devis-2026.pdf est dans votre Drive »
        Rectangle {
            objectName: "proofFile"
            visible: !!proof.file
            Layout.fillWidth: true
            Layout.leftMargin: 24; Layout.rightMargin: 16; Layout.bottomMargin: 8
            implicitHeight: fileRow.implicitHeight + 12
            radius: 8
            color: proof.c.tint
            RowLayout {
                id: fileRow
                anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12; rightMargin: 6 }
                spacing: 8
                Icon { name: "document"; size: 17; color: proof.c.famDocs }
                Text {
                    textFormat: Text.StyledText
                    Layout.fillWidth: true
                    text: proof.file ? "<b>" + OrnisMail.esc(proof.file.files[0].name) + "</b> " + OrnisMail.esc(OrnisMail.t("fileInDrive")) : ""
                    wrapMode: Text.Wrap
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: proof.c.text
                }
                OButton { height_: 30; iconName: "clip"; iconSize: 15; text: OrnisMail.t("filesAttach"); onClicked: { const path = proof.file.files[0].path; proof.file = null; proof.join(path) } }
                OButton { height_: 30; kind: "quiet"; text: OrnisMail.t("filesOther"); onClicked: proof.pickDrive(proof.file.files, proof.file.query) }
                OButton { height_: 30; implicitWidth: 30; kind: "quiet"; iconName: "close"; iconSize: 11; tip: OrnisMail.t("close"); onClicked: { proof.refused[proof.file.query] = true; proof.file = null } }
            }
        }
        RowLayout {
            visible: proof.waiting
            Layout.fillWidth: true
            Layout.leftMargin: 24; Layout.rightMargin: 16; Layout.topMargin: 4; Layout.bottomMargin: 8
            spacing: 8
            OrnisThinking { text: OrnisMail.t("proofReading") }
            Item { Layout.fillWidth: true }
            OButton { objectName: "proofSkip"; height_: 30; text: OrnisMail.t("proofSkip"); onClicked: { proof.drop(); proof.send() } }
        }
        Rectangle {
            objectName: "proofPanel"
            visible: proof.items.length > 0
            Layout.fillWidth: true
            implicitHeight: said.implicitHeight
            color: theme.dark ? proof.c.bg : Qt.tint(proof.c.card, Qt.alpha(proof.c.saffron, 0.07))
            Accessible.role: Accessible.AlertMessage
            Accessible.name: OrnisMail.t("proofTitle") + " " + proof.items.length
            Rectangle { width: parent.width; height: 1; color: proof.c.line }
            ColumnLayout {
                id: said
                width: parent.width
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 24; Layout.rightMargin: 16; Layout.topMargin: 10
                    spacing: 8
                    Icon { name: "ornis"; size: 17; color: proof.c.accent }
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("proofTitle"); font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.Bold; color: proof.c.text }
                    OButton { kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11; tip: OrnisMail.t("close"); onClicked: proof.items = [] }
                }
                // more than fits: they scroll, « Envoyer quand même » stays in sight
                Flickable {
                    id: rows
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(contentHeight, Math.max(96, (proof.Window.height || 720) * 0.34))
                    contentHeight: list.implicitHeight
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: rows.contentHeight > rows.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
                    function focusFirst() { const first = points.itemAt(0); if (first) first.main.forceActiveFocus(Qt.TabFocusReason) }
                    ColumnLayout {
                        id: list
                        width: rows.width
                        spacing: 0
                        Repeater {
                            id: points
                            model: proof.items
                            GridLayout {
                                id: point
                                required property var modelData
                                required property int index
                                readonly property string type: modelData.type
                                readonly property var found: type === "file" ? proof.drive[modelData.query] || [] : []
                                readonly property bool narrow: rows.width < 620
                                property alias main: mainButton
                                objectName: "proofPoint"
                                Layout.fillWidth: true
                                Layout.leftMargin: 24; Layout.rightMargin: 16
                                Layout.topMargin: 8; Layout.bottomMargin: 6
                                columns: 3
                                columnSpacing: 10; rowSpacing: 6
                                Icon {
                                    Layout.alignment: Qt.AlignTop; Layout.topMargin: 2
                                    name: point.type === "lang" ? "globe" : point.type === "file" ? "clip" : point.type === "meeting" ? "calendar" : point.type === "missed" ? "reply" : "warning"
                                    size: 17; color: proof.c.saffronInk
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    Layout.columnSpan: point.narrow ? 2 : 1
                                    spacing: 2
                                    Text {
                                        textFormat: Text.PlainText
                                        Layout.fillWidth: true
                                        text: point.type === "missed" ? OrnisMail.t("proofMissed", { s: point.modelData.title })
                                            : point.type === "file" ? (point.modelData.query ? OrnisMail.t("proofFile", { s: point.modelData.query }) : OrnisMail.t("proofFileAny"))
                                            : point.type === "lang" ? proof.hint.gapText(point.modelData.gap)
                                            : point.type === "meeting" ? OrnisMail.t("proofBusy", { d: OrnisMail.dateText(point.modelData.start) })
                                            : point.type === "date" ? OrnisMail.t("proofDay", { d: point.modelData.date, j: point.modelData.day }) : point.modelData.why
                                        wrapMode: Text.Wrap
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                                        color: proof.c.text
                                    }
                                    Text { visible: point.modelData.quote !== ""; textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.quoted(point.modelData.quote); wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: proof.c.muted }
                                }
                                Row {
                                    Layout.alignment: Qt.AlignTop
                                    Layout.row: point.narrow ? 1 : 0; Layout.column: point.narrow ? 1 : 2
                                    spacing: 6
                                    OButton {
                                        id: mainButton
                                        height_: 30; iconSize: 15
                                        iconName: point.type === "missed" ? (mailornis.voice.available ? "mic" : "ornis") : point.type === "lang" ? "ornis" : point.type === "file" ? "clip" : point.type === "meeting" ? "calendar" : "edit"
                                        text: point.type === "missed" ? OrnisMail.t("proofComplete")
                                            : point.type === "lang" ? OrnisMail.t("gapDo")
                                            : point.type === "file" ? (point.found.length ? OrnisMail.t("fileJoin", { f: point.found[0].name.length > 30 ? point.found[0].name.slice(0, 15) + "…" + point.found[0].name.slice(-11) : point.found[0].name }) : OrnisMail.t("proofPick"))
                                            : point.type === "meeting" ? OrnisMail.t("proofAgenda") : point.type === "date" ? OrnisMail.t("proofFix", { s: point.modelData.day }) : OrnisMail.t("proofSee")
                                        onClicked: point.type === "missed" ? proof.complete(point.modelData)
                                                 : point.type === "lang" ? proof.translate(point.modelData)
                                                 : point.type === "file" ? (point.found.length ? proof.join(point.found[0].path) : proof.pick())
                                                 : point.type === "meeting" ? plume.open("calendar", "--date=" + point.modelData.start.slice(0, 10))
                                                 : point.type === "date" ? proof.fixDay(point.modelData) : proof.see(point.modelData)
                                    }
                                    OButton { visible: point.found.length > 0; height_: 30; kind: "quiet"; text: OrnisMail.t("filesOther"); onClicked: proof.pickDrive(point.found, point.modelData.query) }
                                }
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 24; Layout.rightMargin: 16; Layout.topMargin: 4; Layout.bottomMargin: 10
                    spacing: 8
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: OrnisMail.t("proofHint"); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: proof.c.muted }
                    OButton { objectName: "proofSend"; height_: 32; iconName: "send"; iconSize: 15; text: OrnisMail.t("sendAnyway"); onClicked: proof.sendAnyway() }
                }
            }
        }
    }
    Component.onDestruction: if (look && !look.done) OrnisMail.cancel(look.request)
}
