// How I write to someone, as Ornis learnt it: read it, correct it by typing or by voice, analyse it again, forget it
// (inbox-tone.js › sheet). What I corrected is never overwritten by a new analysis. Opened from the composer and the settings.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

ODialog {
    id: sheet
    property string box: "orneos"
    property string key
    property string who
    property bool reading
    property var problem: null
    property int request: 0
    readonly property var card: key === "" ? null : OrnisMail.cards(box)[key] || null
    readonly property var names: key === "" ? [] : OrnisMail.toneNames(key, who, card)
    title: key === "*" ? OrnisMail.t("toneYours") : OrnisMail.t("toneTitle", { n: OrnisMail.rules.labelOf(who, key) || key })
    tint: theme.c.famCommunicate
    width: Math.min(600, parent ? parent.width - 48 : 600)
    function show_(box_, key_, label) { box = box_; key = key_; who = label === key_ ? "" : label; reading = false; problem = null; wish.text = ""; open(); fill() }
    onVisibleChanged: OrnisMail.correcting = visible
    onCardChanged: fill()
    onClosed: { voice.stop(); key = "" }

    function fill() { for (const f of [called, address, greeting, sign, closing, guide]) f.show_() }
    function again(wanted) {
        reading = true; problem = null
        delete OrnisMail.few[box + "|" + key]
        const about = key
        OrnisMail.learn(box, key, { wish: wanted, asked: true, label: who }, c => { if (about === key) { reading = false; wish.text = "" } },
                        e => { if (about === key) { reading = false; problem = e } })
    }
    function correct(name, value) {
        if (value === (card[name] || "") || name === "guide" && !value) { fill(); return }
        // « Bonjour Hugo, » also says what they are called: the other fields follow
        const next = OrnisMail.rules.correctTone(card, name, value, OrnisMail.about(key, who))
        mailornis.setTone(box, key, next)
        plume.toast(OrnisMail.t("saved"))
    }

    component Said: Text { textFormat: Text.PlainText; Layout.fillWidth: true; wrapMode: Text.Wrap; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: theme.c.text }
    component Field: ColumnLayout {
        id: field
        property string name
        readonly property bool named: name === "greeting" || name === "closing"
        readonly property string now: sheet.card ? (name === "name" ? OrnisMail.rules.toneNames(sheet.card, OrnisMail.about(sheet.key, sheet.who) || {}).name || "" : named ? OrnisMail.toneShown(sheet.card[name], sheet.names) : String(sheet.card[name] || "")) : ""
        function show_() { input.text = now }
        function keep() { if (sheet.card && !sheet.reading && input.text.trim() !== now) sheet.correct(name, named ? OrnisMail.toneStored(input.text.trim(), sheet.names) : input.text.trim()) }
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        spacing: 4
        Text { textFormat: Text.PlainText; text: OrnisMail.t("tone_" + field.name); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
        OTextField { id: input; objectName: "tone_" + field.name; Layout.fillWidth: true; clearable: false; maximumLength: field.name === "name" || field.name === "sign" ? 60 : 80; Accessible.name: OrnisMail.t("tone_" + field.name); onEditingFinished: field.keep() }
    }

    OrnisThinking { visible: sheet.reading; text: OrnisMail.t("toneReading") }
    OrnisProblem { Layout.fillWidth: true; problem: sheet.problem; closable: false; onRetry: sheet.again(wish.text.trim()) }

    // nothing learnt yet
    ColumnLayout {
        visible: !sheet.card && !sheet.reading
        Layout.fillWidth: true
        spacing: 12
        Said { text: { sheet.reading; return OrnisMail.few[sheet.box + "|" + sheet.key] >= 0 ? OrnisMail.t("toneFew") : OrnisMail.t("toneNoCard") } }
        OButton { kind: "primary"; iconName: "ornis"; text: OrnisMail.t("toneAnalyse"); onClicked: sheet.again("") }
    }
    ColumnLayout {
        visible: !!sheet.card && !sheet.reading
        Layout.fillWidth: true
        spacing: 14
        Said {
            color: theme.c.muted; font.pixelSize: 13
            text: sheet.card ? OrnisMail.t("toneFrom", { n: sheet.card.count || OrnisMail.rules.TONE_MIN, d: new Date(sheet.card.at * 1000).toLocaleDateString(Qt.locale(plume.locale), plume.lang === "en" ? "d MMMM" : plume.lang === "de" ? "d. MMMM" : "d MMMM") })
                  + (sheet.box !== "orneos" ? "  ·  " + plume.t.ornis_tone_here : "") : ""
        }
        ColumnLayout {
            visible: !!sheet.card && (sheet.card.traits || []).length > 0
            Layout.fillWidth: true
            spacing: 5
            Repeater {
                model: sheet.card ? sheet.card.traits || [] : []
                RowLayout {
                    required property string modelData
                    Layout.fillWidth: true
                    spacing: 8
                    Icon { name: "check"; size: 15; color: theme.c.okInk; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2 }
                    Said { text: parent.modelData }
                }
            }
        }
        GridLayout {
            Layout.fillWidth: true
            columns: sheet.width < 480 ? 1 : 2
            columnSpacing: 12; rowSpacing: 12
            uniformCellWidths: true
            Field { id: called; name: "name"; visible: sheet.key !== "*" && sheet.key.indexOf(",") < 0 }
            Field { id: address; name: "address" }
            Field { id: greeting; name: "greeting" }
            Field { id: sign; name: "sign" }
            // on its own lines, as it will be written
            ColumnLayout {
                id: closing
                readonly property string now: sheet.card ? OrnisMail.toneShown(sheet.card.closing, sheet.names) : ""
                function show_() { closingText.text = now }
                Layout.fillWidth: true
                Layout.columnSpan: parent.columns
                spacing: 4
                Text { textFormat: Text.PlainText; text: OrnisMail.t("tone_closing"); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
                OTextArea {
                    id: closingText
                    objectName: "tone_closing"
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.max(62, Math.min(110, textArea.implicitHeight))
                    Accessible.name: OrnisMail.t("tone_closing")
                    onEditingFinished: if (sheet.card && !sheet.reading && text.trim() !== closing.now) sheet.correct("closing", OrnisMail.toneStored(text.trim().slice(0, 160), sheet.names))
                }
                // « Bonne fin de journée » is not written at noon: what will be, now
                Text {
                    readonly property string at: { sheet.visible; return sheet.card ? OrnisMail.toneShown(OrnisMail.rules.closingNow(sheet.card, null), sheet.names) : "" }
                    objectName: "toneHour"
                    visible: at !== "" && at !== OrnisMail.toneShown(OrnisMail.rules.parted(sheet.card.closing, null)[0], sheet.names)
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    text: OrnisMail.t("toneHour", { c: OrnisMail.quoted(at.replace(/\n/g, " ").replace(/,$/, "")) })
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
                }
            }
        }
        ColumnLayout {
            id: guide
            readonly property string now: sheet.card ? String(sheet.card.guide || "") : ""
            function show_() { guideText.text = now }
            Layout.fillWidth: true
            spacing: 4
            Text { textFormat: Text.PlainText; text: OrnisMail.t("tone_guide"); font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted }
            OTextArea {
                id: guideText
                Layout.fillWidth: true
                Layout.preferredHeight: Math.max(84, Math.min(150, textArea.implicitHeight))
                Accessible.name: OrnisMail.t("tone_guide")
                onEditingFinished: if (sheet.card && !sheet.reading && text.trim() !== guide.now) sheet.correct("guide", text.trim())
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            Text { textFormat: Text.PlainText; text: OrnisMail.t("toneWish"); font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: theme.c.text }
            RowLayout {
                visible: !voice.mine
                Layout.fillWidth: true
                spacing: 8
                OTextField { id: wish; Layout.fillWidth: true; maximumLength: 500; placeholderText: OrnisMail.t("toneWishPh"); Accessible.name: OrnisMail.t("toneWish"); onAccepted: if (text.trim()) sheet.again(text.trim()) }
                OButton { visible: mailornis.voice.available; kind: "quiet"; implicitWidth: 34; iconName: "mic"; tip: OrnisMail.t("dictate"); onClicked: voice.listen(OrnisMail.t("toneWish"), text => { wish.text = text; wish.forceActiveFocus() }) }
                OButton { kind: "primary"; enabled: wish.text.trim() !== ""; text: OrnisMail.t("toneApply"); onClicked: sheet.again(wish.text.trim()) }
            }
            OrnisVoice { id: voice; Layout.fillWidth: true }
        }
        Said { text: OrnisMail.t("tonePrivacy"); font.pixelSize: 13; color: theme.c.muted }
    }
    footer: [
        OButton { visible: !!sheet.card && !sheet.reading; kind: "quiet"; danger: true; iconName: "trash"; text: OrnisMail.t("toneForget"); onClicked: { mailornis.forgetTone(sheet.box, sheet.key); plume.toast(OrnisMail.t("toneForgotten")); sheet.close() } },
        Item { Layout.fillWidth: true },
        OButton { visible: !!sheet.card && !sheet.reading; iconName: "refresh"; iconSize: 15; text: OrnisMail.t("toneAgain"); onClicked: sheet.again("") },
        OButton { text: OrnisMail.t("close"); onClicked: sheet.close() }
    ]
}
