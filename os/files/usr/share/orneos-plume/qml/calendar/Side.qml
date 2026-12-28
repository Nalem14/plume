// The left of Agenda, as in the browser: the search, the month, what comes next, the pages, the calendars, the trash; the
// account and its settings at the foot.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: side
    readonly property var c: theme.c
    property alias search: searchField
    property date anchor: new Date()
    property bool weekBand: true
    property string page: ""
    property bool tray: false
    property int toPlace: 0
    property date now: new Date()
    signal searched(string text)
    signal dayPicked(date day)
    signal pageWanted(string name)
    signal trayWanted()
    signal calendarWanted()
    signal newWanted()
    signal followWanted()
    signal tasksMenu(Item item)
    signal calendarMenu(var cal, Item item)
    signal opened(var occ)
    signal prepareWanted(var occ)
    signal ornisWanted()
    color: c.chrome
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: side.c.hairline }

    // what comes next, when it is near (or when it is time to leave for it)
    readonly property var next: {
        agenda.revision
        const t = now.getTime() / 1000
        return agenda.occurrences(D.iso(now), 2).filter(o => !o.allDay && o.endTs > t && !o.free && ["declined", "cancelled", "ask"].indexOf(o.look) < 0).sort((a, b) => a.startTs - b.startTs)[0] || null
    }
    readonly property int inMin: next ? Math.round((next.startTs - now.getTime() / 1000) / 60) : 9999
    readonly property bool soon: next !== null && (inMin <= 90 || (inMin < 720 && next.travel > 0 && inMin - next.travel < 45))

    component Fold: Item {
        id: fold
        property string key
        property string label
        property alias side_: extra.data
        readonly property var folded: agenda.web.prefs.folded || []       // one choice for the account, as on the web
        readonly property bool open: folded.indexOf(key) < 0
        width: parent ? parent.width : 0; height: 34
        AbstractButton {
            id: foldButton
            anchors { left: parent.left; right: extra.left; bottom: parent.bottom }
            height: 28
            Accessible.name: fold.label
            Accessible.role: Accessible.Button
            onClicked: agenda.web.setPref("folded", fold.open ? fold.folded.concat([fold.key]) : fold.folded.filter(x => x !== fold.key))
            background: Rectangle { radius: 6; color: "transparent"; border.width: foldButton.visualFocus ? 2 : 0; border.color: side.c.saffron }
            contentItem: Row {
                spacing: 4; leftPadding: 6
                Txt { anchors.verticalCenter: parent.verticalCenter; text: fold.label; font.pixelSize: 13; font.weight: Font.Bold; color: side.c.muted; wrapMode: Text.NoWrap }
                Icon { anchors.verticalCenter: parent.verticalCenter; name: fold.open ? "chevronDown" : "chevronRight"; size: 12; color: side.c.muted }
            }
        }
        Row { id: extra; anchors { right: parent.right; bottom: parent.bottom } }
    }
    component Go: AbstractButton {
        id: go
        property string name
        property string iconName
        property int count: 0
        property bool hot: false
        property bool on: side.page === name
        width: parent ? parent.width : 0; height: 36
        hoverEnabled: true
        Accessible.name: text + (count ? ", " + count : "")
        onClicked: side.pageWanted(name)
        background: Rectangle { radius: 8; color: go.on ? side.c.tint : go.hovered ? side.c.hover : "transparent"; border.width: go.visualFocus ? 2 : 0; border.color: side.c.saffron }
        contentItem: RowLayout {
            spacing: 10
            Icon { Layout.leftMargin: 8; name: go.iconName; size: 17; color: go.on ? side.c.tintText : side.c.muted }
            Txt { Layout.fillWidth: true; text: go.text; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: go.on ? Font.DemiBold : Font.Medium; color: go.on ? side.c.tintText : side.c.text }
            Rectangle {
                visible: go.count > 0
                Layout.rightMargin: 6
                implicitWidth: Math.max(20, word.implicitWidth + 10); implicitHeight: 20; radius: 10
                color: go.hot ? side.c.saffron : "transparent"
                Text { id: word; textFormat: Text.PlainText; anchors.centerIn: parent; text: go.count; font.family: "JetBrains Mono"; font.pixelSize: 12; color: go.hot ? side.c.saffronText : side.c.muted }
            }
        }
    }
    component Tick: Rectangle {
        property bool on
        property color tone
        implicitWidth: 16; implicitHeight: 16; radius: 4
        color: on ? tone : "transparent"
        border.width: 1.5; border.color: tone
        Icon { anchors.centerIn: parent; visible: parent.on; name: "check"; size: 12; color: theme.dark ? "#0A1424" : "white" }
    }
    component Cal: AbstractButton {
        id: cal
        property var info
        readonly property var web: { agenda.web.rev; return agenda.web.calendar(info.id) }
        width: parent ? parent.width : 0; height: 34
        hoverEnabled: true
        opacity: info.enabled ? 1 : 0.72
        Accessible.name: info.name
        Accessible.role: Accessible.CheckBox
        Accessible.checked: info.enabled
        onClicked: agenda.setEnabled(info.id, !info.enabled)
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: side.calendarMenu(cal.info, cal) }
        background: Rectangle { radius: 6; color: cal.hovered ? side.c.hover : "transparent"; border.width: cal.visualFocus ? 2 : 0; border.color: side.c.saffron }
        contentItem: RowLayout {
            spacing: 10
            Tick { Layout.leftMargin: 8; on: cal.info.enabled; tone: Colors.display(cal.info.color, theme.dark) }
            Txt { Layout.fillWidth: true; text: cal.info.name; wrapMode: Text.NoWrap; elide: Text.ElideRight }
            Row {
                visible: !more.visible && people_.count > 0
                Layout.rightMargin: 6
                spacing: -6
                Repeater { id: people_; model: cal.info.shared ? (cal.info.ownerName ? [{ name: cal.info.ownerName }] : []) : (cal.web.shares || []).slice(0, 3)
                    Face { required property var modelData; size: 20; name: modelData.name || modelData.id || ""; border.width: 1; border.color: side.c.chrome } }
            }
            Icon { visible: !more.visible && (cal.info.followed || !!cal.web.pub); Layout.rightMargin: 6; name: cal.info.followed ? "link" : "globe"; size: 13; color: side.c.faint }
            OButton { id: more; visible: cal.hovered || cal.visualFocus || activeFocus; kind: "quiet"; iconName: "more"; iconSize: 14; height_: 24; implicitWidth: 26; tip: W.t("optionsOf", { n: cal.info.name }); onClicked: side.calendarMenu(cal.info, this) }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12; anchors.topMargin: 14
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 6
            Txt {
                Layout.fillWidth: true
                text: W.t("app"); font.pixelSize: 18; font.weight: Font.ExtraBold; font.letterSpacing: -0.4; Accessible.role: Accessible.Heading
                TapHandler { onTapped: side.calendarWanted() }
                HoverHandler { cursorShape: Qt.PointingHandCursor }
            }
            OButton { visible: mailornis.ready; kind: "quiet"; iconName: "ornis"; implicitWidth: 34; tip: W.t("addOrnisLong"); onClicked: side.ornisWanted() }
        }
        OTextField {
            id: searchField
            Layout.fillWidth: true
            iconName: "search"
            placeholderText: plume.t.cal_search_ph
            Accessible.name: plume.t.cal_search_ph
            onTextChanged: searchTimer.restart()
            onCleared: side.searched("")
            Keys.onEscapePressed: { text = ""; side.searched(""); focus = false }
            Timer { id: searchTimer; interval: 220; onTriggered: side.searched(searchField.text) }
        }
        Flickable {
            id: flick
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentHeight: inside.implicitHeight + 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            Column {
                id: inside
                width: flick.width
                spacing: 2
                MiniMonth {
                    id: mini
                    width: parent.width
                    selected: side.anchor
                    weekBand: side.weekBand
                    firstDay: agenda.web.prefs.first
                    loads: { agenda.web.rev; const o = {}; agenda.web.loads(D.iso(first), 42).forEach(x => { o[x.day] = x.load / 540 }); return o }
                    onPicked: day => side.dayPicked(day)
                }
                Item { width: 1; height: 8 }
                Rectangle {
                    id: near
                    visible: side.soon
                    readonly property var occ: side.next || ({ title: "", start: "", color: "#002FA7", travel: 0, meet: "", location: "" })
                    readonly property color tone: Colors.display(occ.ownColor || occ.color, theme.dark)
                    readonly property int leave: side.inMin - (occ.travel || 0)
                    width: parent.width; height: nearCol.implicitHeight + 22
                    radius: 10
                    color: Colors.over(tone, theme.dark ? 0.26 : 0.12, side.c.card)
                    Column {
                        id: nearCol
                        x: 12; y: 11; width: parent.width - 24
                        spacing: 6
                        RowLayout {
                            width: parent.width
                            spacing: 6
                            Icon { name: near.occ.travel > 0 && side.inMin > 0 && !near.occ.meet ? "location" : "clock"; size: 14; color: side.c.text }
                            Txt {
                                Layout.fillWidth: true
                                font.pixelSize: 13; font.weight: Font.Bold; wrapMode: Text.NoWrap; elide: Text.ElideRight
                                text: side.inMin <= 0 ? W.t("underWay") : near.occ.travel > 0 && near.leave <= 30 ? (near.leave <= 0 ? W.t("leaveNow") : W.t("leaveIn", { n: near.leave }))
                                    : side.inMin <= 1 ? W.t("nowStarts") : W.t("inMin", { n: W.dur(side.inMin) })
                            }
                            Txt { text: near.occ.start ? W.hm(D.minutes(new Date(near.occ.start))) : ""; font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.Medium }
                        }
                        Txt { width: parent.width; text: near.occ.title || plume.t.untitled; font.weight: Font.Bold; maximumLineCount: 2; elide: Text.ElideRight
                              TapHandler { onTapped: side.opened(near.occ) } HoverHandler { cursorShape: Qt.PointingHandCursor } }
                        Row {
                            spacing: 6
                            OButton { visible: near.occ.meet !== ""; kind: "primary"; height_: 30; iconName: "video"; iconSize: 15; text: W.t("join"); onClicked: plume.openUrl(near.occ.meet) }
                            OButton { visible: near.occ.meet === "" && near.occ.location !== ""; kind: "primary"; height_: 30; iconName: "location"; iconSize: 15; text: W.t("goThere"); onClicked: plume.openUrl(W.route(near.occ.location)) }
                            OButton { visible: mailornis.ready; height_: 30; iconName: "ornis"; iconSize: 15; text: W.t("prepare"); onClicked: side.prepareWanted(near.occ) }
                        }
                    }
                }
                Item { visible: near.visible; width: 1; height: 6 }
                Go { name: "calendar"; iconName: "calendar"; text: W.t("theCalendar"); on: side.page === "" && !side.tray; onClicked: side.calendarWanted() }
                Go { name: "invites"; iconName: "inbox"; text: W.t("invites"); count: agenda.pending; hot: true }
                Go { visible: agenda.web.open; name: "polls"; iconName: "people"; text: W.t("polls"); count: agenda.web.openPolls }
                Go { visible: agenda.web.open; name: "booking"; iconName: "link"; text: W.t("bookingPages"); count: { agenda.web.rev; return agenda.web.pageCount } }
                Go { name: "tray"; iconName: "checklist"; text: W.t("toPlace"); count: side.toPlace; on: side.tray; onClicked: side.trayWanted() }

                Fold { id: mine; key: "mine"; label: W.t("myCals")
                    side_: OButton { kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 26; implicitWidth: 28; tip: W.t("addCal"); onClicked: side.newWanted() } }
                Repeater { model: mine.open ? agenda.calendars.filter(x => !x.shared && !x.followed) : []; Cal { required property var modelData; info: modelData } }
                AbstractButton {
                    id: tasksRow
                    readonly property bool on: agenda.web.settings.showTasks !== false
                    visible: mine.open
                    width: parent.width; height: 34
                    hoverEnabled: true
                    opacity: on ? 1 : 0.72
                    Accessible.name: W.t("tasksCards"); Accessible.role: Accessible.CheckBox; Accessible.checked: on
                    onClicked: agenda.web.setSetting("showTasks", !on)
                    background: Rectangle { radius: 6; color: tasksRow.hovered ? side.c.hover : "transparent"; border.width: tasksRow.visualFocus ? 2 : 0; border.color: side.c.saffron }
                    contentItem: RowLayout { spacing: 10
                        Tick { Layout.leftMargin: 8; on: tasksRow.on; tone: side.c.action }
                        Txt { Layout.fillWidth: true; text: W.t("tasksCards"); wrapMode: Text.NoWrap; elide: Text.ElideRight }
                        OButton { visible: tasksRow.hovered || tasksRow.visualFocus || activeFocus; kind: "quiet"; iconName: "more"; iconSize: 14; height_: 24; implicitWidth: 26; tip: W.t("optionsOf", { n: W.t("tasksCards") }); onClicked: side.tasksMenu(this) } }
                }
                Fold { id: given; key: "given"; visible: givenList.length > 0; readonly property var givenList: agenda.calendars.filter(x => x.shared && !x.followed && !x.behalf); label: W.t("sharedWithMe") }
                Repeater { model: given.open ? given.givenList : []; Cal { required property var modelData; info: modelData } }
                Fold { id: subs; key: "subs"; label: W.t("followed")
                    side_: OButton { kind: "quiet"; iconName: "plus"; iconSize: 14; height_: 26; implicitWidth: 28; tip: W.t("followCal"); onClicked: side.followWanted() } }
                Repeater { model: subs.open ? agenda.calendars.filter(x => x.followed) : []; Cal { required property var modelData; info: modelData } }
                // those who let me look after their agenda: ticked, their calendars show
                Fold { id: behalf; key: "as"; visible: owners.length > 0; label: W.t("onBehalf"); readonly property var owners: { agenda.web.rev; return agenda.web.profile.owners || [] } }
                Repeater {
                    model: behalf.open ? behalf.owners : []
                    Column {
                        id: owner
                        required property var modelData
                        readonly property var cals: agenda.calendars.filter(x => x.behalf === modelData.id)
                        readonly property bool on: cals.some(x => x.enabled)
                        width: parent ? parent.width : 0
                        spacing: 2
                        AbstractButton {
                            id: boss
                            width: parent.width; height: 40
                            hoverEnabled: true
                            opacity: owner.on ? 1 : 0.72
                            Accessible.name: owner.modelData.name; Accessible.role: Accessible.CheckBox; Accessible.checked: owner.on
                            onClicked: {
                                if (!owner.cals.length) { plume.toast(W.t("noCalThere")); return }
                                const on = !owner.on
                                owner.cals.forEach(x => agenda.setEnabled(x.id, on))
                            }
                            background: Rectangle { radius: 6; color: boss.hovered ? side.c.hover : "transparent"; border.width: boss.visualFocus ? 2 : 0; border.color: side.c.saffron }
                            contentItem: RowLayout {
                                spacing: 10
                                Face { Layout.leftMargin: 6; size: 24; name: owner.modelData.name; email: owner.modelData.email || "" }
                                Txt { Layout.fillWidth: true; text: owner.modelData.name; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.weight: owner.on ? Font.DemiBold : Font.Medium }
                                Icon { Layout.rightMargin: 6; name: owner.modelData.write ? "draft" : "eye"; size: 13; color: side.c.faint; ToolTip.visible: boss.hovered; ToolTip.delay: 600; ToolTip.text: W.t(owner.modelData.write ? "editor" : "reader") }
                            }
                        }
                        Repeater { model: owner.on ? owner.cals : []; Cal { required property var modelData; info: modelData } }
                    }
                }
                Item { width: 1; height: 8 }
                Go { name: "trash"; iconName: "trash"; text: W.t("trash") }
            }
        }
        AccountBar {
            Layout.fillWidth: true
            Layout.leftMargin: -4; Layout.rightMargin: -4; Layout.bottomMargin: -6
            name: plume.profile.name || ""
            email: plume.profile.email || ""
            initials: plume.profile.initials || ""
            onSettingsRequested: plume.openSettings("calendar")
            OMenuItem { text: plume.t.account_manage; iconName: "user"; onTriggered: plume.openAccount() }
            OMenuItem { visible: !signin.canSignOut; height: visible ? implicitHeight : 0; text: plume.t.reconnect; iconName: "refresh"; onTriggered: plume.openConnect() }
            OMenuItem { visible: signin.canSignOut; height: visible ? implicitHeight : 0; text: plume.t.sign_out; iconName: "lock"; onTriggered: plume.openSettings("") }
        }
    }
}
