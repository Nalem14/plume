// What can be done to a message (or its conversation), in the order of Orneos Mail in the browser (inbox.js ›
// envMenu): answer, read or unread, Favori, tags, then archive, later, junk, delete (full menu, the list's right
// click), the reminder and the link, and move to a folder of its mailbox. The reader's « ⋯ » uses it
// without the actions it already has as buttons. With ids (lines picked in the list), on all of them.
import QtQuick
import QtQuick.Controls
import "../components"

OMenu {
    id: root
    property int messageId
    property bool seen
    property bool flagged
    property var tags: []
    property bool tagged                      // a tag on one of the lines at least
    property string box: "orneos"
    property string role
    property var sender: ({})                 // {name, email}, when it is one message
    property bool full: true
    property var hidden: ({})                 // the reader: its buttons that did not fit (Reader.barHidden), here instead
    property int attachments: 0               // the reader: « Tout enregistrer » when there are some
    signal extraRequested(string kind)        // reply, all, forward, forwardAttached; the reader's own: print, source, eml, attachments
    signal snoozeRequested(var leads)         // « Me le rappeler… »: its own small menu of moments
    property var ids: []                      // several lines: what the menu acts on
    readonly property bool many: ids.length > 1
    // the list's right click on the message opened (its text is there to quote)
    readonly property bool canReply: full && !many && role !== "drafts" && messageId > 0 && messageId === mail.current.messageId
    readonly property bool canSnooze: role !== "trash" && role !== "junk" && role !== "drafts" && role !== "outbox"
    heading: many ? plume.t.selected_many.replace("%1", ids.length) : ""
    signal actionRequested(string role)       // archive, trash, junk, inbox, or a folder id
    signal seenToggled(bool seen)
    readonly property var quick: Array.from(mailrules.quick[box] || []).filter(a => a.steps.length > 0)
    readonly property string senderEmail: String(sender.email || "").toLowerCase()
    readonly property var c: theme.c

    function openFor(info, anchor, px, py) {
        messageId = info.messageId; seen = !!info.seen; flagged = !!info.flagged
        tags = Array.from(info.tags || []); box = info.box === undefined ? "orneos" : info.box; role = info.role || ""
        ids = Array.from(info.ids || [])
        tagged = info.tagged === undefined ? tags.length > 0 : info.tagged
        sender = info.sender || ({})
        parent = anchor
        x = px; y = py
        open()
    }

    component Heading: Text {
        textFormat: Text.PlainText
        leftPadding: 10; topPadding: 10; bottomPadding: 4
        font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.6
        color: root.c.muted
    }
    component Line_: Rectangle { width: parent ? parent.width : 0; height: 1; color: root.c.hairline }

    // as in the browser, first: answer (the list's right click, on the message opened)
    OMenuItem { visible: root.canReply; text: plume.t.reply; iconName: "reply"; onTriggered: root.extraRequested("reply") }
    OMenuItem { visible: root.canReply; text: plume.t.reply_all; iconName: "replyAll"; onTriggered: root.extraRequested("all") }
    OMenuItem { visible: root.canReply; text: plume.t.forward; iconName: "forward"; onTriggered: root.extraRequested("forward") }
    OMenuItem { visible: root.canReply; text: plume.t.forward_attached; iconName: "forward"; onTriggered: root.extraRequested("forwardAttached") }
    OMenuItem { visible: !!root.hidden.all; text: plume.t.reply_all; iconName: "replyAll"; hint: "Maj+R"; onTriggered: root.extraRequested("all") }
    OMenuItem { visible: !!root.hidden.forward; text: plume.t.forward; iconName: "forward"; hint: "F"; onTriggered: root.extraRequested("forward") }
    Line_ { visible: root.canReply || !!root.hidden.forward }
    OMenuItem {
        text: root.seen ? plume.t.mark_unread : plume.t.mark_read; iconName: "mail"
        onTriggered: {
            if (root.many)
                mail.setSeenMany(root.ids, !root.seen)
            else {
                mail.setSeen(root.messageId, !root.seen)
                root.seenToggled(!root.seen)
            }
        }
    }
    OMenuItem {
        text: root.flagged ? plume.t.unstar : plume.t.star; iconName: "star"
        onTriggered: root.many ? mail.setFlaggedMany(root.ids, !root.flagged) : mail.setFlagged(root.messageId, !root.flagged)
    }
    Line_ {}
    Heading { text: plume.t.tags }
    Repeater {
        model: 5
        OMenuItem {
            required property int index
            readonly property int number: index + 1
            text: plume.t["tag_" + number]
            dot: root.c["tag" + number]
            switchable: true
            on: root.tags.indexOf(number) >= 0
            onTriggered: {
                const add = !on
                if (root.many)
                    mail.setTagMany(root.ids, number, add)
                else
                    mail.setTag(root.messageId, number, add)
                root.tags = add ? root.tags.concat([number]) : root.tags.filter(n => n !== number)
                root.tagged = root.tags.length > 0
            }
        }
    }
    OMenuItem {
        visible: root.tagged
        text: plume.t.tags_clear; iconName: "tagOff"
        onTriggered: mail.clearTags(root.many ? root.ids : [root.messageId])
    }
    Line_ {}
    // several gestures in one, made here or on the web (mailrules.py)
    Heading { visible: root.box !== "" && root.quick.length > 0; text: plume.t.quick }
    Repeater {
        model: root.role === "drafts" || root.role === "outbox" ? [] : root.quick
        OMenuItem {
            required property var modelData
            objectName: "quickAction"
            text: modelData.name; iconName: "bolt"
            onTriggered: {
                const done = mailrules.run(root.many ? root.ids : [root.messageId], root.box, modelData.id)
                if (done.unread && !done.role && !root.many)
                    root.seenToggled(false)
                if (done.role)
                    root.actionRequested(done.role)
            }
        }
    }
    OMenuItem { text: plume.t.quick_manage; iconName: "bolt"; onTriggered: plume.openSettings("rules") }
    OMenuItem {
        visible: !root.many && root.box === "orneos" && root.senderEmail !== "" && !OrnisMail.mine(root.senderEmail)
        text: plume.t.rule_create; iconName: "filter"
        onTriggered: mailrules.filterFor(root.senderEmail, root.sender.name || "")
    }
    Line_ {}
    OMenuItem { visible: root.full && root.role !== "archive"; text: plume.t.archive; iconName: "archive"; onTriggered: root.actionRequested("archive") }
    // « Me le rappeler »: put away until then, back in the inbox unread (not from the trash or the junk)
    OMenuItem {
        visible: root.canSnooze
        text: plume.t.snooze + "…"; iconName: "clock"
        onTriggered: root.snoozeRequested(root.many ? root.ids : [root.messageId])
    }
    OMenuItem {
        visible: root.full || !!root.hidden.spam
        text: root.role === "junk" ? plume.t.not_spam : plume.t.spam_report; iconName: "spam"
        onTriggered: root.actionRequested(root.role === "junk" ? "inbox" : "junk")
    }
    OMenuItem {
        visible: root.full
        text: root.role === "trash" ? plume.t.delete_forever : plume.t.delete; iconName: "trash"; danger: true
        onTriggered: root.actionRequested("trash")
    }
    Line_ {}
    // a message we sent: back in sight if nobody answers (« En attente de réponse »), 1, 3 or 7 days as in the browser
    Repeater {
        model: (root.role === "sent" || root.role === "awaiting") && !root.many ? [1, 3, 7] : []
        OMenuItem {
            required property int modelData
            text: plume.t["follow_menu_" + modelData]; iconName: "bell"
            onTriggered: mail.addFollowUp(root.messageId, modelData)
        }
    }
    // this person, never read by Ornis by itself (a whole domain: changed in the settings)
    OMenuItem {
        readonly property string at: String(root.sender.email || "").toLowerCase()
        readonly property bool out: OrnisMail.never.indexOf(at) >= 0
        visible: !root.many && at !== "" && !OrnisMail.mine(at) && OrnisMail.aidList.some(a => OrnisMail.aid(a[0])) && (out || !OrnisMail.neverRead([at]))
        text: visible ? OrnisMail.t(out ? "neverOff" : "neverPut", { n: root.sender.name || at }) : ""
        iconName: out ? "ornis" : "eyeOff"
        onTriggered: { OrnisMail.setNever(out ? OrnisMail.never.filter(x => x !== at) : OrnisMail.never.concat([at])); plume.toast(OrnisMail.t("saved")) }
    }
    OMenuItem {
        text: plume.t.link_copy; iconName: "link"
        onTriggered: mail.copyLinks(root.many ? root.ids : [root.messageId])
    }
    // the reader's « ⋯ »: the message itself
    Line_ { visible: !root.full }
    OMenuItem { visible: !root.full && root.role !== "drafts"; text: plume.t.forward_attached; iconName: "forward"; onTriggered: root.extraRequested("forwardAttached") }
    OMenuItem { visible: !root.full; text: plume.t.find_in_message; iconName: "search"; hint: "Ctrl+Maj+F"; onTriggered: root.extraRequested("find") }
    OMenuItem { visible: !root.full; text: plume.t.print_message; hint: "Ctrl+P"; iconName: "export"; onTriggered: root.extraRequested("print") }
    OMenuItem { visible: !root.full && root.attachments > 1; text: plume.t.attachments_save_all; iconName: "download"; onTriggered: root.extraRequested("attachments") }
    OMenuItem { visible: !root.full; text: plume.t.message_save; iconName: "import"; onTriggered: root.extraRequested("eml") }
    OMenuItem { visible: !root.full; text: plume.t.message_source; iconName: "code"; onTriggered: root.extraRequested("source") }
    Line_ { visible: root.box !== "" }
    Heading { visible: root.box !== ""; text: plume.t.move_to }
    Repeater {
        // folders of the same mailbox only
        model: mail.folders.filter(f => f.id > 0 && f.id !== mail.folderId && f.role !== "drafts" && f.box === root.box)
        OMenuItem {
            required property var modelData
            text: modelData.role ? plume.t["folder_" + modelData.role] : modelData.full
            iconName: ({ inbox: "inbox", sent: "send", archive: "archive", junk: "spam", trash: "trash" })[modelData.role] || "folder"
            onTriggered: root.actionRequested(String(modelData.id))
        }
    }
}
