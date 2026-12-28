// An answer with a word: yes, maybe or no, another time from my free ones, and the note that goes with it (Ornis can write it).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

ODialog {
    id: dialog
    property var occ: ({ title: "", organizer: "", eventId: 0, rid: "" })
    property string status: "ACCEPTED"
    property double other: 0                  // the time asked instead, seconds
    property bool own: true                   // the word is still the one proposed here
    property var times: []
    property int job: 0
    property string who: ""
    signal answered(var occ, string status, string note, string counter)
    width: Math.min(520, parent ? parent.width - 48 : 520)
    guard: true
    tint: theme.c.famOrganize
    title: W.t("replyTo", { n: who })

    function show(o, wanted) {
        const info = agenda.details(o.eventId, o.rid || "")
        occ = o
        who = info.organizerName || info.organizer || o.organizerName || o.organizer || ""
        status = wanted || (o.status && o.status !== "NEEDS-ACTION" ? o.status : "ACCEPTED")
        other = 0; own = true; job = 0
        area.text = ""
        const length = o.allDay ? 0 : Math.round((o.endTs - o.startTs) / 60), today = W.at(Date.now() / 1000).day, first = o.day > today ? o.day : today, out = []
        for (let i = 0; length && i < 8 && out.length < 6; i++) {
            const d = W.plus(first, i), wd = W.date(d).getDay()
            if (i && (wd === 0 || wd === 6)) continue
            for (const f of agenda.web.freeTimes(d, length, i ? 2 : 3)) out.push(W.date(d).getTime() / 1000 + f[0] * 60)
        }
        times = out.slice(0, 6)
        open()
    }
    function pick(at) {
        other = other === at ? 0 : at
        if (own || !area.text.trim()) { area.text = other ? W.t("proposeText", { w: W.when(other, true) }) : ""; own = true }
    }
    Connections {
        target: agenda.web
        function onOrnisSaid(number, answer) { if (number && number === dialog.job) { dialog.job = 0; area.text = answer.say || ""; dialog.own = false } }
        function onOrnisFailed(number, phrase) { if (number && number === dialog.job) { dialog.job = 0; failed.text = phrase } }
    }

    Segments {
        Layout.fillWidth: true; stretch: true; implicitHeight: 38
        options: [["ACCEPTED", W.t("accept")], ["TENTATIVE", W.t("maybe")], ["DECLINED", W.t("refuse")]]
        value: dialog.status
        onPicked: s => { dialog.status = s; if (s === "ACCEPTED" && dialog.other) dialog.pick(dialog.other) }
    }
    Txt { visible: free.visible; Layout.fillWidth: true; text: W.t("otherTimeQ"); font.weight: Font.Bold }
    Flow {
        id: free
        visible: dialog.status !== "ACCEPTED" && dialog.times.length > 0
        Layout.fillWidth: true
        spacing: 6
        Repeater { model: dialog.times
            Chip { required property var modelData; iconName: dialog.other === modelData ? "check" : "clock"; text: W.when(modelData, true); ink: dialog.other === modelData ? theme.c.actionText : theme.c.text; ground: dialog.other === modelData ? theme.c.action : theme.c.bg; onClicked: dialog.pick(modelData) } }
    }
    OTextArea { id: area; Layout.fillWidth: true; Layout.preferredHeight: 110; placeholderText: W.t("yourWordPh", { n: dialog.who }); Accessible.name: W.t("yourWord")
                textArea.onTextEdited: dialog.own = false }
    RowLayout {
        Layout.fillWidth: true
        OButton {
            visible: mailornis.ready
            iconName: "ornis"; enabled: dialog.job === 0
            text: W.t(dialog.job ? "thinking" : "writeForMe")
            onClicked: { failed.text = ""; dialog.job = agenda.web.reply(dialog.occ.eventId, dialog.occ.rid || "", dialog.status, dialog.other ? W.when(dialog.other, true) : "", dialog.own ? "" : area.text.trim()) }
        }
        Txt { id: failed; Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.danger }
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t("cancel"); onClicked: dialog.close() },
        OButton { kind: "primary"; text: W.t("send"); onClicked: { const o = dialog.occ, s = dialog.status, note = area.text.trim(), at = dialog.other ? W.when(dialog.other) : ""; dialog.close(); dialog.answered(o, s, note, at) } }
    ]
}
