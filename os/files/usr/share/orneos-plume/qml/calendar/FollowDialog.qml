// A calendar followed by its link: Google, Outlook, iCloud, a club; the public holidays of a country, the school holidays, and
// those the cloud's administrator suggests.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "holidays.js" as Holidays
import "words.js" as W

ODialog {
    id: dialog
    property string tab: "link"
    property string guide: ""
    property var asked: ({})                 // followed a moment ago: the cloud's list does not say it yet
    readonly property var given: (agenda.web.settings.publicCalendars || []).filter(x => x.name && /^(https|webcal):/i.test(x.source || "")).map(x => ({ url: x.source, name: x.displayName || x.name, sub: x.description || "" }))
    readonly property int tongue: Math.max(0, ["fr", "en", "de"].indexOf(plume.lang))
    readonly property var countries: {
        const near = { fr: ["FR", "BE", "CH", "LU"], de: ["DE", "AT", "CH"], en: ["GB", "IE", "US"] }[plume.lang] || []
        const all = Holidays.LIST.map(x => ({ at: near.indexOf(x[0]), url: Holidays.BASE + x[1], name: x[2][tongue], sub: x[3].length ? x[3][tongue] : "", holiday: true }))
        return all.sort((a, b) => (a.at < 0 ? 99 : a.at) - (b.at < 0 ? 99 : b.at) || a.name.localeCompare(b.name))
    }
    readonly property var schools: plume.lang === "fr" ? ["A", "B", "C"].map(z => ({ url: Holidays.school(z), name: W.t("schoolZone", { z: z }), sub: W.t("schoolFrance") })) : []
    readonly property var rows: {
        if (tab === "given") return given
        const q = plain(find.text)
        return q ? countries.filter(x => plain(x.name).indexOf(q) >= 0).slice(0, 20) : schools.concat(countries.slice(0, 12))
    }
    readonly property bool urlOk: /^(webcals?|https?):\/\/[^\s]+\.[^\s]+/i.test(url.text.trim())
    signal said(string text)
    signal importWanted()
    signal dropWanted(int calendarId)
    width: Math.min(540, parent ? parent.width - 48 : 540)
    tint: theme.c.famOrganize
    title: W.t("followCal")
    function plain(s) { return s.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }
    function secure(u) { return u.trim().replace(/^webcals?:/i, "https:").replace(/^http:/i, "https:") }
    function show(link) { tab = "link"; guide = ""; find.text = ""; name.text = ""; url.text = link || ""; agenda.web.again("cals"); open(); (link ? name : url).forceActiveFocus() }
    function known(u) { agenda.web.rev; return agenda.web.followed[u] || asked[u] || 0 }
    function hostName(u) {
        const host = (/^https?:\/\/([^\/]+)/i.exec(u) || ["", ""])[1], file = decodeURIComponent(u.split(/[?#]/)[0].split("/").pop().replace(/\.ics$/i, ""))
        return /google/.test(host) ? "Google" : /outlook|office365|live\.com/.test(host) ? "Outlook" : /icloud/.test(host) ? "iCloud" : file || host
    }
    function put(u, label) {
        const used = agenda.calendars.map(c => c.color.toUpperCase()), x = {}
        x[u] = agenda.subscribeCalendar(u, label, W.PALETTE.find(p => used.indexOf(p) < 0) || W.PALETTE[0])
        asked = Object.assign({}, asked, x)
        said(W.t("followed1", { n: label }))
    }
    function take() {
        const u = secure(url.text)
        if (!urlOk) { problem.text = W.t("badLink"); url.forceActiveFocus(); return }
        if (known(u)) { problem.text = W.t("alreadyFollowed"); return }
        put(u, name.text.trim() || hostName(u))
        close()
    }

    Segments {
        Layout.fillWidth: true; stretch: true; implicitHeight: 38
        options: [["link", W.t("byLink")], ["hol", W.t("holidays")]].concat(dialog.given.length ? [["given", W.t("suggested")]] : [])
        value: dialog.tab
        onPicked: v => dialog.tab = v
    }
    ColumnLayout {
        visible: dialog.tab === "link"
        Layout.fillWidth: true
        spacing: 12
        OTextField { id: url; Layout.fillWidth: true; iconName: "link"; placeholderText: "https://…  webcal://…"; Accessible.name: W.t("calLink"); onTextEdited: problem.text = ""; onAccepted: dialog.take() }
        OTextField { id: name; Layout.fillWidth: true; placeholderText: W.t("nameOptional"); Accessible.name: W.t("name"); maximumLength: 100; onAccepted: dialog.take() }
        Txt { id: problem; visible: text !== ""; Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.danger }
        Txt { Layout.fillWidth: true; Layout.topMargin: 4; text: W.t("whereIsLink"); font.weight: Font.Bold }
        Flow {
            Layout.fillWidth: true
            spacing: 6
            Repeater {
                model: [["google", "Google"], ["outlook", "Outlook"], ["icloud", "iCloud"]]
                Chip {
                    required property var modelData
                    readonly property bool on: dialog.guide === modelData[0]
                    text: modelData[1]; ink: on ? theme.c.actionText : theme.c.text; ground: on ? theme.c.action : theme.c.hover
                    onClicked: dialog.guide = on ? "" : modelData[0]
                }
            }
        }
        Txt { Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.muted; text: dialog.guide ? W.t("guide_" + dialog.guide) : W.t("followTip") }
        OButton { Layout.leftMargin: -8; kind: "quiet"; height_: 30; iconName: "upload"; iconSize: 15; text: W.t("ratherImport"); onClicked: { dialog.close(); dialog.importWanted() } }
    }
    OTextField { id: find; visible: dialog.tab === "hol"; Layout.fillWidth: true; iconName: "search"; placeholderText: W.t("findCountry"); Accessible.name: placeholderText }
    ListView {
        id: list
        visible: dialog.tab !== "link"
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(360, contentHeight, dialog.parent ? dialog.parent.height - 330 : 360)
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        model: dialog.rows
        delegate: Item {
            required property var modelData
            required property int index
            width: list.width; height: 54
            readonly property int mine: dialog.known(modelData.url)
            Rectangle { visible: parent.index > 0; width: parent.width; height: 1; color: theme.c.line }
            RowLayout {
                anchors.fill: parent; anchors.rightMargin: 12
                spacing: 12
                Icon { name: "calendar"; size: 18; color: theme.c.muted }
                Column {
                    Layout.fillWidth: true
                    Txt { width: parent.width; text: modelData.name; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: Font.Medium }
                    Txt { width: parent.width; visible: text !== ""; text: modelData.sub; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 12; color: theme.c.muted }
                }
                OButton {
                    height_: 32; kind: mine ? "secondary" : "primary"; text: W.t(mine ? "unfollow" : "followIt")
                    onClicked: {
                        if (!mine) { dialog.put(modelData.url, modelData.holiday ? W.t("holidaysIn", { c: modelData.name }) : modelData.name); return }
                        const x = Object.assign({}, dialog.asked); delete x[modelData.url]; dialog.asked = x
                        dialog.dropWanted(mine)
                    }
                }
            }
        }
    }
    Txt { visible: dialog.tab === "hol"; Layout.fillWidth: true; font.pixelSize: 13; color: theme.c.muted; text: W.t("holidaysFrom") }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: W.t(dialog.tab === "link" ? "cancel" : "done"); onClicked: dialog.close() },
        OButton { visible: dialog.tab === "link"; kind: "primary"; text: W.t("followIt"); enabled: url.text.trim() !== ""; onClicked: dialog.take() }
    ]
}
