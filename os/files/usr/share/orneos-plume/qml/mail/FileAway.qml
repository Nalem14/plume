// « Ranger dans Drive » (as nextcloud/apps/inbox/js/inbox-filing.js): the folder is proposed, from where the documents of this
// sender went last time, else from where files of the same kind are; one click files them, another folder is one click away.
// A deadline read by Ornis in the message (a bill, a paper to give back): its reminder goes with it, to tick. No AI here.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: filing
    objectName: "fileAway"
    readonly property var around: mailornis.around
    property int messageId: 0
    property var atts: []
    property var from: ({ label: "", email: "" })
    property string box: "orneos"
    property var due: null               // {title, start}
    property var link: ({ mid: "", subject: "" })
    property var folders: []
    property string dir
    property bool looking
    property bool byHand
    property int turn: 0
    property string kept
    property var like: []
    property int left: 0                 // of the two answers waited for
    title: OrnisMail.t(atts.length > 1 ? "saveAllToFiles" : "saveToFiles")
    tint: theme.c.famDocs
    width: Math.min(500, parent ? parent.width - 32 : 500)

    // atts: [{index, name, size, type}] of this message; about: {from: {label, email}, box, due, mid, subject}
    function show(id, atts_, about) {
        if (!atts_.length) return
        messageId = id; atts = atts_; from = about.from; box = about.box || "orneos"; due = about.due || null; link = { mid: about.mid || "", subject: about.subject || "" }
        folders = []; dir = ""; byHand = false; remind.checked = false; kept = ""; like = []; looking = true; left = 2
        const mine = ++turn, answered = () => { if (mine === turn && --left <= 0) propose() }
        if (from.email && !OrnisMail.mine(from.email)) OrnisMail.wait(around.folderOf(from.email, box), p => { if (mine === turn) kept = p; answered() }, answered)
        else left--
        let words = []
        atts.some(a => { words = OrnisMail.rules.fileWords(a.name); return words.length > 0 })
        const take = l => { if (mine === turn) like = l; answered() }
        if (words.length) OrnisMail.wait(mailornis.findFiles(words.slice(0, 2)), l => l.length || words.length < 2 ? take(l) : OrnisMail.wait(mailornis.findFiles([words[0]]), take, () => take([])), () => take([]))
        else answered()
        open()
        waiting.restart()
    }
    // the cloud is slow: what is known by then
    Timer { id: waiting; interval: 3500; onTriggered: if (filing.looking) filing.propose() }
    function propose() {
        waiting.stop()
        if (!looking || byHand) { looking = false; return }
        looking = false
        folders = OrnisMail.rules.folders({ kept: kept, like: like })
        dir = folders.length ? folders[0].path : ""
        if (dir) here.forceActiveFocus()
    }
    function chosen(path) {
        byHand = true; looking = false
        folders = [{ path: path, why: "chosen", name: "" }].concat(folders.filter(f => f.path !== path && f.why !== "chosen"))
        dir = path
    }
    function short_(path) { return path === "/" ? OrnisMail.t("driveRoot") : path.slice(1).split("/").join(" › ") }
    function size(bytes) { return bytes >= 1048576 ? (bytes / 1048576).toLocaleString(Qt.locale(plume.locale), "f", 1) + " " + plume.t.unit_mb : Math.max(1, Math.round(bytes / 1024)) + " " + plume.t.unit_kb }
    // what is needed goes along: another document may be asked for while this one leaves
    function save() {
        const job = { id: messageId, atts: atts, dir: dir, email: from.email, box: box, link: link, remind: due && remind.checked ? due : null }
        close()
        send(job, atts)
    }
    function send(job, some) {
        win.say(OrnisMail.t("saving"))
        OrnisMail.wait(around.file(job.id, some.map(a => a.index), job.dir, job.email, job.box), r => {
            win.unsay(OrnisMail.t("saving"))
            const rest = some.filter(a => r.left.indexOf(a.index) >= 0)
            if (rest.length) {
                // what is already filed is not filed twice
                const done = job.atts.length - rest.length
                win.say(r.why === "offline" ? OrnisMail.t("offlineShort") : done ? OrnisMail.t("fileSome", { n: done, m: job.atts.length }) : OrnisMail.t("fileFailed"), OrnisMail.t("retry"), () => filing.send(job, rest))
                return
            }
            win.say(job.atts.length > 1 ? OrnisMail.t("savedAllInFiles", { n: job.atts.length, s: short_(job.dir) }) : OrnisMail.t("savedInFiles", { s: short_(job.dir) }), OrnisMail.t("open"), () => around.openFolder(job.dir))
            if (job.remind) {
                const made = plume.addTask({ title: job.remind.title, due: job.remind.start, notes: OrnisMail.t("fileTaskNote", { f: job.atts.map(a => a.name).join(", "), s: short_(job.dir) }),
                                             links: job.link.mid ? [{ url: plume.mailLink(job.link.mid), title: job.link.subject }] : [] })
                if (!made) win.say(OrnisMail.t("fileNoTask"))
            }
        }, () => { win.unsay(OrnisMail.t("saving")); win.say(OrnisMail.t("fileFailed"), OrnisMail.t("retry"), () => filing.send(job, some)) })
    }
    onClosed: { turn++; waiting.stop() }

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: filing.atts.slice(0, 3)
            RowLayout {
                id: doc
                required property var modelData
                Layout.fillWidth: true
                spacing: 9
                Icon { name: /pdf/.test(doc.modelData.type) ? "pdf" : "document"; size: 18; color: theme.c.famDocs }
                Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: doc.modelData.name || OrnisMail.t("unnamed"); elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text }
                Text { textFormat: Text.PlainText; visible: !!doc.modelData.size; text: filing.size(doc.modelData.size || 0); font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
            }
        }
        Text { textFormat: Text.PlainText; visible: filing.atts.length > 3; text: plume.t.files_more.replace("%1", filing.atts.length - 3); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.topMargin: 4
        spacing: 6
        Accessible.role: Accessible.Grouping
        Accessible.name: OrnisMail.t("fileWhere")
        Skeleton { visible: filing.looking; Layout.fillWidth: true; lead: false; rows: 2; rowHeight: 46 }
        Repeater {
            model: filing.folders
            AbstractButton {
                id: place
                required property var modelData
                objectName: "filePlace"
                checked: filing.dir === modelData.path
                Layout.fillWidth: true
                implicitHeight: modelData.why === "chosen" ? 44 : 56
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: filing.short_(modelData.path)
                Accessible.checked: checked
                onClicked: filing.dir = modelData.path
                background: Rectangle { radius: 10; color: place.checked ? theme.c.tint : place.hovered ? theme.c.hover : "transparent"; border.width: place.visualFocus ? 2 : 1; border.color: place.visualFocus ? theme.c.saffron : place.checked ? theme.c.accentLine : theme.c.line }
                contentItem: RowLayout {
                    spacing: 10
                    Rectangle {
                        Layout.leftMargin: 10
                        implicitWidth: 18; implicitHeight: 18; radius: 9
                        color: theme.c.field
                        border.width: place.checked ? 5 : 1; border.color: place.checked ? theme.c.action : theme.c.faint
                    }
                    Icon { name: "folder"; size: 18; color: theme.c.famDocs }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.rightMargin: 10
                        spacing: 0
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: filing.short_(place.modelData.path); elide: Text.ElideLeft; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text }
                        Text {
                            textFormat: Text.PlainText
                            visible: place.modelData.why !== "chosen"
                            Layout.fillWidth: true
                            text: place.modelData.why === "kept" ? OrnisMail.t("fileKept", { n: filing.from.label }) : OrnisMail.t("fileLike", { f: place.modelData.name })
                            elide: Text.ElideMiddle
                            font.family: "Schibsted Grotesk"; font.pixelSize: 13
                            color: theme.c.muted
                        }
                    }
                }
            }
        }
        Text { textFormat: Text.PlainText; visible: !filing.looking && !filing.folders.length; Layout.fillWidth: true; text: OrnisMail.t("fileUnknown"); wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.muted }
        OButton { objectName: "fileOther"; iconName: "folder"; text: OrnisMail.t(filing.folders.length ? "fileOther" : "fileChoose"); onClicked: browser.choose(filing.dir) }
    }
    OSwitch {
        id: remind
        objectName: "fileRemind"
        visible: !!filing.due
        Layout.fillWidth: true
        text: filing.due ? OrnisMail.t("fileRemind", { s: filing.due.title, d: OrnisMail.dateText(filing.due.start) }) : ""
    }
    DriveFolder { id: browser; onChosen: path => filing.chosen(path) }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { kind: "quiet"; text: OrnisMail.t("cancel"); onClicked: filing.close() },
        OButton { id: here; objectName: "fileHere"; kind: "primary"; iconName: "check"; text: OrnisMail.t("fileHere"); enabled: filing.dir !== ""; onClicked: filing.save() }
    ]
}
