// Booking pages: a public page where people take a time of mine by themselves. On the left what it offers, kept as it
// changes; on the right what they will see, with the times really left.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

PageFrame {
    id: page
    property var f: null
    property string month: D.iso(new Date()).slice(0, 7)
    property string day: ""
    property double at: 0
    property bool bad: false
    readonly property bool on: agenda.web.settings.appointments !== false
    readonly property bool saving: agenda.web.working.indexOf("page") >= 0 || later.running
    readonly property var pages: { agenda.web.rev; return visible ? agenda.web.pages() : [] }
    readonly property var cals: { agenda.revision; return agenda.calendars.filter(x => !x.followed && !x.behalf).map(x => ({ uri: agenda.web.uriOf(x.id), name: x.name, color: x.color, own: !x.shared && !x.readonly, shared: x.shared })) }
    readonly property var target: f ? cals.find(x => x.own && x.uri === f.cal) || ({ name: f.cal, color: "#002FA7" }) : ({ name: "", color: "#002FA7" })
    readonly property var shown: { agenda.web.rev; return f && visible ? agenda.web.bookMonth(f, month) : ({}) }
    signal said(string text)
    signal ask(string title, string text, string action, bool danger, var fn)
    title: W.t("bookingPages")
    sub: f && f.id && saving ? W.t("savingW") : W.t("bookSub")
    wide: true

    onVisibleChanged: if (visible) { if (!f) pick(agenda.web.pages()[0] || null) } else leave()
    function pick(p) { f = p ? Object.assign({}, p) : agenda.web.blankPage(); day = ""; at = 0; bad = false; name.text = f.name; about.text = f.description; place.text = f.location; hours.open = "" }
    function leave() { if (later.running) { later.stop(); keep() } }
    function set(key, value) { const x = {}; x[key] = value; put(x) }
    function put(x) {
        if (f && Object.keys(x).every(k => JSON.stringify(f[k]) === JSON.stringify(x[k]))) return
        f = Object.assign({}, f, x)
        at = 0
        if (f.id) later.restart()
    }
    function keep() { agenda.web.savePage(f) }
    Timer { id: later; interval: 900; onTriggered: page.keep() }
    Connections {
        target: agenda.web
        function onDone(what, value) {
            if (what === "page" && page.f && (value.new ? !page.f.id : page.f.id === value.id)) {
                page.f = Object.assign({}, page.f, { id: value.id, token: value.token, url: value.url })
                if (value.new && page.visible) { plume.copyText(value.url); page.said(W.t("pageMade")) }
            } else if (what === "removePage" && page.f && page.f.id === value.id)
                page.pick(page.pages.find(p => p.id !== value.id) || null)
        }
    }

    component Pick: OComboBox {
        id: box
        property string key
        property var options: []
        readonly property var now: page.f ? page.f[key] : 0
        width: 150; implicitWidth: 150; implicitHeight: 34; font.pixelSize: 14
        model: (options.some(o => o[0] === now) ? options : options.concat([[now, W.durLong(now || 0)]])).map(o => ({ value: o[0], text: o[1] }))
        onModelChanged: Qt.callLater(() => box.select(box.now))
        onNowChanged: Qt.callLater(() => box.select(box.now))
        onActivated: {
            const v = currentValue
            if (key === "len" && page.f.step === page.f.len) page.put({ len: v, step: v })
            else page.set(key, v)
        }
    }
    function durs(list) { return list.map(m => [m, m ? W.dur(m) : W.t("noneN")]) }
    function spans(key, list) { return list.map(x => [x[0], x[1] ? W.n(key, x[1]) : W.t("noLimit")]) }

    actions: [
        OButton {
            visible: page.on && (page.pages.length > 0 || !!(page.f && page.f.id))
            iconName: "chevronDown"; iconSize: 14
            text: page.f && page.f.id ? page.f.name : W.t("bookNew")
            onClicked: { page.leave(); pagesMenu.open() }
            OMenu {
                id: pagesMenu
                x: parent.width - width; y: parent.height + 6
                Repeater { model: page.pages; OMenuItem { required property var modelData; text: modelData.name; hint: W.dur(modelData.len); iconName: page.f && page.f.id === modelData.id ? "check" : "link"; onTriggered: page.pick(modelData) } }
                OMenuItem { text: W.t("bookNew"); iconName: "plus"; onTriggered: page.pick(null) }
                OMenuItem { visible: !!(page.f && page.f.id); height: visible ? implicitHeight : 0; text: W.t("copyAsNew"); iconName: "copy"; onTriggered: page.pick(Object.assign({}, page.f, { id: 0, token: "", url: "", name: W.t("copyOf", { n: page.f.name }) })) }
            }
        },
        OButton {
            visible: page.on && !!page.f
            kind: "primary"
            iconName: page.f && page.f.id ? "link" : ""
            enabled: !(page.f && !page.f.id && page.saving)
            text: page.f && page.f.id ? W.t("copyLink") : W.t(page.saving ? "making" : page.narrow ? "create" : "makePage")
            onClicked: {
                if (page.f.id) { plume.copyText(page.f.url); page.said(W.t("linkCopied")) }
                else if (!Object.keys(page.f.days).some(k => page.f.days[k].length)) page.said(W.t("noHours"))
                else page.keep()
            }
        }
    ]

    Nothing { visible: !page.on; title: W.t("bookOff"); text: W.t("bookOffSub") }
    GridLayout {
        visible: page.on && !!page.f
        width: parent.width
        columns: page.width < 900 ? 1 : 2
        columnSpacing: 18; rowSpacing: 14
        Column {
            Layout.fillWidth: true; Layout.preferredWidth: 560; Layout.alignment: Qt.AlignTop
            spacing: 14
            Card {
                spacing: 6
                component Name: Txt { font.pixelSize: 13; font.weight: Font.DemiBold; color: page.c.muted }
                Name { text: W.t("pageName") }
                OTextField { id: name; width: parent.width; maximumLength: 128; placeholderText: W.t("pageNamePh"); Accessible.name: W.t("pageName"); onTextEdited: page.set("name", text) }
                Name { topPadding: 8; text: W.t("pageAbout") }
                OTextArea { id: about; width: parent.width; height: 92; placeholderText: W.t("pageAboutPh"); Accessible.name: W.t("pageAbout"); onTextChanged: if (page.f && text !== page.f.description) page.set("description", text) }
                Name { topPadding: 8; text: W.t("place") }
                OTextField { id: place; width: parent.width; maximumLength: 255; placeholderText: W.t("placePh"); Accessible.name: W.t("place"); onTextEdited: page.set("location", text) }
            }
            Card {
                pad: 16
                SetRow { ruled: false; label: W.t("lengthW"); Pick { key: "len"; options: page.durs([10, 15, 20, 30, 45, 60, 90, 120, 180, 240]); Accessible.name: W.t("lengthW") } }
                SetRow { label: W.t("startEvery"); Pick { key: "step"; options: page.durs([5, 10, 15, 20, 30, 45, 60, 90, 120]); Accessible.name: W.t("startEvery") } }
                SetRow { label: W.t("meetEach"); sub: W.t("meetEachSub"); OSwitch { checked: !!(page.f && page.f.meet); Accessible.name: W.t("meetEach"); onToggled: page.set("meet", checked) } }
                SetRow { label: W.t("onProfile"); sub: W.t("onProfileSub"); OSwitch { checked: !!(page.f && page.f.pub); Accessible.name: W.t("onProfile"); onToggled: page.set("pub", checked) } }
                SetRow {
                    label: W.t("writtenIn")
                    Chip {
                        readonly property color tone: Colors.display(page.target.color, theme.dark)
                        iconName: "chevronDown"; text: page.target.name
                        ink: Colors.over(tone, 0.75, page.c.text); ground: Colors.over(tone, theme.dark ? 0.30 : 0.15, page.c.card)
                        onClicked: targetMenu.open()
                        OMenu {
                            id: targetMenu
                            x: parent.width - width; y: parent.height + 6
                            Repeater { model: page.cals.filter(x => x.own); OMenuItem { required property var modelData; dot: modelData.color; text: modelData.name; onTriggered: page.put({ cal: modelData.uri, busy: page.f.busy.indexOf(modelData.uri) < 0 ? page.f.busy.concat([modelData.uri]) : page.f.busy }) } }
                        }
                    }
                }
                SetRow {
                    label: W.t("whichBlock"); sub: W.t("whichBlockSub")
                    Chip {
                        iconName: "chevronDown"; text: W.t("nOfM", { n: page.f ? page.cals.filter(x => page.f.busy.indexOf(x.uri) >= 0).length : 0, m: page.cals.length })
                        onClicked: busyMenu.open()
                        OMenu {
                            id: busyMenu
                            x: parent.width - width; y: parent.height + 6
                            Repeater { model: page.cals; OMenuItem { required property var modelData; switchable: true; on: !!page.f && page.f.busy.indexOf(modelData.uri) >= 0; text: modelData.name; onTriggered: page.set("busy", on ? page.f.busy.filter(u => u !== modelData.uri) : page.f.busy.concat([modelData.uri])) } }
                        }
                    }
                }
            }
            Card {
                pad: 16
                spacing: 6
                RowLayout {
                    width: parent.width
                    Txt { Layout.fillWidth: true; text: W.t("openHours"); font.weight: Font.Bold }
                    OButton { kind: "quiet"; height_: 30; text: W.t("likeWork"); onClicked: page.set("days", agenda.web.blankPage().days) }
                }
                DayHours { id: hours; width: parent.width; days: page.f ? page.f.days : ({}); onEdited: days => page.set("days", days) }
                SetRow {
                    label: W.t("timeZone")
                    Chip { iconName: "globe"; text: page.f ? page.f.zone.split("/").pop().replace(/_/g, " ") : ""; onClicked: zonePick.open()
                        ZonePick { id: zonePick; x: parent.width - width; y: parent.height + 6; value: page.f ? page.f.zone : ""; onPicked: zone => page.set("zone", zone) } }
                }
            }
            Card {
                pad: 16
                SetRow { ruled: false; label: W.t("beforeRdv"); sub: W.t("beforeRdvSub"); Pick { key: "before"; options: page.durs([0, 5, 10, 15, 30, 45, 60]); Accessible.name: W.t("beforeRdv") } }
                SetRow { label: W.t("afterRdv"); Pick { key: "after"; options: page.durs([0, 5, 10, 15, 30, 45, 60]); Accessible.name: W.t("afterRdv") } }
                SetRow { label: W.t("noticeW"); sub: W.t("noticeSub"); Pick { key: "notice"; options: page.durs([0, 60, 120, 240, 720]).concat([1, 2, 3, 7].map(d => [d * 1440, W.n("daysN", d)])); Accessible.name: W.t("noticeW") } }
                SetRow { label: W.t("perDay"); Pick { key: "max"; options: [[0, W.t("noLimit")]].concat([1, 2, 3, 4, 5, 6, 8, 10, 15, 20].map(x => [x, String(x)])); Accessible.name: W.t("perDay") } }
                SetRow { label: W.t("openFor"); Pick { key: "limit"; options: page.spans("daysN", [[0, 0], [7, 7], [14, 14], [30, 30]]).concat(page.spans("monthsN", [[60, 2], [90, 3], [180, 6], [365, 12]])); Accessible.name: W.t("openFor") } }
                SetRow {
                    id: dates
                    readonly property bool set: !!page.f && (page.f.start > 0 || page.f.end > 0)
                    label: W.t("betweenDates"); sub: W.t("betweenDatesSub")
                    OSwitch {
                        checked: dates.set; Accessible.name: W.t("betweenDates")
                        onToggled: { const t0 = D.startOfDay(new Date()); page.put(checked ? { start: t0.getTime() / 1000, end: D.addDays(t0, 61).getTime() / 1000 } : { start: 0, end: 0 }) }
                    }
                }
                Row {
                    visible: dates.set
                    spacing: 8; bottomPadding: 8
                    DateField { value: page.f && page.f.start ? new Date(page.f.start * 1000) : new Date(); onValueChanged: if (dates.set && page.f.start && D.iso(value) !== D.iso(new Date(page.f.start * 1000))) { const s = D.startOfDay(value).getTime() / 1000; page.put({ start: s, end: Math.max(page.f.end, s + 86400) }) } }
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: "–" }
                    DateField { value: page.f && page.f.end ? new Date(page.f.end * 1000 - 1000) : new Date(); onValueChanged: if (dates.set && page.f.end && D.iso(value) !== D.iso(new Date(page.f.end * 1000 - 1000))) page.set("end", Math.max(D.addDays(D.startOfDay(value), 1).getTime() / 1000, page.f.start + 86400)) }
                }
            }
            Flow {
                visible: !!(page.f && page.f.id)
                width: parent.width
                spacing: 8
                OButton { iconName: "openExternal"; text: W.t("seePage"); onClicked: plume.openUrl(page.f.url) }
                OButton { visible: !!(page.f && page.f.pub); iconName: "user"; text: W.t("copyProfile"); onClicked: { plume.copyText(agenda.web.profileUrl()); page.said(W.t("linkCopied")) } }
                OButton { iconName: "mail"; text: W.t("byMail"); onClicked: plume.compose(W.mailto([], page.f.name, W.t("bookMail", { t: page.f.name, u: page.f.url }))) }
                OButton { iconName: "trash"; danger: true; text: W.t("delete"); onClicked: { const id = page.f.id; page.ask(W.t("delPageQ", { t: page.f.name }), W.t("delPageText"), W.t("delete"), true, () => { later.stop(); agenda.web.removePage(id) }) } }
            }
        }
        Column {
            Layout.fillWidth: true; Layout.preferredWidth: 460; Layout.alignment: Qt.AlignTop
            spacing: 10
            Txt { text: W.t("clientSees"); color: page.c.muted }
            Card {
                id: sees
                spacing: 14
                RowLayout {
                    width: parent.width
                    spacing: 12
                    Face { size: 42; name: plume.profile.name || ""; email: plume.profile.email || "" }
                    Column {
                        Layout.fillWidth: true
                        Txt { width: parent.width; text: page.f && page.f.name || W.t("bookNew"); font.pixelSize: 18; font.weight: Font.ExtraBold }
                        Txt { width: parent.width; color: page.c.muted; text: page.f ? [plume.profile.name || "", W.dur(page.f.len), page.f.meet ? W.t("byVideo") : page.f.location].filter(x => x).join(", ") : "" }
                    }
                }
                Txt { visible: text !== ""; width: parent.width; text: page.f ? page.f.description : "" }
                Rectangle { width: parent.width; height: 1; color: page.c.line }
                RowLayout {
                    width: parent.width
                    Txt { Layout.fillWidth: true; text: W.month(page.month + "-01") + " " + page.month.slice(0, 4); font.weight: Font.Bold }
                    OButton { kind: "quiet"; iconName: "chevronLeft"; implicitWidth: 34; tip: W.t("prevMonth"); enabled: page.month > D.iso(new Date()).slice(0, 7); onClicked: page.month = D.iso(D.addMonths(W.date(page.month + "-01"), -1)).slice(0, 7) }
                    OButton { kind: "quiet"; iconName: "chevronRight"; implicitWidth: 34; tip: W.t("nextMonth"); onClicked: page.month = D.iso(D.addMonths(W.date(page.month + "-01"), 1)).slice(0, 7) }
                }
                Grid {
                    id: cal
                    readonly property int week: agenda.web.prefs.first
                    readonly property date start: W.date(page.month + "-01")
                    readonly property int lead: (start.getDay() - week + 7) % 7
                    width: parent.width
                    columns: 7
                    Repeater { model: 7; Txt { required property int index; width: cal.width / 7; height: 24; horizontalAlignment: Text.AlignHCenter; text: W.loc().dayName((cal.week + index) % 7, Locale.NarrowFormat).toUpperCase(); font.pixelSize: 12; color: page.c.muted } }
                    Repeater {
                        model: cal.lead + new Date(cal.start.getFullYear(), cal.start.getMonth() + 1, 0).getDate()
                        AbstractButton {
                            id: cell
                            required property int index
                            readonly property string iso: index < cal.lead ? "" : page.month + "-" + String(index - cal.lead + 1).padStart(2, "0")
                            readonly property bool free: iso !== "" && !!page.shown[iso]
                            readonly property bool on: free && page.day === iso
                            width: cal.width / 7; height: 36
                            enabled: free
                            hoverEnabled: true
                            Accessible.name: iso ? W.dl(iso) : ""
                            Accessible.ignored: !iso
                            onClicked: { page.day = iso; page.at = 0 }
                            background: Rectangle { visible: cell.free; anchors.centerIn: parent; width: 32; height: 32; radius: 16; color: cell.on ? page.c.action : cell.hovered ? page.c.hover : page.c.tint; border.width: cell.visualFocus ? 2 : 0; border.color: page.c.saffron }
                            contentItem: Txt { text: cell.iso ? String(cell.index - cal.lead + 1) : ""; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.weight: cell.free ? Font.Bold : Font.Normal; color: cell.on ? page.c.actionText : cell.free ? page.c.tintText : page.c.faint }
                        }
                    }
                }
                Txt { width: parent.width; text: page.day ? D.capitalize(W.dl(page.day)) : W.t("pickDay"); font.weight: Font.Bold }
                Txt { visible: !page.day || !page.shown[page.day]; width: parent.width; color: page.c.muted; text: W.t(page.day ? "noTimeThatDay" : "pickDaySub") }
                Flow {
                    visible: !!page.shown[page.day]
                    width: parent.width
                    spacing: 6
                    Repeater { model: page.shown[page.day] || []; OButton { required property var modelData; height_: 34; kind: page.at === modelData ? "primary" : "secondary"; text: W.hm(W.at(modelData).min); onClicked: page.at = modelData } }
                }
                Column {
                    visible: page.at > 0
                    width: parent.width
                    spacing: 8
                    component Fake: Rectangle { property alias text: fakeWord.text; width: parent.width; height: 38; radius: 6; color: page.c.field; border.width: 1; border.color: page.c.line; Txt { id: fakeWord; x: 12; anchors.verticalCenter: parent.verticalCenter; color: page.c.faint } }
                    Fake { text: W.t("yourName") }
                    Fake { text: W.t("yourMail") }
                    Rectangle { width: parent.width; height: 40; radius: 8; color: page.c.action; opacity: 0.6; Txt { anchors.centerIn: parent; width: parent.width - 20; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight; wrapMode: Text.NoWrap; font.weight: Font.DemiBold; color: page.c.actionText; text: page.at ? W.t("bookAt", { w: W.t("dayAt", { d: W.dl(W.at(page.at).day), t: W.hm(W.at(page.at).min) }) }) : "" } }
                }
            }
        }
    }
}
