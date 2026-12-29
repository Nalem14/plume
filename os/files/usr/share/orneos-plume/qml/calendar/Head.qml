// The top of Agenda, the same as in the browser: what is shown and how full it is, the views, the sentence that writes
// an event, and the horizon (thirteen weeks at a glance: the taller the bar, the busier the day; drag to travel).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/dates.js" as D
import "words.js" as W

Rectangle {
    id: head
    readonly property var c: theme.c
    property string mode: "week"
    property date anchor: new Date()
    property var days: []                        // the days shown (iso)
    property var newCalendar
    property bool lightening: false              // Ornis is looking for room
    property alias sentence: sentence
    readonly property bool narrow: width < 760
    readonly property bool tight: width < 860
    readonly property string day: D.iso(anchor)
    signal stepped(int n)
    signal todayWanted()
    signal modeWanted(string mode)
    signal dayWanted(date day)
    signal lightenWanted()
    signal moreWanted(Item button)
    signal submitted(var fields, bool open)
    signal said(string text)
    signal drafted()

    readonly property var views: [["day", "vDay", "D"], ["week", "vWeek", "W"], ["month", "vMonth", "M"], ["year", "vYear", "Y"], ["planning", "vPlanning", "L"], ["team", "vTeam", "E"]]
    readonly property bool still: mode === "planning" || mode === "team"       // no page to turn
    readonly property string title: {
        if (mode === "day") return D.capitalize(narrow ? W.fmt(day, "ddd d MMM") : W.dl(day))
        if (mode === "month") return W.month(day) + " " + day.slice(0, 4)
        if (mode === "year") return day.slice(0, 4)
        if (mode === "planning") return W.t("toCome")
        if (mode === "team") return W.t("findTime")
        const a = days[0], z = days[days.length - 1], here = String(new Date().getFullYear())
        return a ? D.capitalize(W.days2(a, z)) + (z.slice(0, 4) !== here ? " " + z.slice(0, 4) : "") : ""
    }
    readonly property string week: agenda.web.settings.showWeekNr === false || (mode !== "day" && mode !== "week") || !days.length ? ""
                                 : W.t("weekShort", { n: D.weekNumber(W.date(mode === "day" ? day : days[Math.min(3, days.length - 1)])) })
    readonly property string sub: {
        agenda.web.rev
        if (mode === "planning") return W.t("planningSub")
        if (mode === "team") return W.t("teamSub")
        if (mode === "month") return W.t("monthSub")
        if (mode === "year") return W.n("yearFull", agenda.web.year(+day.slice(0, 4)).full)
        const h = agenda.web.head(days[0] || day, Math.max(1, days.length))
        if (!h.busy && !h.free) return W.t("allFree")
        return "<b>" + W.dur(h.busy) + "</b> " + W.t("taken") + (h.free ? ", " + W.n("freeSpans", h.free) : "")
    }
    implicitHeight: all.implicitHeight + 28
    color: c.rail

    // the grid of the site, very light
    Repeater {
        model: Math.ceil(head.width / 48)
        Rectangle { required property int index; x: index * 48; width: 1; height: head.height; color: Qt.rgba(1, 1, 1, 0.055) }
    }
    Repeater {
        model: Math.ceil(head.height / 48)
        Rectangle { required property int index; y: index * 48; height: 1; width: head.width; color: Qt.rgba(1, 1, 1, 0.055) }
    }

    component Glass: AbstractButton {
        id: glass
        property string iconName
        property string tip
        property bool on: false
        property bool boxed: text !== ""
        implicitHeight: 32
        implicitWidth: text ? glassRow.implicitWidth + 22 : 32
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text || tip
        ToolTip.visible: tip !== "" && hovered
        ToolTip.delay: 450
        ToolTip.text: tip
        background: Rectangle {
            radius: 7
            color: glass.on ? "#FFFFFF" : glass.hovered ? Qt.rgba(1, 1, 1, 0.22) : glass.boxed ? Qt.rgba(1, 1, 1, 0.12) : "transparent"
            border.width: glass.visualFocus ? 2 : glass.boxed && !glass.on ? 1 : 0
            border.color: glass.visualFocus ? head.c.saffron : Qt.rgba(1, 1, 1, 0.34)
        }
        contentItem: Item {
            Row {
                id: glassRow
                anchors.centerIn: parent
                spacing: 6
                Text {
                    textFormat: Text.PlainText
                    visible: glass.text !== ""
                    anchors.verticalCenter: parent.verticalCenter
                    text: glass.text
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: glass.on ? "#002FA7" : "#FFFFFF"
                }
                Icon { visible: glass.iconName !== ""; anchors.verticalCenter: parent.verticalCenter; name: glass.iconName; size: glass.text ? 13 : 18; color: "#FFFFFF" }
            }
        }
    }

    ColumnLayout {
        id: all
        x: head.narrow ? 14 : 22; width: parent.width - 2 * x; y: 14
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Text {
                        textFormat: Text.PlainText
                        Layout.fillWidth: true
                        Layout.maximumWidth: Math.ceil(implicitWidth) + 1
                        text: head.title
                        elide: Text.ElideRight
                        font.family: "Schibsted Grotesk"; font.pixelSize: head.narrow ? 21 : 27; font.weight: Font.ExtraBold; font.letterSpacing: -0.7
                        color: "#FFFFFF"
                        Accessible.role: Accessible.Heading
                    }
                    Text {
                        id: weekNumber
                        textFormat: Text.PlainText
                        visible: head.week !== "" && !head.tight
                        text: head.week
                        font.family: "JetBrains Mono"; font.pixelSize: 14; font.weight: Font.Medium
                        color: Qt.rgba(1, 1, 1, 0.8)
                    }
                    Item { Layout.fillWidth: true }
                }
                Text {
                    // the numbers are ours; no word of an event goes here
                    textFormat: Text.StyledText
                    Layout.fillWidth: true
                    visible: !head.narrow || plume.connection.dav.online === false
                    text: plume.connection.dav.online ? head.sub : plume.offlineLine("dav")
                    elide: Text.ElideRight
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: "#DDE4FA"
                }
            }
            Glass { visible: !head.still; iconName: "chevronLeft"; tip: W.t("prev") + " (←)"; onClicked: head.stepped(-1) }
            Glass { visible: !head.still; text: W.t("today"); tip: D.capitalize(W.dl(D.iso(new Date()))); onClicked: head.todayWanted() }
            Glass { visible: !head.still; iconName: "chevronRight"; tip: W.t("next") + " (→)"; onClicked: head.stepped(1) }
            Glass {
                id: viewButton
                visible: head.tight
                boxed: true
                text: W.t((head.views.find(v => v[0] === head.mode) || head.views[1])[1]); iconName: "chevronDown"
                onClicked: viewMenu.open()
                OMenu {
                    id: viewMenu
                    x: viewButton.width - width; y: viewButton.height + 6
                    Repeater {
                        model: head.views
                        OMenuItem {
                            required property var modelData
                            text: W.t(modelData[1]); hint: modelData[2]
                            iconName: head.mode === modelData[0] ? "check" : "calendar"
                            onTriggered: head.modeWanted(modelData[0])
                        }
                    }
                }
            }
            Rectangle {
                visible: !head.tight
                Layout.leftMargin: 8
                implicitWidth: segments.width + 6; implicitHeight: 36
                radius: 9
                color: Qt.rgba(1, 1, 1, 0.13)
                Row {
                    id: segments
                    x: 3; y: 3
                    spacing: 2
                    Repeater {
                        model: head.views
                        Glass {
                            required property var modelData
                            boxed: false
                            height: 30
                            text: W.t(modelData[1])
                            on: head.mode === modelData[0]
                            Accessible.role: Accessible.PageTab
                            onClicked: head.modeWanted(modelData[0])
                        }
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            SentenceField {
                id: sentence
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignTop
                enabled: agenda.defaultCalendar > 0
                seen: head.day
                narrow: head.narrow
                newCalendar: head.newCalendar
                onSubmitted: (fields, open) => head.submitted(fields, open)
                onSaid: text => head.said(text)
                onDraftChanged: {
                    if (draft && (head.mode === "week" || head.mode === "day") && head.days.indexOf(when.day) < 0)
                        head.dayWanted(W.date(when.day))
                    head.drafted()
                }
            }
            OButton {
                visible: mailornis.ready
                Layout.alignment: Qt.AlignTop
                kind: "secondary"; height_: 46
                iconName: "ornis"
                text: head.tight ? "" : W.t("lighten")
                enabled: !head.lightening
                Accessible.name: W.t("lighten")
                tip: W.t("lightenTip")
                onClicked: head.lightenWanted()
            }
            OButton {
                id: moreButton
                Layout.alignment: Qt.AlignTop
                kind: "secondary"; height_: 46; implicitWidth: 46
                iconName: "more"; tip: W.t("more")
                onClicked: head.moreWanted(moreButton)
            }
        }
        // ---- the horizon ----
        Item {
            id: hz
            visible: !head.still && head.mode !== "year" && agenda.web.prefs.horizon !== false
            Layout.fillWidth: true
            Layout.preferredHeight: 44
            readonly property var data_: { agenda.web.rev; return visible ? agenda.web.horizon(head.day) : ({ start: head.day, bars: [] }) }
            readonly property int count: 91
            readonly property real unit: width / count
            readonly property string first: head.mode === "month" ? head.day.slice(0, 7) + "-01" : head.days[0] || head.day
            readonly property int length: head.mode === "month" ? new Date(+head.day.slice(0, 4), +head.day.slice(5, 7), 0).getDate() : Math.max(1, head.days.length)
            readonly property int offset: W.gap(data_.start, first)
            // late in a month, its first days are before the horizon: the frame starts at the edge, as in the browser
            readonly property int from: Math.max(0, offset)
            readonly property int shown: Math.max(1, Math.min(count, offset + length) - from)
            activeFocusOnTab: true
            Accessible.role: Accessible.Slider
            Accessible.name: W.t("horizonLabel")
            Keys.onLeftPressed: head.stepped(-1)
            Keys.onRightPressed: head.stepped(1)
            // the months, over the first day of each
            Repeater {
                model: {
                    const out = []
                    for (let i = 0; i < hz.count; ++i) {
                        const d = W.plus(hz.data_.start, i)
                        if (+d.slice(8) === 1 || (i === 0 && +d.slice(8) <= 24)) out.push([i, d])
                    }
                    return out
                }
                Text {
                    required property var modelData
                    textFormat: Text.PlainText
                    x: Math.min(modelData[0] * hz.unit, hz.width - implicitWidth)
                    text: W.month(modelData[1]).toLowerCase()
                    font.capitalization: plume.lang === "fr" ? Font.MixedCase : Font.Capitalize
                    font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.Medium
                    color: "#DDE4FA"
                }
            }
            Repeater {
                model: hz.count
                Rectangle {
                    required property int index
                    readonly property string iso: W.plus(hz.data_.start, index)
                    readonly property int k: W.gap(D.iso(new Date()), iso)
                    x: index * hz.unit + 1; width: Math.max(1, hz.unit - 2)
                    height: Math.max(2, (hz.data_.bars[index] || 0) * 26)
                    y: hz.height - 2 - height
                    topLeftRadius: 1.5; topRightRadius: 1.5
                    color: k === 0 ? head.c.saffron : Qt.rgba(1, 1, 1, k < 0 ? 0.2 : W.date(iso).getDay() % 6 === 0 ? 0.24 : 0.42)
                }
            }
            Rectangle {
                id: frame
                objectName: "horizonFrame"
                property bool dragged: false
                readonly property real rest: hz.from * hz.unit - 2
                x: rest
                Behavior on x { enabled: !frame.dragged; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
                y: 14; height: hz.height - 12
                width: hz.shown * hz.unit + 4
                radius: 6
                color: Qt.rgba(1, 1, 1, 0.13)
                border.width: 2; border.color: hz.activeFocus ? head.c.saffron : "#FFFFFF"
            }
            MouseArea {
                anchors.fill: parent; anchors.topMargin: 10
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                ToolTip.visible: containsMouse && !pressed
                ToolTip.delay: 700
                ToolTip.text: W.t("horizonTip")
                function dayAt(x) { return W.plus(hz.data_.start, Math.max(0, Math.min(hz.count - 1, Math.floor(x / hz.unit)))) }
                // the calendar follows at the release: the horizon is centred on what is shown, it would run under the hand
                onPositionChanged: mouse => { if (pressed) { frame.dragged = true; frame.x = Math.max(-2, Math.min(hz.width - frame.width + 2, mouse.x - frame.width / 2)) } }
                onReleased: mouse => {
                    const at = frame.dragged ? frame.x + 2 + hz.unit / 2 : mouse.x
                    const day = dayAt(at)
                    frame.dragged = false
                    frame.x = Qt.binding(() => frame.rest)
                    head.dayWanted(W.date(day))
                }
            }
        }
    }
}
