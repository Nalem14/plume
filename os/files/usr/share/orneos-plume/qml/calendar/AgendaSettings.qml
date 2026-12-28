// The settings of Agenda, in Plume's settings: those of the account, the same as in the browser
// (nextcloud/apps/orneos_agenda/js/agenda-settings.js, line for line; what only a browser has is left out: notifications,
// the copy kept offline). Every choice applies at once. wanted: what is done in Agenda itself (import, weeks, trash).
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

Column {
    id: page
    readonly property var c: theme.c
    readonly property var web: agenda.web
    readonly property var own: web.prefs
    readonly property var set: web.settings
    readonly property bool small: width < 520
    signal wanted(string what)
    spacing: 10

    readonly property var writable: agenda.calendars.filter(k => !k.readonly && !k.behalf)
    readonly property var birthdays: agenda.calendars.find(k => web.uriOf(k.id) === "contact_birthdays")
    readonly property var away: { web.rev; const a = web.page("absence").list; return a && a.lastDay && a.lastDay >= D.iso(new Date()) ? a : null }
    readonly property var helpers: { web.rev; return visible ? web.page("helpers") : ({ state: "reading", list: [] }) }
    function oclock(h) { return h === 24 ? "24:00" : W.hm(h * 60) }
    function city(zone) { return zone.split("/").pop().replace(/_/g, " ") }
    readonly property string hoursText: {
        const keys = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"], d = web.hours.days || {}, on = keys.filter(k => (d[k] || []).length)
        if (!on.length) return W.t("hoursNone")
        const same = on.every(k => JSON.stringify(d[k]) === JSON.stringify(d[on[0]]))
        return (on.join() === "MO,TU,WE,TH,FR" ? W.t("weekdays") : on.map(k => W.loc().dayName((keys.indexOf(k) + 1) % 7, Locale.ShortFormat)).join(", "))
             + (same ? ", " + d[on[0]].map(s => W.span(s[0], s[1])).join(", ") : "")
    }
    Component.onCompleted: ["absence", "helpers", "profile", "hours"].forEach(k => web.page(k))

    component Box: Column {
        property string title
        default property alias rows: card.content
        width: page.width
        topPadding: 8
        spacing: 8
        Txt { text: parent.title; font.pixelSize: 13; font.weight: Font.DemiBold; font.capitalization: Font.AllUppercase; font.letterSpacing: 0.4; color: page.c.muted; Accessible.role: Accessible.Heading }
        Card { id: card; pad: 16; topPad: 2; bottomPad: 2 }
    }
    // one choice in a list: [[value, words, colour?]]
    component Pick: OComboBox {
        id: box
        property var options: []
        property var now
        signal picked(var value)
        implicitWidth: page.small ? 150 : 210
        implicitHeight: 34; font.pixelSize: 14
        model: options.map(o => ({ value: o[0], text: o[1], color: o[2] || "" }))
        currentIndex: Math.max(0, options.findIndex(o => String(o[0]) === String(now)))
        onActivated: i => { const v = options[i][0]; picked(v); currentIndex = Qt.binding(() => Math.max(0, box.options.findIndex(o => String(o[0]) === String(box.now)))) }
    }
    component PrefPick: Pick { property string key; now: page.own[key]; onPicked: v => page.web.setPref(key, v) }
    component Switch_: SetRow {
        id: line
        property string key
        property bool setting: false          // one of Calendar's own settings, else one of Agenda's
        OSwitch {
            checked: line.setting ? page.set[line.key] === true : page.own[line.key] !== false
            Accessible.name: line.label
            onToggled: line.setting ? page.web.setSetting(line.key, checked) : page.web.setPref(line.key, checked)
        }
    }
    component Go: OButton { height_: 34 }

    Txt { width: parent.width; text: W.t("settingsSub"); color: page.c.muted }

    Box {
        title: W.t("setShow")
        SetRow { ruled: false; label: W.t("openOn"); PrefPick { key: "start"; Accessible.name: W.t("openOn"); options: [["last", W.t("lastView")], ["day", W.t("vDay")], ["week", W.t("vWeek")], ["month", W.t("vMonth")], ["year", W.t("vYear")], ["planning", W.t("vPlanning")], ["team", W.t("findTime")]] } }
        Switch_ { key: "showWeekends"; setting: true; label: W.t("weekends") }
        Switch_ { key: "showWeekNr"; setting: true; label: W.t("weekNrs") }
        SetRow { label: W.t("firstDay"); PrefPick { key: "first"; Accessible.name: W.t("firstDay"); options: [1, 0, 6].map(k => [k, D.capitalize(W.loc().standaloneDayName(k))]) } }
        SetRow {
            label: W.t("dayHours"); sub: page.own.fold !== false ? W.t("nightSub") : ""
            PrefPick { key: "from"; implicitWidth: 86; Accessible.name: W.t("dayHours") + ", " + W.t("from"); options: [0, 5, 6, 7, 8, 9, 10, 11, 12].map(h => [h, page.oclock(h)]) }
            Txt { text: "–"; color: page.c.muted }
            PrefPick { key: "to"; implicitWidth: 86; Accessible.name: W.t("dayHours") + ", " + W.t("to"); options: [16, 17, 18, 19, 20, 21, 22, 23, 24].map(h => [h, page.oclock(h)]) }
        }
        Switch_ { key: "fold"; label: W.t("foldNight"); sub: W.t("foldNightSub", { a: page.oclock(page.own.to), b: page.oclock(page.own.from) }) }
        SetRow { label: W.t("hourHeight"); PrefPick { key: "height"; Accessible.name: W.t("hourHeight"); options: [["fit", W.t("hFit")], ["compact", W.t("hCompact")], ["normal", W.t("hNormal")], ["large", W.t("hLarge")]] } }
        SetRow {
            label: W.t("gridStep"); sub: W.t("gridStepSub")
            Pick { Accessible.name: W.t("gridStep"); now: page.set.slotDuration; options: [["00:05:00", 5], ["00:10:00", 10], ["00:15:00", 15], ["00:20:00", 20], ["00:30:00", 30], ["01:00:00", 60]].map(o => [o[0], W.dur(o[1])]); onPicked: v => page.web.setSetting("slotDuration", v) }
        }
        Switch_ { key: "horizon"; label: W.t("horizonShown"); sub: W.t("horizonSub") }
        Switch_ { key: "dim"; label: W.t("dimPast") }
        Switch_ { key: "eventLimit"; setting: true; label: W.t("limitMonth"); sub: W.t("limitMonthSub") }
        Switch_ { key: "showDeclined"; setting: true; label: W.t("showDeclined") }
        SetRow {
            label: W.t("secondZone"); sub: W.t("secondZoneSub")
            Go { iconName: "globe"; iconSize: 15; text: page.own.zone2 ? page.city(page.own.zone2) : W.t("none"); Accessible.name: W.t("secondZone") + ", " + text; onClicked: zone.open()
                 ZonePick { id: zone; none: true; x: parent.width - width; y: parent.height + 6; value: page.own.zone2 || ""; onPicked: z => page.web.setPref("zone2", z) } }
        }
    }

    Box {
        title: W.t("setAlso")
        Switch_ { ruled: false; key: "showTasks"; setting: true; label: W.t("tasksShown"); sub: W.t("tasksShownSub") }
        Switch_ { visible: page.web.open; height: visible ? implicitHeight : 0; key: "cards"; label: W.t("cardsShown"); sub: W.t("cardsShownSub") }
        SetRow {
            label: W.t("birthdays"); sub: W.t("birthdaysSub")
            OSwitch { checked: !!page.birthdays; enabled: page.web.working.indexOf("birthdays") < 0; Accessible.name: W.t("birthdays"); onToggled: page.web.birthdays(checked) }
        }
    }

    Box {
        title: W.t("setNew")
        SetRow {
            ruled: false; label: W.t("calendar")
            Pick { Accessible.name: W.t("calendar"); now: page.own.defCal || ""; options: [["", W.t("lastUsed")]].concat(page.writable.map(k => [page.web.uriOf(k.id), k.name, k.color]))
                   onPicked: v => { page.web.setPref("defCal", v); if (v) page.web.setPref("lastCal", v) } }
        }
        SetRow { label: W.t("lasts"); PrefPick { key: "minutes"; Accessible.name: W.t("lasts"); options: [15, 20, 25, 30, 45, 50, 60, 90, 120].map(m => [m, W.dur(m)]) } }
        SetRow { label: W.t("breather"); sub: W.t("breatherSub"); PrefPick { key: "gap"; Accessible.name: W.t("breather"); options: [0, 5, 10, 15].map(m => [m, m ? W.dur(m) : W.t("none")]) } }
        SetRow { label: W.t("alwaysMeet"); sub: W.t("alwaysMeetSub"); OSwitch { checked: page.own.meet === true; Accessible.name: W.t("alwaysMeet"); onToggled: page.web.setPref("meet", checked) } }
        SetRow {
            label: W.t("invitesGo"); sub: W.t("invitesGoSub")
            Pick { Accessible.name: W.t("invitesGo"); now: page.web.profile.def || "personal"; options: page.writable.filter(k => !k.shared && !k.followed).map(k => [page.web.uriOf(k.id), k.name, k.color]); onPicked: v => page.web.setInviteCalendar(v) }
        }
        SetRow {
            label: W.t("myPlace"); sub: W.t("myPlaceSub")
            OTextField { objectName: "myPlace"; implicitWidth: page.small ? 150 : 250; implicitHeight: 34; text: page.own.place || ""; placeholderText: W.t("myPlacePh"); maximumLength: 200; Accessible.name: W.t("myPlace"); onEditingFinished: page.web.setPref("place", text.trim()) }
        }
        SetRow {
            label: W.t("filesFolder")
            OTextField { id: folder; implicitWidth: page.small ? 150 : 250; implicitHeight: 34; text: page.set.attachmentsFolder || "/Calendar"; placeholderText: "/Agenda"; Accessible.name: W.t("filesFolder")
                         onEditingFinished: { const v = "/" + text.trim().replace(/^\/+|\/+$/g, ""); if (v !== "/") page.web.setSetting("attachmentsFolder", v); text = Qt.binding(() => page.set.attachmentsFolder || "/Calendar") } }
        }
        SetRow { label: W.t("typicalWeek"); sub: W.t("typicalWeekSub"); Go { text: W.t("open"); onClicked: page.wanted("weeks") } }
    }

    Box {
        title: W.t("reminders")
        component Usual: Pick {
            property bool day
            readonly property string key: day ? "defaultReminderFullDay" : "defaultReminderPartDay"
            readonly property var kept: page.set[key]
            readonly property bool off: kept === "none" || kept === "" || kept === undefined || isNaN(+kept)
            now: off ? "none" : String(Math.round(+kept / 60))
            options: {
                const l = (day ? [540, -420, -900, -2340, -9540] : [0, -5, -10, -15, -30, -60, -120, -1440]).slice()
                if (!off && l.indexOf(+now) < 0) l.push(+now)
                return [["none", W.t("none")]].concat(l.map(m => [String(m), D.capitalize(W.alarmText(String(-m), day))]))
            }
            onPicked: v => page.web.setSetting(key, v === "none" ? "none" : String(+v * 60))
        }
        SetRow { ruled: false; label: W.t("reminderPart"); Usual { Accessible.name: W.t("reminderPart") } }
        SetRow { label: W.t("reminderDay"); Usual { day: true; Accessible.name: W.t("reminderDay") } }
        Switch_ { key: "leave"; label: W.t("leaveOnTime"); sub: W.t("leaveOnTimeSub") }
        SetRow { visible: page.own.leave !== false; height: visible ? implicitHeight : 0; label: W.t("leaveBefore"); PrefPick { key: "leaveMinutes"; Accessible.name: W.t("leaveBefore"); options: [5, 10, 15, 20, 30].map(m => [m, W.dur(m)]) } }
    }

    Box {
        title: W.t("setAway")
        SetRow { ruled: false; label: W.t("myHours"); sub: page.hoursText; Go { objectName: "hoursButton"; text: W.t("change"); onClicked: hours.show() } }
        SetRow { label: W.t("awayTitle"); sub: page.away ? W.days2(page.away.firstDay, page.away.lastDay) : W.t("awayNone"); Go { objectName: "awayButton"; text: W.t(page.away ? "change" : "setIt"); onClicked: absence.show(page.away) } }
    }

    Box {
        visible: mailornis.ready
        title: "Ornis"
        Switch_ { ruled: false; key: "suggest"; label: W.t("ornisCalm"); sub: W.t("ornisCalmSub") }
        Txt { width: parent.width; bottomPadding: 14; font.pixelSize: 13; color: page.c.muted; text: W.t("ornisPrivate") }
    }

    Box {
        title: W.t("setWho")
        SetRow {
            ruled: false; label: W.t("helpers")
            sub: page.helpers.list.length ? page.helpers.list.slice(0, 3).map(k => k.name || k.id).join(", ") : W.t("helpersSub0")
            Go { objectName: "helpersButton"; text: W.t("manage"); onClicked: helpersDialog.show() }
        }
        Repeater {
            model: page.web.profile.owners || []
            SetRow {
                id: owner
                required property var modelData
                label: W.t("iHelp", { n: modelData.name || modelData.id }); sub: W.t(modelData.write ? "canEditIt" : "canReadIt")
                Go { text: W.t("stop"); enabled: page.web.working.indexOf("leave") < 0
                     onClicked: sure.ask(W.t("leaveOwner", { n: owner.modelData.name || owner.modelData.id }), W.t("leaveOwnerText"),
                                         [{ id: "cancel", text: W.t("cancel") }, { id: "go", text: W.t("leaveIt0"), kind: "danger" }], () => page.web.leaveOwner(owner.modelData.id)) }
            }
        }
    }

    Box {
        title: W.t("setData")
        component Copy: Go {
            property string kind_
            property bool copied: false
            iconName: copied ? "check" : "copy"; iconSize: 15
            text: W.t(copied ? "davCopied" : "copy")
            onClicked: { plume.copyText(page.web.davAddress(kind_)); copied = true; back.restart() }
            Timer { id: back; interval: 2400; onTriggered: parent.copied = false }
        }
        SetRow { ruled: false; label: W.t("otherApps"); sub: W.t("otherAppsSub"); Copy { kind_: "" } }
        SetRow { label: W.t("appleApps"); sub: W.t("appleAppsSub"); Copy { kind_: "apple" } }
        SetRow { label: W.t("importTitle"); sub: W.t("importSub"); Go { iconName: "upload"; iconSize: 15; text: W.t("choose"); onClicked: page.wanted("import") } }
        SetRow { label: W.t("exportAll"); sub: exported.text || W.t("exportAllSub"); Go { iconName: "download"; iconSize: 15; text: ".ics"; Accessible.name: W.t("exportAll"); enabled: page.web.working.indexOf("exportAll") < 0; onClicked: where.open() } }
        SetRow { label: W.t("trash"); Go { text: W.t("open"); onClicked: page.wanted("trash") } }
    }
    QtObject { id: exported; property string text }
    FolderDialog { id: where; onAccepted: page.web.exportAll(String(selectedFolder)) }
    Connections { target: agenda.web; function onDone(what, data) { if (what === "exportAll") exported.text = W.n("exportedN", data.count) } }

    ChoiceDialog { id: sure }
    HoursDialog { id: hours }
    AwayDialog { id: absence }
    HelpersDialog { id: helpersDialog }
}
