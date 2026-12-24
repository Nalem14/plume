// Someone at a glance (as nextcloud/apps/inbox/js/inbox-person.js): a click on their name opens their card, made of what
// Plume has here, without any AI: the next meeting with them, what is still open on either side, their latest documents,
// the last messages, the tone used with them, and what can be done with an address. A part with nothing to say is not there.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "../components"
import "../contacts"

Popup {
    id: card
    objectName: "personCard"
    readonly property var c: theme.c
    readonly property var around: mailornis.around
    property var who: ({ label: "", email: "" })
    property string box: "orneos"
    property var face: ({ initials: "?", tint: 0 })
    property bool self
    property int contact: 0
    property var meet: null
    property var open_: []
    property var docs: []
    property bool looking
    property var mails: []
    readonly property string toneKey: OrnisMail.rules.toneKey([who.email])
    readonly property var tone: opened && OrnisMail.aid("tone") ? OrnisMail.cards(box)[toneKey] || null : null
    property point at
    property int request: 0
    signal writeRequested(string email)
    signal searchRequested(string email)
    signal contactRequested(string name, string email, int id)
    signal messageRequested(var message)
    signal lineRequested(var line)
    signal answerRequested(var line)
    signal followRequested(var line)
    signal fileRequested(var doc)
    signal toneRequested(string box, string key, string label)
    signal prepareRequested(var event, var people)

    // item: what was clicked; px, py: where in it
    function show(person, box_, item, px, py) {
        const email = String(person.email || "").trim()
        if (!email) return
        OrnisMail.cancel(request)
        who = { label: person.label || email, email: email }
        box = box_ || "orneos"
        face = around.face(who.label, email)
        self = OrnisMail.mine(email)
        contact = people.idForEmail(email)
        meet = null; open_ = []; docs = []; mails = []; looking = false
        if (!self) {
            const now = Date.now()
            meet = OrnisMail.events().find(e => e.end > now && OrnisMail.rules.meets(e, who)) || null
            open_ = OrnisWaiting.about(email).slice(0, 3)
            mails = OrnisMail.plain(around.exchanges(email, 3))
            const with_ = OrnisMail.plain(around.exchanges(email, 3, true)).map(m => m.id)
            if (with_.length) {
                looking = true
                request = OrnisMail.wait(around.documents(with_, 3), found => { looking = false; docs = found }, () => { looking = false })
            }
        }
        const p = item.mapToItem(Overlay.overlay, px, py)
        at = Qt.point(p.x, p.y)
        place()
        open()
        Qt.callLater(place)
    }
    // under what was clicked, whole in the window
    function place() {
        const o = Overlay.overlay
        if (!o) return
        x = Math.max(8, Math.min(at.x, o.width - width - 8))
        y = at.y + height + 14 > o.height ? Math.max(8, o.height - height - 8) : at.y + 6
    }
    function leave(run) { close(); run() }
    onHeightChanged: if (visible) place()   // not "opened": still false while it appears
    onClosed: OrnisMail.cancel(request)

    parent: Overlay.overlay
    width: Math.min(392, parent ? parent.width - 16 : 392)
    height: Math.min(implicitHeight, parent ? parent.height - 16 : implicitHeight)
    padding: 0
    focus: true
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 90 } }
    background: Item {
        RectangularShadow { anchors.fill: sheet; radius: 12; blur: 32; offset.y: 12; color: card.c.shadow }
        Rectangle { id: sheet; anchors.fill: parent; radius: 12; color: card.c.overlay; border.width: 1; border.color: card.c.overlayLine }
    }
    contentItem: ScrollView {
        id: scroll
        implicitHeight: body.implicitHeight + 28
        contentWidth: availableWidth
        contentHeight: body.implicitHeight + 28
        clip: true
        Accessible.role: Accessible.Dialog
        Accessible.name: card.who.label
        ColumnLayout {
            id: body
            x: 10; y: 14
            width: scroll.availableWidth - 20
            spacing: 14
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 8; Layout.rightMargin: 4
                spacing: 12
                Avatar { size: 44; initials: card.face.initials; tint: card.face.tint }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: card.who.label; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 17; font.weight: Font.Bold; color: card.c.text }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.maximumWidth: implicitWidth + 1; text: card.who.email; elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: card.c.muted }
                        OButton { kind: "quiet"; height_: 24; implicitWidth: 26; iconName: "copy"; iconSize: 14; tip: OrnisMail.t("copyAddress"); onClicked: plume.copyText(card.who.email) }
                        Item { Layout.fillWidth: true }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 8; Layout.rightMargin: 8
                spacing: 6
                OButton { objectName: "personWrite"; kind: "primary"; height_: 32; iconName: "edit"; iconSize: 16; text: OrnisMail.t("writeTo"); onClicked: card.leave(() => card.writeRequested(card.who.email)) }
                OButton { objectName: "personSearch"; height_: 32; iconName: "search"; iconSize: 16; text: OrnisMail.t("searchFrom"); onClicked: card.leave(() => card.searchRequested(card.who.email)) }
                Item { Layout.fillWidth: true }
                OButton { kind: "quiet"; height_: 32; implicitWidth: 32; iconName: card.contact ? "contacts" : "user"; iconSize: 17; tip: card.contact ? OrnisMail.t("personContact") : plume.t.add_to_contacts
                          onClicked: card.leave(() => card.contactRequested(card.who.label === card.who.email ? "" : card.who.label, card.who.email, card.contact)) }
                OButton { visible: !card.self; kind: "quiet"; height_: 32; implicitWidth: 32; iconName: "chat"; iconSize: 17; tip: plume.t.chat_with; onClicked: card.leave(() => plume.meetWith(card.who.email, card.who.label, false)) }
                OButton { visible: !card.self; kind: "quiet"; height_: 32; implicitWidth: 32; iconName: "video"; iconSize: 17; tip: plume.t.visio; onClicked: card.leave(() => plume.meetWith(card.who.email, card.who.label, true)) }
            }
            PersonPart {
                visible: !!card.meet
                title: OrnisMail.t("personMeet"); iconName: "calendar"
                PersonLine {
                    objectName: "personMeet"
                    text: card.meet ? OrnisMail.whenOf(card.meet) : ""
                    sub: card.meet ? [card.meet.title || OrnisMail.t("noTitle"), card.meet.place].filter(x => x).join(" · ") : ""
                    action: OrnisMail.t("prepare")
                    onOpened: { const ref = card.meet.ref; card.leave(() => plume.openItem("event", ref)) }
                    onActed: { const ev = card.meet; card.leave(() => card.prepareRequested(ev, [card.who])) }
                }
            }
            PersonPart {
                visible: card.open_.length > 0
                title: OrnisMail.t("personOpen"); iconName: "bell"
                Repeater {
                    model: card.open_
                    PersonLine {
                        required property var modelData
                        objectName: "personOpen"
                        text: OrnisMail.whole(modelData.line)
                        sub: OrnisMail.t(modelData.kind === "wait" ? "personTheirs" : modelData.kind === "know" ? "boardKnow" : "personYours")
                        action: modelData.kind === "wait" ? OrnisMail.t("boardFollow") : modelData.kind === "reply" ? OrnisMail.t("boardAnswer") : ""
                        onOpened: { const x = modelData; card.leave(() => card.lineRequested(x)) }
                        onActed: { const x = modelData; card.leave(() => x.kind === "wait" ? card.followRequested(x) : card.answerRequested(x)) }
                    }
                }
            }
            PersonPart {
                visible: card.docs.length > 0 || card.looking
                title: OrnisMail.t("personDocs"); iconName: "clip"
                Skeleton { visible: card.looking; Layout.fillWidth: true; Layout.leftMargin: 8; lead: false; rows: 1; rowHeight: 34 }
                Repeater {
                    model: card.docs
                    PersonLine {
                        required property var modelData
                        objectName: "personDoc"
                        iconName: /pdf/.test(modelData.type) ? "pdf" : "document"; iconColor: card.c.famDocs
                        text: modelData.name; when: OrnisMail.shortDate(modelData.at)
                        action: OrnisMail.t("saveToFiles"); actionIcon: "cloud"
                        onOpened: mail.openAttachment(modelData.index, modelData.id)
                        onActed: { const d = modelData; card.leave(() => card.fileRequested(d)) }
                    }
                }
            }
            PersonPart {
                visible: card.mails.length > 0
                title: OrnisMail.t("personMails"); iconName: "mail"
                Repeater {
                    model: card.mails
                    PersonLine {
                        required property var modelData
                        objectName: "personMail"
                        iconName: modelData.sent ? "send" : "inbox"; iconTip: OrnisMail.t(modelData.sent ? "personSent" : "personGot")
                        text: modelData.subject || OrnisMail.t("noSubject"); when: OrnisMail.shortDate(modelData.at)
                        onOpened: { const m = modelData; card.leave(() => card.messageRequested(m)) }
                    }
                }
            }
            PersonPart {
                visible: !card.self && OrnisMail.aid("tone")
                title: OrnisMail.t("personTone"); iconName: "edit"
                PersonLine {
                    flat: true
                    text: card.tone ? [card.tone.address ? OrnisMail.quoted(card.tone.address) : "", card.tone.length || "", OrnisMail.toneShown(card.tone.greeting, OrnisMail.toneNames(card.toneKey, card.who.label))].filter(x => x).join(" · ")
                                    : OrnisMail.t("personToneNone")
                    action: OrnisMail.t(card.tone ? "personToneSee" : "toneAnalyse")
                    onActed: { const k = card.toneKey, w = card.who.label, b = card.box; card.leave(() => card.toneRequested(b, k, w)) }
                }
            }
            Text {
                textFormat: Text.PlainText
                visible: !card.self && !card.looking && !card.meet && !card.open_.length && !card.docs.length && !card.mails.length
                Layout.fillWidth: true; Layout.leftMargin: 8
                text: OrnisMail.t("personNew")
                wrapMode: Text.Wrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: card.c.muted
            }
        }
    }
}
