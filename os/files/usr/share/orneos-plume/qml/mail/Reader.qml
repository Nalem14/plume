// The opened message: actions, subject, sender, what was blocked, attachments, then the body in
// Chromium without JavaScript (links open in the browser). HTML mail stays on white paper in the dark.
// A conversation shows all its messages on one page, newest first (older ones folded, a click unfolds
// them); each has its reply buttons and attachments, caught here as links to plume.invalid.
import QtCore as Std               // StandardPaths only: its Settings would hide ours
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtWebEngine
import "../components"
import "../contacts"

Rectangle {
    id: reader
    readonly property var c: theme.c
    readonly property var m: mail.current
    readonly property var loc: Qt.locale(plume.locale)
    readonly property bool thread: (m.count || 1) > 1
    // many files (pictures sent again with each reply): the first ones, the rest behind « +N autres »
    readonly property var files: m.attachments || []
    property bool allFiles
    readonly property bool narrow: width < 560          // slimmer margins
    // the buttons that fit: from the least to the most used, each leaves the bar when it is too short (in « ⋯ » then),
    // so that « ⋯ », the star and the cross are always there
    readonly property var barHidden: {
        const step = 36 + 6, drafts = m.role === "drafts", hidden = {}
        let need = 24 + 4 * step                        // margins; the bin, « ⋯ », the star, the cross
                 + (drafts ? draftWidth.advanceWidth + 60 : replyWidth.advanceWidth + 55 + ornisWidth.advanceWidth + 55 + 8 * step + 30)
        const order = drafts ? [] : [["seps", 30], ["ornisText", ornisWidth.advanceWidth + 7], ["tag", step], ["unread", step], ["move", step], ["spam", step], ["snooze", step],
                                     ["replyText", replyWidth.advanceWidth + 7], ["forward", step], ["all", step]]
        for (const [name, w] of order) {
            if (need <= width) break
            hidden[name] = true
            need -= w
        }
        return hidden
    }
    TextMetrics { id: replyWidth; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; text: plume.t.reply }
    TextMetrics { id: ornisWidth; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; text: plume.t.ornis }
    TextMetrics { id: draftWidth; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; text: plume.t.draft_continue }
    signal replyRequested(string mode, int messageId)
    signal draftRequested()
    signal replyWithText(string text)
    signal actionRequested(string role)
    signal closeRequested()
    signal snoozeRequested(var anchor)
    signal followUpRequested()                 // « Relancer »: a reply to our message, written by Ornis
    signal slotsRequested()                    // « Proposer des créneaux »: a reply with free moments of the agenda
    property int shownId: 0
    property string shownMid
    property bool summarised
    // the letter sits on a card over the page; the actions above it, quiet but one (Répondre)
    color: c.bg

    // the size of the messages (Ctrl + + − 0, Ctrl + wheel): kept from one message to the next
    readonly property int zoom: Math.max(50, Math.min(300, plume.prefs.mail_zoom || 100))
    readonly property var zooms: [50, 67, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300]
    property real turned: 0
    function zoomBy(by) {
        const near = by > 0 ? zooms.find(z => z > zoom) : zooms.slice().reverse().find(z => z < zoom)
        plume.setPref("mail_zoom", by === 0 ? 100 : near || zoom)
        zoomTimer.restart()
    }
    property string hoveredLink
    readonly property bool finding: findBar.visible
    function shutFind() { findBar.shut() }
    function openFind() {
        if (!m.messageId || !bodyLoader.item) return
        findBar.visible = true
        findField.forceActiveFocus()
        findField.selectAll()
        findBar.look(false)
    }
    function ornisRun(kind) { ornisPanel.run(kind) }
    // « Créer une tâche » / « Ajouter à l'agenda »: a dialog to check first, over the mail; the mail stays linked
    // (in the task's links, in the event's notes) and opens again from there
    function makeTask() {
        if (m.messageId) plume.addTaskFromMail(m.subject || "", m.mid || "")
    }
    function planEvent(found) {
        if (!m.messageId) return
        const sender = (m.from || {}).name || (m.from || {}).email || ""
        plume.planFromMail(Object.assign({ title: m.subject || "", start: "", end: "", allDay: false, location: "", notes: "" },
                                         found || {}, {
            mail: { mid: m.mid || "", subject: m.subject || "", from: sender,
                    text: (found ? "" : ornisPanel.messageText()), date: m.date || "" } }))
    }
    // Zero-cost local action detection on the opened message (meeting/date, request/task, invoice/summary)
    readonly property var suggestedActions: {
        if (!m.messageId || m.loading || m.role === "drafts") return []
        const subj = (m.subject || "").toLowerCase()
        const body = (m.text || m.threadText || "").slice(0, 3000).toLowerCase()
        const combined = subj + " " + body
        const out = []
        // asked when one is free: answer with moments of the agenda
        if (m.role !== "sent" && /(\bdispo|disponibilit|\bcréneau|quand (es-tu|êtes-vous|serais-tu|seriez-vous) (libre|dispo)|when (are|would) you (be )?(free|available)|your availability|\bavailable (on|next|this)|wann (hast du|haben sie) zeit|terminvorschlag)/i.test(combined))
            out.push({ id: "slots", icon: "calendar", text: plume.t.slots_pill })
        if (!m.calendar && /\b(\d{1,2}\s*[h:]\s*\d{0,2}|rendez-vous|réunion|meeting|termin|déjeuner|dîner)\b/i.test(combined))
            out.push({ id: "event", icon: "calendar", text: plume.t.ornis_find_event })
        if (/\b(merci de|pourriez-vous|peux-tu|pouvez-vous|please|could you|bitte|à faire|confirmer|envoyer)\b/i.test(combined) || combined.indexOf("?") >= 0)
            out.push({ id: "task", icon: "checklist", text: plume.t.action_create_task })
        if (/\b(facture|invoice|rechnung|devis|reçu|receipt|rib)\b/i.test(combined))
            out.push({ id: "summary", icon: "sparkle", text: plume.t.ornis_summarize })
        return out.slice(0, 3)
    }
    // what is shown (the message or the whole conversation) as a PDF, opened by the computer to print it
    function printMessage() {
        if (!m.messageId || m.loading || !bodyLoader.item)
            return
        bodyLoader.item.printToPdf(mail.printFile())
    }

    // Leaving a mailing list: what will happen is said first, then the button follows (working, done).
    component UnsubscribeButton: OButton {
        readonly property var u: reader.m.unsubscribe || {}
        visible: !!(u.https || u.mailto)
        enabled: u.state !== "working" && u.state !== "done"
        height_: 28
        kind: u.state === "done" ? "quiet" : "accent"
        iconName: u.state === "done" ? "check" : ""
        text: u.state === "working" ? plume.t.unsub_working : u.state === "done" ? plume.t.unsub_done : plume.t.unsubscribe
        onClicked: {
            const sender = (reader.m.from || {}).name || (reader.m.from || {}).email || ""
            confirm.ask(plume.t.unsub_title.replace("%1", sender),
                        u.oneClick ? plume.t.unsub_oneclick : u.mailto ? plume.t.unsub_mailto : plume.t.unsub_page,
                        [{ id: "cancel", text: plume.t.cancel }, { id: "go", text: plume.t.unsubscribe, kind: "primary" }],
                        () => mail.unsubscribe())
        }
    }

    // Text of the heading that the mouse selects. People are mailto: links: a click offers to write to them
    // or copy their address; a right click also copies the selection, or all of it.
    component Selectable: TextEdit {
        id: selectable
        readOnly: true
        selectByMouse: true
        wrapMode: Text.Wrap
        font.family: "Schibsted Grotesk"
        color: reader.c.text
        selectionColor: reader.c.accentLine
        selectedTextColor: reader.c.text
        onLinkActivated: link => textMenu.openAt(selectable, hover.point.position.x, hover.point.position.y + 8, link, false)
        HoverHandler { id: hover; cursorShape: selectable.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: (point) => textMenu.openAt(selectable, point.position.x, point.position.y,
                                                 selectable.linkAt(point.position.x, point.position.y), true)
        }
    }

    // someone of the heading, as rich text: the name, then the address (muted), the whole a link
    function esc(text) {
        return String(text || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }
    function person(a, strong, withAddress) {
        const email = a.email || "", name = (a.name || "").trim()
        const label = esc(name || email)
        return "<a href=\"mailto:" + encodeURIComponent(email).replace(/%40/g, "@") + "\" style=\"color:" + c.text + "; text-decoration:none\">"
             + (strong ? "<b>" + label + "</b>" : label)
             + (withAddress && name && name !== email ? " <span style=\"color:" + c.muted + "\">&lt;" + esc(email) + "&gt;</span>" : "")
             + "</a>"
    }
    // « À  Anne <anne@…>, Paul <paul@…> »: addresses shown while the list is short
    function peopleLine(label, list) {
        const all = list || []
        return "<span style=\"color:" + c.muted + "\">" + esc(label) + "</span>&nbsp; "
             + all.map(a => person(a, false, all.length <= 3)).join(", ")
    }
    function nameOf(email) {
        const all = [m.from || {}].concat(m.to || [], m.cc || [], m.bcc || [], m.replyTo || [])
        const found = all.find(a => (a.email || "").toLowerCase() === email.toLowerCase())
        return found && found.name && found.name !== email ? found.name : ""
    }
    // the Reply-To of the message when it is not its sender (help desks, mailing lists)
    readonly property var replyTo: (m.replyTo || []).filter(a => (a.email || "").toLowerCase() !== ((m.from || {}).email || "").toLowerCase())

    // a new message: Ornis starts over. A summary already made this session comes back as is; with the
    // option on, a long message is summarised on its own, only the first time it is read (not when a
    // message already read is opened again).
    function messageChanged() {
        // another message, or another one under the same number (the cache reuses the number of a deleted one)
        if (m.messageId !== shownId || (m.mid && shownMid && m.mid !== shownMid)) {
            shownId = m.messageId || 0
            shownMid = m.mid || ""
            summarised = false
            allFiles = false
            head.contentY = 0
            ornisPanel.reset()
            if (shownId && Qt.styleHints.reduceMotion !== true)
                arrival.restart()
        }
        if (m.mid)
            shownMid = m.mid
        if (summarised || m.loading || m.failed || m.partial || !m.messageId)
            return
        summarised = true
        if (ornisPanel.showCached("summary"))
            return
        if (ornis.autoSummary && m.wasUnseen && m.role !== "drafts" && m.role !== "sent"
                && (m.threadText || m.text || "").length > 600)
            ornisPanel.run("summary")
    }

    function size(bytes) {
        if (bytes >= 1048576) return (bytes / 1048576).toFixed(1).replace(".", plume.lang === "en" ? "." : ",") + (plume.lang === "fr" ? " Mo" : " MB")
        return Math.max(1, Math.round(bytes / 1024)) + (plume.lang === "fr" ? " Ko" : " KB")
    }
    // a link of the conversation page: https://plume.invalid/<action>?m=<id>[&i=<attachment>]
    function pageAction(url) {
        const match = String(url).match(/^https:\/\/plume\.invalid\/(\w+)\?m=(\d+)(?:&i=(\d+))?/)
        if (!match)
            return null
        return { action: match[1], id: parseInt(match[2]), index: match[3] !== undefined ? parseInt(match[3]) : -1 }
    }
    function runPageAction(a) {
        if (a.action === "attachment")
            mail.openAttachment(a.index, a.id)
        else if (a.action === "reply" || a.action === "all" || a.action === "forward")
            reader.replyRequested(a.action, a.id)
    }

    // nothing opened: an envelope tile, the invitation and how to move with the keyboard
    Column {
        anchors.centerIn: parent
        visible: !reader.m.messageId
        spacing: 0
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 72; height: 72; radius: 20
            color: reader.c.card
            border.width: 1; border.color: reader.c.line
            Rectangle {
                anchors.centerIn: parent
                width: 48; height: 48; radius: 14
                color: reader.c.tint
                Icon { anchors.centerIn: parent; name: "mail"; size: 24; color: reader.c.tintText }
            }
        }
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            topPadding: 18
            text: plume.t.pick_message
            font.family: "Schibsted Grotesk"; font.pixelSize: 18; font.weight: Font.DemiBold
            color: reader.c.text
        }
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            topPadding: 6
            text: plume.t.pick_message_hint
            font.family: "Schibsted Grotesk"; font.pixelSize: 13
            color: reader.c.muted
        }
    }

    ColumnLayout {
        anchors.fill: parent
        visible: !!reader.m.messageId
        spacing: 0

        // actions
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 56
            color: "transparent"
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: reader.narrow ? 12 : 16; anchors.rightMargin: 12
                spacing: 6
                OButton { visible: reader.m.role !== "drafts"; kind: "primary"; iconName: "reply"; text: reader.barHidden.replyText ? "" : plume.t.reply; tip: plume.t.reply + "  (R)"; onClicked: reader.replyRequested("reply", 0) }
                OButton { visible: reader.m.role !== "drafts" && !reader.barHidden.all; kind: "quiet"; iconName: "replyAll"; tip: plume.t.reply_all + "  (Maj+R)"; implicitWidth: 36; onClicked: reader.replyRequested("all", 0) }
                OButton { visible: reader.m.role !== "drafts" && !reader.barHidden.forward; kind: "quiet"; iconName: "forward"; tip: plume.t.forward + "  (F)"; implicitWidth: 36; onClicked: reader.replyRequested("forward", 0) }
                OButton { visible: reader.m.role === "drafts"; kind: "primary"; iconName: "draft"; text: plume.t.draft_continue; onClicked: reader.draftRequested() }
                OButton {
                    id: ornisButton
                    visible: reader.m.role !== "drafts"
                    kind: "accent"; iconName: "ornis"; text: reader.barHidden.ornisText ? "" : plume.t.ornis
                    tip: plume.t.ornis_on_message
                    onClicked: ornisMenu.open()
                    OMenu {
                        id: ornisMenu
                        y: ornisButton.height + 6
                        OMenuItem { text: reader.thread ? plume.t.ornis_summarize_thread : plume.t.ornis_summarize; iconName: "sparkle"; onTriggered: ornisPanel.run("summary") }
                        OMenuItem { text: plume.t.ornis_replies; iconName: "reply"; onTriggered: ornisPanel.run("replies") }
                        OMenuItem { text: plume.t.ornis_translate_msg; iconName: "arrow"; onTriggered: ornisPanel.run("translate") }
                        OMenuItem { text: plume.t.ornis_find_event; iconName: "calendar"; onTriggered: reader.planEvent(null) }
                        OMenuItem { text: plume.t.action_create_task; iconName: "checklist"; onTriggered: reader.makeTask() }
                        // the conversation beside (Ctrl+J), with this message; without the Ornis module, the one question here
                        OMenuItem { visible: suite.ornisPanel; text: plume.t.ornis_chat_message; iconName: "chat"; onTriggered: win.toggleOrnis(true) }
                        OMenuItem { visible: !suite.ornisPanel; text: plume.t.ornis_ask; iconName: "ornis"; onTriggered: ornisPanel.run("question") }
                    }
                }
                Rectangle { visible: !reader.barHidden.seps; implicitWidth: 1; implicitHeight: 22; color: reader.c.line; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                OButton { visible: reader.m.role !== "archive"; kind: "quiet"; iconName: "archive"; tip: plume.t.archive + "  (E)"; implicitWidth: 36; onClicked: reader.actionRequested("archive") }
                OButton {
                    kind: "quiet"; iconName: "trash"; implicitWidth: 36; danger: true
                    tip: (reader.m.role === "trash" ? plume.t.delete_forever : plume.t.delete) + "  (" + plume.t.key_delete + ")"
                    onClicked: reader.actionRequested("trash")
                }
                OButton {
                    visible: !reader.barHidden.spam
                    kind: "quiet"; iconName: "spam"; implicitWidth: 36; danger: reader.m.role !== "junk"
                    tip: reader.m.role === "junk" ? plume.t.not_spam : plume.t.spam_report
                    onClicked: reader.actionRequested(reader.m.role === "junk" ? "inbox" : "junk")
                }
                // as Orneos Mail in the browser, in the same order: move, tags, later, unread, then « ⋯ »
                Rectangle { visible: !reader.barHidden.seps; implicitWidth: 1; implicitHeight: 22; color: reader.c.line; Layout.leftMargin: 4; Layout.rightMargin: 4 }
                OButton {
                    id: moveButton
                    visible: !reader.barHidden.move
                    kind: "quiet"; iconName: "move"; implicitWidth: 36
                    tip: plume.t.move_to + "  (M)"
                    onClicked: moveMenu.popup(moveButton, 0, moveButton.height + 6)
                    OMenu {
                        id: moveMenu
                        heading: plume.t.move_to
                        Repeater {
                            // folders of the message's mailbox, as the « ⋯ » menu
                            model: mail.folders.filter(f => f.id > 0 && f.id !== mail.folderId && f.role !== "drafts" && f.box === (reader.m.box === undefined ? "orneos" : reader.m.box))
                            OMenuItem {
                                required property var modelData
                                text: modelData.role ? plume.t["folder_" + modelData.role] : modelData.full
                                iconName: ({ inbox: "inbox", sent: "send", archive: "archive", junk: "spam", trash: "trash" })[modelData.role] || "folder"
                                onTriggered: reader.actionRequested(String(modelData.id))
                            }
                        }
                    }
                }
                OButton {
                    id: tagButton
                    visible: !reader.barHidden.tag
                    kind: "quiet"; iconName: "tag"; implicitWidth: 36
                    tip: plume.t.tags + "  (1 – 5)"
                    onClicked: tagMenu.popup(tagButton, 0, tagButton.height + 6)
                    OMenu {
                        id: tagMenu
                        heading: plume.t.tags
                        Repeater {
                            model: 5
                            OMenuItem {
                                required property int index
                                readonly property int number: index + 1
                                text: plume.t["tag_" + number]
                                dot: reader.c["tag" + number]
                                switchable: true
                                on: Array.from(reader.m.tags || []).indexOf(number) >= 0
                                onTriggered: mail.setTag(reader.m.messageId, number, !on)
                            }
                        }
                    }
                }
                OButton {
                    id: snoozeButton
                    visible: !reader.barHidden.snooze && ["trash", "junk", "drafts"].indexOf(reader.m.role) < 0
                    kind: "quiet"; iconName: "clock"; implicitWidth: 36
                    tip: plume.t.snooze
                    onClicked: reader.snoozeRequested(snoozeButton)
                }
                OButton {
                    visible: !reader.barHidden.unread
                    kind: "quiet"; iconName: "mail"; implicitWidth: 36
                    tip: plume.t.mark_unread + "  (U)"
                    onClicked: { mail.setSeen(reader.m.messageId, false); reader.closeRequested() }
                }
                OButton {
                    id: moreButton
                    kind: "quiet"; iconName: "more"; implicitWidth: 36
                    tip: plume.t.more_actions
                    onClicked: moreMenu.openFor({ messageId: reader.m.messageId, seen: true, flagged: reader.m.flagged,
                                                  tags: reader.m.tags, box: reader.m.box, role: reader.m.role },
                                                moreButton, 0, moreButton.height + 6)
                    MessageMenu {
                        id: moreMenu
                        full: false
                        hidden: reader.barHidden
                        attachments: (reader.m.attachments || []).length
                        onActionRequested: role => reader.actionRequested(role)
                        onSnoozeRequested: leads => reader.snoozeRequested(moreButton)
                        onSeenToggled: seen => { if (!seen) reader.closeRequested() }
                        onExtraRequested: kind => {
                            if (kind === "print")
                                reader.printMessage()
                            else if (kind === "find")
                                reader.openFind()
                            else if (kind === "all" || kind === "forward")
                                reader.replyRequested(kind, 0)
                            else if (kind === "forwardAttached")
                                reader.replyRequested("forwardAttached", 0)
                            else if (kind === "source")
                                mail.showSource(reader.m.messageId)
                            else if (kind === "eml") {
                                emlDialog.selectedFile = Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation) + "/" + encodeURIComponent(mail.messageFileName(reader.m.messageId))
                                emlDialog.open()
                            } else if (kind === "attachments")
                                folderDialog.open()
                        }
                    }
                }
                Item { Layout.fillWidth: true }
                AbstractButton {
                    id: star
                    implicitWidth: 36; implicitHeight: 34
                    hoverEnabled: true
                    Accessible.name: plume.t.star
                    Accessible.checked: !!reader.m.flagged
                    ToolTip.text: (reader.m.flagged ? plume.t.unstar : plume.t.star) + "  (S)"
                    ToolTip.delay: 450
                    ToolTip.visible: hovered
                    onClicked: mail.setFlagged(reader.m.messageId, !reader.m.flagged)
                    background: Rectangle { radius: 6; color: star.hovered ? reader.c.hover : "transparent"; border.width: star.visualFocus ? 2 : 0; border.color: reader.c.saffron }
                    contentItem: Item {
                        Icon { anchors.centerIn: parent; name: "star"; size: 20; color: reader.m.flagged ? reader.c.saffron : reader.c.muted }
                    }
                }
                OButton {
                    kind: "quiet"; iconName: "close"; iconSize: 14; implicitWidth: 34
                    tip: plume.t.close_message + "  (" + plume.t.key_escape + ")"
                    onClicked: reader.closeRequested()
                }
            }
        }

        // One scroll for everything under the actions, as in a single page: the heading goes up first,
        // then the body (the size of the reader when it is long) scrolls in Chromium.
        Surface {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: reader.narrow ? 8 : 16; Layout.rightMargin: reader.narrow ? 8 : 16; Layout.bottomMargin: 16
            // the family colour fades in at the top of the letter
            Rectangle {
                z: 2
                x: 12; width: Math.min(parent.width - 24, 260); height: 3; radius: 1.5
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: reader.c.famCommunicate }
                    GradientStop { position: 1; color: Qt.alpha(reader.c.famCommunicate, 0) }
                }
            }

        Flickable {
            id: head
            readonly property int side: reader.narrow ? 20 : 32
            readonly property real maxY: Math.max(0, contentHeight - height)
            anchors.fill: parent
            contentHeight: bodyBox.y + bodyBox.height + bodyBox.gap
            interactive: false                  // a drag selects text; the wheel is handled below
            clip: true
            ScrollBar.vertical: ScrollBar {}
            // what Ornis just started is brought into view
            function showOrnis() {
                Qt.callLater(() => head.contentY = Math.max(0, Math.min(heading.y + ornisPanel.y - 12, head.maxY)))
            }

        ColumnLayout {
            id: heading
            x: head.side; y: 20
            // another message comes up a little as it appears (not when the same one changes)
            transform: Translate { id: lift }
            ParallelAnimation {
                id: arrival
                NumberAnimation { target: heading; property: "opacity"; from: 0; to: 1; duration: 200; easing.type: Easing.OutQuad }
                NumberAnimation { target: lift; property: "y"; from: 8; to: 0; duration: 260; easing.type: Easing.OutCubic }
            }
            width: head.width - 2 * head.side
            spacing: 14
            Selectable {
                Layout.fillWidth: true
                text: reader.m.subject || plume.t.subject_empty
                font.pixelSize: 24; font.weight: Font.Bold; font.letterSpacing: -0.3
            }
            // its tags (the « ⋯ » menu sets them); the cross takes one off
            Flow {
                visible: (reader.m.tags || []).length > 0
                Layout.fillWidth: true
                Layout.topMargin: -6
                spacing: 6
                Repeater {
                    model: reader.m.tags || []
                    Rectangle {
                        id: chip
                        required property int modelData
                        height: 24; radius: 12
                        width: chipRow.implicitWidth + 16
                        color: reader.c.bg
                        border.width: 1; border.color: reader.c.line
                        Row {
                            id: chipRow
                            anchors.centerIn: parent
                            spacing: 6
                            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: reader.c["tag" + chip.modelData] }
                            Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: plume.t["tag_" + chip.modelData]; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Medium; color: reader.c.text }
                            AbstractButton {
                                id: untag
                                anchors.verticalCenter: parent.verticalCenter
                                width: 16; height: 16
                                hoverEnabled: true
                                Accessible.name: plume.t.tag_remove
                                ToolTip.text: plume.t.tag_remove; ToolTip.visible: hovered; ToolTip.delay: 450
                                onClicked: mail.setTag(reader.m.messageId, chip.modelData, false)
                                background: Rectangle { radius: 8; color: untag.hovered ? reader.c.hover : "transparent" }
                                contentItem: Item { Icon { anchors.centerIn: parent; name: "close"; size: 8; color: untag.hovered ? reader.c.text : reader.c.faint } }
                            }
                        }
                    }
                }
            }
            // a conversation: who writes in it and how many messages (each sender is on the page)
            RowLayout {
                visible: reader.thread
                Layout.fillWidth: true
                Layout.topMargin: -6
                spacing: 10
                Selectable {
                    Layout.fillWidth: true
                    text: (reader.m.participants || []).join(", ") + "  ·  " + plume.t.thread_count.replace("%1", reader.m.count || 0)
                    font.pixelSize: 14
                    color: reader.c.muted
                }
                UnsubscribeButton {}
            }
            RowLayout {
                visible: !reader.thread
                Layout.fillWidth: true
                spacing: 12
                Avatar {
                    Layout.alignment: Qt.AlignTop
                    initials: (s => { const n = String(s || "?").trim(); const w = (n.includes("@") && !/\s/.test(n) ? n.split("@")[0] : n).split(/[\s._-]+/).filter(x => x); return w.length ? (w[0][0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase() : "?" })((reader.m.from || {}).name || (reader.m.from || {}).email)
                    tint: reader.m.tint || 0
                    size: 40
                }
                // who wrote it, to whom (To, Cc, and Bcc in my own copies) and where answers go when it is not the sender
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Selectable {
                        Layout.fillWidth: true
                        textFormat: TextEdit.RichText
                        text: reader.person(reader.m.from || {}, true, true)
                        font.pixelSize: 15
                    }
                    Selectable {                   // narrow: the date under the name, which keeps its line
                        visible: !!reader.m.date && reader.narrow
                        Layout.fillWidth: true
                        text: reader.m.date ? reader.dateLine(reader.m.date) : ""
                        font.family: "JetBrains Mono"; font.pixelSize: 12
                        color: reader.c.muted
                    }
                    Selectable {
                        visible: (reader.m.to || []).length > 0
                        Layout.fillWidth: true
                        textFormat: TextEdit.RichText
                        text: reader.peopleLine(plume.t.to_label, reader.m.to)
                        font.pixelSize: 14
                    }
                    Selectable {
                        visible: (reader.m.cc || []).length > 0
                        Layout.fillWidth: true
                        textFormat: TextEdit.RichText
                        text: reader.peopleLine(plume.t.cc_label, reader.m.cc)
                        font.pixelSize: 14
                    }
                    Selectable {
                        visible: (reader.m.bcc || []).length > 0
                        Layout.fillWidth: true
                        textFormat: TextEdit.RichText
                        text: reader.peopleLine(plume.t.bcc_label, reader.m.bcc)
                        font.pixelSize: 14
                    }
                    Selectable {
                        visible: reader.replyTo.length > 0
                        Layout.fillWidth: true
                        textFormat: TextEdit.RichText
                        text: reader.peopleLine(plume.t.reply_to_label, reader.replyTo)
                        font.pixelSize: 14
                    }
                }
                UnsubscribeButton { Layout.alignment: Qt.AlignTop }
                Selectable {
                    visible: !!reader.m.date && !reader.narrow
                    Layout.alignment: Qt.AlignTop
                    Layout.topMargin: 3
                    wrapMode: Text.NoWrap
                    text: reader.m.date ? reader.dateLine(reader.m.date) : ""
                    font.family: "JetBrains Mono"; font.pixelSize: 12
                    color: reader.c.muted
                }
            }

            // a message we sent with « Me rappeler sans réponse »: when; its day came: Relancer, later, done
            Rectangle {
                id: followBanner
                readonly property var info: { mail.folders; return reader.m.mid ? mail.followUp(reader.m.mid) : ({}) }
                visible: !!info.label
                Layout.fillWidth: true
                implicitHeight: followRow.implicitHeight + 16
                radius: 8
                color: info.past ? reader.c.saffronTint : reader.c.tint
                RowLayout {
                    id: followRow
                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 8
                    spacing: 8
                    Icon { name: "bell"; size: 18; color: followBanner.info.past ? reader.c.saffronInk : reader.c.accent }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: followBanner.info.past ? plume.t.follow_banner_due.replace("%1", followBanner.info.label)
                                                     : plume.t.follow_banner.replace("%1", followBanner.info.label)
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13
                        color: followBanner.info.past ? reader.c.saffronInk : reader.c.text
                    }
                    OButton { visible: !!followBanner.info.past; kind: "primary"; height_: 28; iconName: "ornis"; text: plume.t.follow_now; onClicked: reader.followUpRequested() }
                    OButton { visible: !!followBanner.info.past; kind: "quiet"; height_: 28; text: plume.t.follow_again; onClicked: mail.setFollowUp(reader.m.mid, 3) }
                    OButton { kind: "quiet"; height_: 28; text: plume.t.follow_done; onClicked: mail.setFollowUp(reader.m.mid, 0) }
                }
            }

            // a sender who may not be who they say (a mail server said so, or the name is another address)
            Rectangle {
                visible: !!reader.m.warning
                Layout.fillWidth: true
                implicitHeight: warnRow.implicitHeight + 16
                radius: 8
                color: reader.c.saffronTint
                RowLayout {
                    id: warnRow
                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                    spacing: 10
                    Icon { name: "warning"; size: 18; color: reader.c.saffronInk; Layout.alignment: Qt.AlignTop; Layout.topMargin: 1 }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: reader.m.warning ? plume.t["sender_warning_" + reader.m.warning] || "" : ""
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13
                        color: reader.c.saffronInk
                    }
                }
            }

            // an invitation (its calendar part): answer it, add it, see it in the calendar
            InvitationCard {
                Layout.fillWidth: true
                ics: reader.m.calendar || ""
            }

            // remote content blocked (trackers, mostly)
            Rectangle {
                visible: (reader.m.remote || 0) > 0 && !reader.m.imagesShown
                Layout.fillWidth: true
                implicitHeight: bar.implicitHeight + 14
                radius: 8
                color: reader.c.bg
                border.width: 1; border.color: reader.c.line
                RowLayout {
                    id: bar
                    anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 8
                    spacing: 10
                    Icon { name: "lock"; size: 16; color: reader.c.ok }
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        text: plume.t.remote_blocked.replace("%1", reader.m.remote || 0)
                        wrapMode: Text.Wrap
                        font.family: "Schibsted Grotesk"; font.pixelSize: 13
                        color: reader.c.text
                    }
                    OButton { height_: 28; text: plume.t.show_images; onClicked: mail.showImages(false) }
                    OButton { height_: 28; kind: "quiet"; text: reader.thread ? plume.t.always_thread : plume.t.always_sender; onClicked: mail.showImages(true) }
                }
            }

            // Contextual smart action pills (instant local detection, zero AI tokens until clicked)
            Flow {
                visible: reader.suggestedActions.length > 0 && ornisPanel.mode === ""
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: reader.suggestedActions
                    delegate: AbstractButton {
                        id: pill
                        required property var modelData
                        implicitWidth: pillRow.implicitWidth + 24
                        implicitHeight: 32
                        hoverEnabled: true
                        onClicked: {
                            if (modelData.id === "event") reader.planEvent(null)
                            else if (modelData.id === "summary") ornisPanel.run("summary")
                            else if (modelData.id === "task") reader.makeTask()
                            else if (modelData.id === "slots") reader.slotsRequested()
                        }
                        background: Rectangle {
                            radius: 16
                            color: pill.hovered ? reader.c.accentLine : reader.c.tint
                        }
                        contentItem: Item {
                            Row {
                                id: pillRow
                                anchors.centerIn: parent
                                spacing: 7
                                Icon { anchors.verticalCenter: parent.verticalCenter; name: pill.modelData.icon; size: 14; color: reader.c.accent }
                                Text {
                                    textFormat: Text.PlainText
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: pill.modelData.text
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: Font.DemiBold
                                    color: reader.c.accent
                                }
                            }
                        }
                    }
                }
            }

            OrnisPanel {
                id: ornisPanel
                Layout.fillWidth: true
                message: reader.m
                onReplyWith: text => reader.replyWithText(text)
                onPlanRequested: event => reader.planEvent(event)
                onModeChanged: if (mode !== "") head.showOrnis()
                onResultChanged: if (result !== null) head.showOrnis()
            }

            // attachments (in a conversation, each message shows its own on the page)
            Flow {
                visible: !reader.thread && reader.files.length > 0
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: reader.thread ? [] : reader.allFiles || reader.files.length <= 5 ? reader.files : reader.files.slice(0, 4)
                    AbstractButton {
                        id: file
                        required property var modelData
                        implicitWidth: fileRow.implicitWidth + 24
                        implicitHeight: 52
                        hoverEnabled: true
                        Accessible.name: modelData.name
                        onClicked: attachmentMenu.openFor(reader.m.messageId, modelData.index, modelData.name, file)
                        background: Rectangle { radius: 10; color: file.hovered ? reader.c.hover : reader.c.card; border.width: 1; border.color: reader.c.line }
                        contentItem: Row {
                            id: fileRow
                            spacing: 10
                            leftPadding: 10
                            Rectangle {
                                anchors.verticalCenter: parent.verticalCenter
                                width: 34; height: 34; radius: 6
                                color: file.modelData.type.indexOf("pdf") >= 0 ? reader.c.danger : file.modelData.type.indexOf("image") === 0 ? reader.c.saffron
                                     : (file.modelData.type.indexOf("sheet") >= 0 || file.modelData.type.indexOf("excel") >= 0) ? reader.c.ok : reader.c.action
                                Text {
                                    textFormat: Text.PlainText
                                    anchors.centerIn: parent
                                    text: (file.modelData.name.split(".").pop() || "").slice(0, 4).toUpperCase()
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 10; font.weight: Font.Bold
                                    color: "white"
                                }
                            }
                            Column {
                                anchors.verticalCenter: parent.verticalCenter
                                Text { textFormat: Text.PlainText; text: file.modelData.name; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: reader.c.text; width: Math.min(implicitWidth, 260); elide: Text.ElideMiddle }
                                Text { textFormat: Text.PlainText; text: reader.size(file.modelData.size); font.family: "JetBrains Mono"; font.pixelSize: 12; color: reader.c.muted }
                            }
                        }
                    }
                }
                OButton {
                    visible: !reader.thread && !reader.allFiles && reader.files.length > 5
                    kind: "quiet"; height_: 52
                    text: plume.t.files_more.replace("%1", reader.files.length - 4)
                    onClicked: reader.allFiles = true
                }
                OButton {
                    visible: !reader.thread && reader.files.length > 1
                    kind: "quiet"; height_: 52; iconName: "download"
                    text: plume.t.attachments_save_all
                    onClicked: folderDialog.open()
                }
            }
        }

        // the body (or the conversation): the room left under the heading, or the whole reader once the
        // page is longer than that (the heading then scrolls away). Chromium's size of a page is never
        // smaller than its view, so it only tells "longer"; a new page starts short again.
        Rectangle {
            id: bodyBox
            readonly property int side: reader.thread ? 12 : 20
            readonly property int gap: reader.thread ? 12 : 20
            readonly property real full: head.height - (reader.thread ? 8 : 16) - gap
            property bool tall
            x: side
            y: heading.y + heading.height + (reader.thread ? 8 : 16)
            width: head.width - 2 * side
            height: Math.max(200, tall ? full : head.height - y - gap)
            radius: 10
            color: reader.thread ? reader.c.card : (reader.m.isHtml || !theme.dark ? "#FFFFFF" : reader.c.card)
            border.width: reader.thread || (reader.m.isHtml && theme.dark) ? 0 : 1
            border.color: reader.c.hairline
            clip: true

            // The body in Chromium. PLUME_NO_WEBENGINE=1 (tests in a container, where Chromium does not
            // start) leaves it out: the rest of the reader still renders.
            Loader {
                id: bodyLoader
                anchors.fill: parent
                anchors.margins: 1
                active: !plume.noWebEngine
                sourceComponent: Component {
                WebEngineView {
                    id: web
                    backgroundColor: "transparent"
                    settings.javascriptEnabled: false
                    settings.localContentCanAccessRemoteUrls: false
                    settings.localContentCanAccessFileUrls: false
                    settings.pluginsEnabled: false
                    settings.autoLoadImages: true
                    settings.focusOnNavigationEnabled: false
                    profile: WebEngineProfile { offTheRecord: true; httpCacheType: WebEngineProfile.MemoryHttpCache }
                    property string pageFile            // a large page, loaded from its private file
                    zoomFactor: reader.zoom / 100
                    onLinkHovered: url => reader.hoveredLink = reader.pageAction(url) ? "" : String(url)
                    onFindTextFinished: result => { findBar.matches = result.numberOfMatches; findBar.at = result.activeMatch }
                    HoverHandler { id: webHover }       // where a click on someone happened, for their menu
                    onContentsSizeChanged: if (contentsSize.height > height + 2) bodyBox.tall = true
                    onPdfPrintingFinished: (path, ok) => { if (ok) mail.openFile(path) }
                    onNavigationRequested: request => {
                        const action = reader.pageAction(request.url)
                        const url = String(request.url)
                        if (action) {
                            request.reject()
                            if (request.navigationType === WebEngineNavigationRequest.LinkClickedNavigation)
                                reader.runPageAction(action)
                        } else if (request.navigationType === WebEngineNavigationRequest.LinkClickedNavigation) {
                            if (url.toLowerCase().indexOf("mailto:") === 0)
                                textMenu.openAt(web, webHover.point.position.x, webHover.point.position.y + 8, url, false)
                            else if (url.split("#")[0] !== pageFile)
                                reader.openLink(url)
                            request.reject()
                        } else if (url.indexOf("data:") !== 0 && url !== "about:blank" && (pageFile === "" || url !== pageFile)) {
                            request.reject()
                        }
                    }
                    onNewWindowRequested: request => {
                        const action = reader.pageAction(request.requestedUrl)
                        if (action) reader.runPageAction(action)
                        else if (String(request.requestedUrl).toLowerCase().indexOf("mailto:") === 0) plume.compose(String(request.requestedUrl))
                        else reader.openLink(String(request.requestedUrl))
                    }
                    onContextMenuRequested: request => {
                        request.accepted = true
                        const action = reader.pageAction(request.linkUrl || "")
                        if (action && action.action === "attachment") {
                            attachmentMenu.openAt(action.id, action.index, request.position.x, request.position.y, web)
                            return
                        }
                        const picture = request.mediaType === ContextMenuRequest.MediaTypeImage ? String(request.mediaUrl || "") : ""
                        textMenu.openAt(web, request.position.x, request.position.y, action ? "" : String(request.linkUrl || ""), true,
                                        picture, request.selectedText !== "")
                    }
                }
                }
            }
            Connections {
                target: mail
                property string shownHtml
                function onCurrentChanged() {
                    reader.messageChanged()
                    // a star, a tag or the unsubscribe button change the message, not its page: no reload
                    const page = mail.current.html || ""
                    if (bodyLoader.item && page !== shownHtml) {
                        shownHtml = page
                        reader.hoveredLink = ""
                        findBar.visible = false
                        bodyBox.tall = false
                        // past 2 MB, a data: URL shows nothing (a long thread with quotes and pictures)
                        const web = bodyLoader.item
                        web.pageFile = mail.pageUrl(page)
                        if (web.pageFile !== "")
                            web.url = web.pageFile
                        else
                            web.loadHtml(page, "about:blank")
                    }
                }
            }
            // the shape of a text while it comes, not at once: most messages are already here
            Skeleton {
                x: 24; y: 22
                width: Math.min(parent.width - 48, 560)
                tone: reader.m.isHtml && theme.dark ? "#E1E5EE" : reader.c.line
                lead: false; rows: 5; rowHeight: 48
                visible: waiting.late && !!reader.m.loading
                Accessible.role: Accessible.StaticText
                Accessible.name: plume.t.loading
            }
            Timer {
                id: waiting
                property bool late: false
                interval: 250
                running: !!reader.m.loading
                onRunningChanged: if (running) late = false
                onTriggered: late = true
            }
            // offline, or gone from the server: said, instead of waiting forever
            Column {
                anchors.centerIn: parent
                visible: !!reader.m.failed
                spacing: 12
                Text {
                    textFormat: Text.PlainText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: plume.t.load_failed
                    font.family: "Schibsted Grotesk"; font.pixelSize: 15
                    color: reader.c.muted
                }
                OButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    iconName: "refresh"; text: plume.t.retry
                    onClicked: mail.open(reader.m.messageId)
                }
            }
        }
        }

        // where a link of the page leads, before the click (as the browser says it)
        Rectangle {
            id: linkPreview
            anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 8
            width: Math.min(linkText.implicitWidth + 20, parent.width - 16); height: 26
            radius: 6
            color: theme.dark ? "#E8ECF3" : "#0F2440"
            opacity: reader.hoveredLink !== "" ? 0.96 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 90 } }
            Text {
                id: linkText
                anchors.verticalCenter: parent.verticalCenter; x: 10
                width: parent.width - 20
                textFormat: Text.PlainText
                text: reader.hoveredLink.replace(/^mailto:/i, "") || linkText.text
                elide: Text.ElideMiddle
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: theme.dark ? "#0A1424" : "#FFFFFF"
            }
        }
        // Ctrl+Maj+F: find in the message
        Rectangle {
            id: findBar
            property int matches: 0
            property int at: 0
            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 12
            width: Math.min(340, parent.width - 24); height: 46
            visible: false
            radius: 10
            color: reader.c.overlay
            border.width: 1; border.color: reader.c.overlayLine
            function look(back) {
                const web = bodyLoader.item
                if (!web) return
                if (findField.text === "") { matches = 0; web.findText(""); return }
                back ? web.findText(findField.text, WebEngineView.FindBackward) : web.findText(findField.text)
            }
            function shut() {
                visible = false
                if (bodyLoader.item) bodyLoader.item.findText("")
                reader.forceActiveFocus()
            }
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6
                spacing: 2
                OTextField {
                    id: findField
                    objectName: "findField"
                    Layout.fillWidth: true
                    implicitHeight: 34
                    clearable: false
                    font.pixelSize: 14
                    placeholderText: plume.t.find_in_message
                    onTextChanged: findBar.look(false)
                    Keys.onReturnPressed: event => findBar.look(!!(event.modifiers & Qt.ShiftModifier))
                }
                Text {
                    textFormat: Text.PlainText
                    visible: findField.text !== ""
                    Layout.leftMargin: 6; Layout.rightMargin: 2
                    text: findBar.matches ? plume.t.find_count.replace("%1", findBar.at).replace("%2", findBar.matches) : plume.t.find_none
                    font.family: "Schibsted Grotesk"; font.pixelSize: 12
                    color: reader.c.muted
                }
                OButton { kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "chevronUp"; iconSize: 14; tip: plume.t.previous; enabled: findBar.matches > 0; onClicked: findBar.look(true) }
                OButton { kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "chevronDown"; iconSize: 14; tip: plume.t.next; enabled: findBar.matches > 0; onClicked: findBar.look(false) }
                OButton { kind: "quiet"; implicitWidth: 30; height_: 30; iconName: "close"; iconSize: 12; tip: plume.t.close; onClicked: findBar.shut() }
            }
        }
        // the size, said a moment when it changes
        Rectangle {
            id: zoomSaid
            anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 16
            width: zoomText.implicitWidth + 28; height: 34; radius: 17
            color: theme.dark ? "#E8ECF3" : "#0F2440"
            opacity: zoomTimer.running ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 120 } }
            Text {
                id: zoomText
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: reader.zoom + " %"
                font.family: "JetBrains Mono"; font.pixelSize: 13
                color: theme.dark ? "#0A1424" : "#FFFFFF"
            }
            Timer { id: zoomTimer; interval: 1100 }
        }

        // The wheel: the heading goes up before the body scrolls, and comes back once the body is back at
        // its top. Over the body otherwise, Chromium scrolls the page.
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.NoButton
            onWheel: wheel => {
                if (wheel.modifiers & Qt.ControlModifier) {       // Ctrl + wheel: larger, smaller
                    reader.turned += wheel.angleDelta.y
                    if (Math.abs(reader.turned) >= 120) { reader.zoomBy(reader.turned > 0 ? 1 : -1); reader.turned = 0 }
                    return
                }
                const web = bodyLoader.item
                const at = mapToItem(bodyBox, wheel.x, wheel.y)
                const overBody = !!web && at.x >= 0 && at.y >= 0 && at.x <= bodyBox.width && at.y <= bodyBox.height
                const step = wheel.pixelDelta.y !== 0 ? wheel.pixelDelta.y : wheel.angleDelta.y / 120 * 80
                const pageAtTop = !web || web.scrollPosition.y <= 0
                if (step < 0 && head.contentY < head.maxY - 0.5 || step > 0 && !(overBody && !pageAtTop))
                    head.contentY = Math.max(0, Math.min(head.maxY, head.contentY - step))
                else
                    wheel.accepted = !overBody
            }
        }
        }
    }

    // Someone (a mailto: link of the heading or the page): write to them, copy their address. A right click
    // also copies the selection (in the heading: all of it without one), or the link under the mouse.
    // « Ajouter aux contacts »: Contacts' own editor, the name and address of the message filled in (made on the
    // first use only: Courrier rarely needs it)
    Loader { id: newContact; active: false; sourceComponent: ContactEditor { onSaved: id => { if (id) plume.toast(plume.t.contact_added) } } }
    // the year once it is not this one: « mar. 3 mars · 10:12 » of 2024 read as last spring
    function dateLine(date) {
        const d = new Date(date)
        return loc.toString(d, d.getFullYear() === new Date().getFullYear() ? "ddd d MMM · HH:mm" : "ddd d MMM yyyy · HH:mm")
    }
    // a Meet call, a message, a note or a task of Orneos opens here; the rest in the browser
    function openLink(url) {
        if (/^(https?|orneos):/i.test(url)) plume.openUrl(url)
        else Qt.openUrlExternally(url)
    }
    function addContact(name, email) {
        newContact.active = true
        newContact.item.openNew({ name: name, email: email })
    }

    OMenu {
        id: textMenu
        property var target: null
        property string address
        property string link
        property bool copying
        property string image          // the picture under the mouse (its data: URI or address)
        property bool selection: true  // in the page: something is selected
        property int known: 0          // the address's card in my address books (0: « Ajouter aux contacts »)
        readonly property bool web: !!target && target.triggerWebAction !== undefined
        heading: address !== "" ? reader.nameOf(address) || address : ""
        subheading: address !== "" && reader.nameOf(address) !== "" ? address : ""
        function openAt(item, px, py, url, copy, picture, selected) {
            url = String(url || "")
            image = String(picture || "")
            selection = selected === undefined ? true : selected
            const mailto = url.toLowerCase().indexOf("mailto:") === 0
            address = mailto ? (Array.from(mail.mailtoFields(url).to)[0] || "") : ""
            link = mailto ? "" : url
            copying = copy
            known = address !== "" ? people.idForEmail(address) : 0
            if (address === "" && !copying)
                return
            target = item
            parent = item
            x = px; y = py
            open()
        }
        OMenuItem { visible: textMenu.address !== ""; text: plume.t.write; iconName: "send"; onTriggered: plume.compose("mailto:" + textMenu.address) }
        OMenuItem { visible: textMenu.address !== ""; text: plume.t.contact_copy_email; iconName: "mail"; onTriggered: plume.copyText(textMenu.address) }
        OMenuItem { visible: textMenu.address !== "" && textMenu.known === 0; text: plume.t.add_to_contacts; iconName: "contacts"
                    onTriggered: reader.addContact(reader.nameOf(textMenu.address), textMenu.address) }
        OMenuItem { visible: textMenu.address !== ""; text: plume.t.chat_with; iconName: "chat"; onTriggered: plume.meetWith(textMenu.address, reader.nameOf(textMenu.address), false) }
        OMenuItem { visible: textMenu.address !== ""; text: plume.t.visio; iconName: "video"; onTriggered: plume.meetWith(textMenu.address, reader.nameOf(textMenu.address), true) }
        OMenuItem { visible: textMenu.image !== ""; text: plume.t.copy_image; iconName: "draft"; onTriggered: mail.copyImage(textMenu.image) }
        OMenuItem {
            visible: textMenu.image !== ""
            text: plume.t.save_image; iconName: "import"
            onTriggered: {
                imageSaveDialog.url = textMenu.image
                imageSaveDialog.selectedFile = Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation) + "/" + encodeURIComponent(mail.imageName(textMenu.image))
                imageSaveDialog.open()
            }
        }
        OMenuItem {
            visible: textMenu.copying && (textMenu.image === "" || textMenu.selection)
            text: plume.t.copy; iconName: "draft"
            onTriggered: {
                const t = textMenu.target
                if (textMenu.web)
                    t.triggerWebAction(WebEngineView.Copy)
                else
                    plume.copyText(t.selectedText !== "" ? t.selectedText : t.getText(0, t.length).replace(/\u00a0/g, " "))
            }
        }
        OMenuItem { visible: textMenu.copying && textMenu.link !== ""; text: plume.t.copy_link; iconName: "arrow"; onTriggered: plume.copyText(textMenu.link) }
    }

    // what to do with an attachment: open it, save it, or keep it in Orneos
    OMenu {
        id: attachmentMenu
        property int messageId
        property int index: -1
        property string name
        function openFor(id, at, label, anchor) {
            messageId = id; index = at; name = label
            parent = anchor
            x = 0; y = anchor.height + 6
            open()
        }
        function openAt(id, at, px, py, anchor) {
            messageId = id; index = at; name = mail.attachmentName(id, at)
            parent = anchor
            x = px; y = py
            open()
        }
        heading: name
        OMenuItem { text: plume.t.attachment_open; iconName: "arrow"; onTriggered: mail.openAttachment(attachmentMenu.index, attachmentMenu.messageId) }
        OMenuItem {
            text: plume.t.attachment_save; iconName: "import"
            onTriggered: {
                saveDialog.index = attachmentMenu.index
                saveDialog.messageId = attachmentMenu.messageId
                saveDialog.selectedFile = Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation) + "/" + encodeURIComponent(attachmentMenu.name)
                saveDialog.open()
            }
        }
        OMenuItem { text: plume.t.attachment_orneos; iconName: "cloud"; onTriggered: mail.saveToOrneos(attachmentMenu.index, attachmentMenu.messageId) }
    }

    ChoiceDialog { id: confirm }

    FileDialog {
        id: imageSaveDialog
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        property string url
        fileMode: FileDialog.SaveFile
        onAccepted: mail.saveImage(url, selectedFile.toString())
    }

    FileDialog {
        id: emlDialog
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        fileMode: FileDialog.SaveFile
        onAccepted: mail.saveMessage(reader.m.messageId, selectedFile.toString())
    }
    FolderDialog {
        id: folderDialog
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        onAccepted: mail.saveAllAttachments(reader.m.messageId, selectedFolder.toString())
    }

    FileDialog {
        id: saveDialog
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.DownloadLocation)
        property int index: -1
        property int messageId: 0
        fileMode: FileDialog.SaveFile
        onAccepted: mail.saveAttachment(index, selectedFile.toString(), messageId)
    }
}
