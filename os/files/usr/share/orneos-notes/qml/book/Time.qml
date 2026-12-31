// The time: the book as it is read above, the facts in the order they took place below, and a line from one to the other for each scene; what the calendar says, the ages, the
// scenes that have no date yet
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"
import "ink.js" as Ink

Item {
    id: time
    readonly property var c: theme.c
    readonly property bool ro: !!books.head.readonly
    readonly property bool narrow: width < 860
    property var d: ({ dated: 0, people: [], periods: [], lines: [], rows: [], checks: [], offs: [], ages: [], none: [] })
    property string only: ""
    property string cur: ""
    readonly property string how: books.view.time || (width < 760 ? "list" : "lines")
    property int hot: -1
    function read() { if (books.key) { d = books.time(only); art.requestPaint() } }
    onOnlyChanged: read()
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { later.restart() } }
    Timer { id: later; interval: 60; onTriggered: time.read() }
    Connections { target: theme; function onChanged() { art.requestPaint() } }
    onCurChanged: art.requestPaint()
    onHotChanged: art.requestPaint()
    function begin(a) { if (a.key) { cur = a.key; if (width > 1000) beside.show(a.key) } }
    function show(key) { cur = key; beside.show(key) }
    function key(event) { if (event.key === Qt.Key_Escape && beside.scene) { beside.scene = ""; return true } return false }
    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        Flow {
            Layout.fillWidth: true; Layout.margins: time.narrow ? 14 : 28; Layout.topMargin: 16; Layout.bottomMargin: 12
            spacing: 14
            Say { height: 34; verticalAlignment: Text.AlignVCenter; text: books.t.tabTime; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6 }
            Segments { visible: time.d.dated > 0; value: time.how; model: [{ value: "lines", text: books.t.timeLines }, { value: "list", text: books.t.timeList }]; onPicked: v => books.setView("time", v) }
            Repeater {
                model: time.d.people
                AbstractButton {
                    id: who
                    required property var modelData
                    readonly property bool on: time.only === modelData.key
                    height: 32; implicitWidth: pl.implicitWidth + 22
                    hoverEnabled: true
                    Accessible.name: modelData.tip; Accessible.checkable: true; Accessible.checked: on
                    ToolTip.text: modelData.tip; ToolTip.visible: hovered; ToolTip.delay: 450
                    onClicked: time.only = on ? "" : modelData.key
                    background: Rectangle { radius: 7; color: Ink.tint(theme, who.modelData.color); border.width: who.on || who.hovered || who.visualFocus ? 1.5 : 0; border.color: Ink.ink(theme, who.modelData.color) }
                    contentItem: Item { Row { id: pl; anchors.centerIn: parent; spacing: 7; Rectangle { width: 9; height: 9; radius: 2.5; color: Ink.ink(theme, who.modelData.color); anchors.verticalCenter: parent.verticalCenter } Say { text: who.modelData.name; size: 13.5; font.weight: Font.Medium; color: Ink.ink(theme, who.modelData.color) } } }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true
            spacing: 0
            Flickable {
                id: page
                objectName: "timePage"
                visible: !(time.narrow && beside.visible)
                Layout.fillWidth: true; Layout.fillHeight: true
                contentHeight: all.height + 70
                clip: true; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                Column {
                    id: all
                    x: time.narrow ? 14 : 28; width: page.width - 2 * x
                    spacing: 18
                    Panel { visible: !time.d.dated; width: parent.width; title: books.t.timeNone; Say { width: parent.width; text: books.t.timeNone_s; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.2 } }
                    // two orders, a line for each scene
                    Surface {
                        visible: time.d.dated > 0 && time.how === "lines"
                        width: parent.width; height: scroll.height + 18
                        Flickable {
                            id: scroll
                            y: 9; width: parent.width; height: art.height
                            readonly property real u: Math.max(0.62, width / 1180)
                            contentWidth: 1180 * u; contentHeight: height
                            clip: true; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.HorizontalFlick
                            ScrollBar.horizontal: ScrollBar { policy: ScrollBar.AsNeeded }
                            Canvas {
                                id: art
                                objectName: "timeArt"
                                width: 1180 * scroll.u; height: 520 * scroll.u
                                activeFocusOnTab: true
                                Accessible.role: Accessible.List; Accessible.name: books.t.tabTime
                                readonly property int n: time.d.lines.length
                                readonly property real thick: Math.max(3, Math.min(18, 1100 / Math.max(1, n) - 3))
                                function x1(k) { return 40 + 1100 * (k + 0.5) / Math.max(1, n) }
                                function y2(l) { return 440 - l.pos.k * time.d.step }
                                onWidthChanged: requestPaint()
                                onPaint: {
                                    const x = getContext("2d"), u = scroll.u, c = theme.c
                                    x.reset(); x.scale(u, u)
                                    const words = (t, a, b, size, color, mono) => { x.fillStyle = color; x.font = Math.round(size) + "px '" + (mono ? "JetBrains Mono" : "Schibsted Grotesk") + "'"; x.fillText(t, a, b) }
                                    words(books.t.asRead, 40, 22, 14, c.muted)
                                    for (const p of time.d.periods) {
                                        x.globalAlpha = 1; x.strokeStyle = c.line; x.lineWidth = 2; x.beginPath(); x.moveTo(p.x, 464); x.lineTo(p.x + p.w, 464); x.stroke()
                                        for (const t of p.ticks) { x.beginPath(); x.moveTo(t.x, 458); x.lineTo(t.x, 470); x.stroke(); words(t.label, t.x + 5, 482, 12, c.muted, true) }
                                        x.font = "700 15px 'Schibsted Grotesk'"; x.fillStyle = c.text; x.fillText(p.years, p.x, 514)
                                    }
                                    // the one shown over the others
                                    const order = time.d.lines.map((l, i) => i).sort((a, b) => rank(a) - rank(b))
                                    for (const i of order) {
                                        const l = time.d.lines[i], a = x1(i), color = Ink.ink(theme, l.color), lit = i === time.hot || l.key === time.cur
                                        if (l.n) { x.globalAlpha = 1; words(String(l.n), a - thick / 2, 44, 12, c.muted, true) }
                                        x.globalAlpha = l.off ? 0.12 : lit ? 1 : time.hot >= 0 ? 0.3 : 0.85
                                        if (l.pos) {
                                            const b = y2(l)
                                            x.strokeStyle = color
                                            if (l.pos.wide) { x.lineWidth = 3; x.globalAlpha *= 0.35; x.beginPath(); x.moveTo(l.pos.a, b); x.lineTo(l.pos.b, b); x.stroke(); x.globalAlpha = l.off ? 0.12 : lit ? 1 : time.hot >= 0 ? 0.3 : 0.85 }
                                            x.lineWidth = lit ? 3 : 1.6; x.beginPath(); x.moveTo(a, 80); x.bezierCurveTo(a, 236, l.pos.u, 226, l.pos.u, b); x.stroke()
                                            x.fillStyle = color; x.beginPath(); x.arc(l.pos.u, b, lit ? 6.5 : 5, 0, 7); x.fill()
                                            if (l.bad) { x.strokeStyle = c.danger; x.lineWidth = 2; x.beginPath(); x.arc(l.pos.u, b, 10, 0, 7); x.stroke() }
                                        }
                                        x.fillStyle = color
                                        if (l.idea || !l.pos) { x.strokeStyle = color; x.lineWidth = 1.5; x.strokeRect(a - thick / 2 + 0.75, 52.75, Math.max(1, thick - 1.5), 26.5) }
                                        else { x.beginPath(); x.roundedRect(a - thick / 2, 52, thick, 28, 2, 2); x.fill() }
                                        if (l.key === time.cur) { x.fillStyle = c.saffron; x.beginPath(); x.roundedRect(a - thick / 2, 84, thick, 4, 2, 2); x.fill() }
                                    }
                                }
                                function rank(i) { const l = time.d.lines[i]; return (l.off ? 0 : 1) + (l.key === time.cur ? 1 : 0) + (i === time.hot ? 2 : 0) }
                                // the scene under the pointer: its line above, its point below, or the curve between
                                function near(px, py) {
                                    const a = px / scroll.u, b = py / scroll.u
                                    let best = -1, far = 14
                                    time.d.lines.forEach((l, i) => {
                                        let v = 1e9
                                        if (b < 100) v = b < 40 ? 1e9 : Math.abs(a - x1(i)) - thick / 2
                                        else if (l.pos) {
                                            v = Math.hypot(a - l.pos.u, b - y2(l)) - 4
                                            const end = y2(l)
                                            if (b < end) { let t = (b - 80) / (end - 80); for (let k = 0; k < 6; k++) { const y = 80 * Math.pow(1 - t, 3) + 3 * 236 * t * Math.pow(1 - t, 2) + 3 * 226 * t * t * (1 - t) + end * t * t * t; t = Math.max(0, Math.min(1, t + (b - y) / (end - 80) * 0.9)) } const x0 = x1(i), x = x0 * Math.pow(1 - t, 3) + 3 * x0 * t * Math.pow(1 - t, 2) + 3 * l.pos.u * t * t * (1 - t) + l.pos.u * t * t * t; v = Math.min(v, Math.abs(a - x)) }
                                        }
                                        if (v < far) { far = v; best = i }
                                    })
                                    return best
                                }
                                HoverHandler { id: over; onPointChanged: time.hot = hovered ? art.near(point.position.x, point.position.y) : -1; onHoveredChanged: if (!hovered) time.hot = -1; cursorShape: time.hot >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor }
                                TapHandler { onTapped: point => { const i = art.near(point.position.x, point.position.y); if (i >= 0) time.show(time.d.lines[i].key) } }
                                Keys.onPressed: event => {
                                    const by = event.key === Qt.Key_Right ? 1 : event.key === Qt.Key_Left ? -1 : 0
                                    if (by) { const i = time.d.lines.findIndex(l => l.key === time.cur); time.cur = time.d.lines[Math.max(0, Math.min(art.n - 1, i + by))].key; if (beside.scene) beside.show(time.cur); event.accepted = true }
                                    else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Space) && time.cur) { time.show(time.cur); event.accepted = true }
                                }
                                onActiveFocusChanged: if (activeFocus && !time.cur && n) time.cur = time.d.lines[0].key
                                Popup {
                                    objectName: "hint"
                                    readonly property var l: time.hot >= 0 ? time.d.lines[time.hot] : null
                                    readonly property var about: l ? books.about(l.key) : ({})
                                    visible: !!l && over.hovered
                                    closePolicy: Popup.NoAutoClose; padding: 11; topPadding: 8; bottomPadding: 9; margins: 8
                                    x: over.point.position.x + 14; y: over.point.position.y + 18
                                    width: Math.min(280, tip.implicitWidth + 22)
                                    background: Rectangle { radius: 8; color: theme.dark ? theme.c.overlay : "#0F2440"; border.width: theme.dark ? 1 : 0; border.color: theme.c.overlayLine }
                                    contentItem: Column { id: tip; spacing: 1; Say { width: Math.min(implicitWidth, 258); elide: Text.ElideRight; text: time.hot >= 0 && time.d.lines[time.hot] ? time.d.lines[time.hot].title : ""; size: 13; font.weight: Font.Bold; color: "white" } Say { width: Math.min(implicitWidth, 258); wrapMode: Text.WordWrap; text: time.hot >= 0 && time.d.lines[time.hot] ? time.d.lines[time.hot].date || books.t.dateless : ""; size: 13; color: "#C5D0E4" } }
                                }
                            }
                        }
                    }
                    // the same said line by line, in the order of the facts
                    Panel {
                        visible: time.d.dated > 0 && time.how === "list"
                        width: parent.width; gap: 0
                        Repeater {
                            model: time.d.rows
                            Column {
                                id: fact
                                required property var modelData
                                width: parent.width
                                Say { visible: !!fact.modelData.years; text: fact.modelData.years; size: 16; font.weight: Font.Bold; topPadding: 12; bottomPadding: 6 }
                                AbstractButton {
                                    id: line
                                    readonly property bool on: time.cur === fact.modelData.key
                                    width: parent.width; height: Math.max(44, said.implicitHeight + 16, day_.implicitHeight + 16)
                                    hoverEnabled: true
                                    opacity: fact.modelData.off ? 0.35 : 1
                                    Accessible.name: fact.modelData.date + ", " + fact.modelData.title
                                    onClicked: time.show(fact.modelData.key)
                                    background: Rectangle { radius: 7; color: line.on ? theme.c.tint : line.hovered ? Qt.alpha(theme.c.hover, 0.7) : "transparent"; border.width: line.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                                    contentItem: Item {
                                        readonly property real when: time.narrow ? 112 : 150
                                        Column { id: day_; x: 8; y: 9; width: parent.when - 12; Say { width: parent.width; text: fact.modelData.date; size: 13.5; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { visible: text !== ""; text: fact.modelData.weekday; size: 12.5; muted: true } }
                                        Rectangle { x: parent.when; y: 14; width: 9; height: 9; radius: 2.5; color: Ink.ink(theme, fact.modelData.color) }
                                        Column { id: said; x: parent.when + 22; y: 8; width: parent.width - x - 64; Say { width: parent.width; text: fact.modelData.title; size: 14.5; font.weight: Font.DemiBold; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: fact.modelData.summary; size: 13; muted: true; wrapMode: Text.WordWrap } }
                                        Say { anchors.right: parent.right; anchors.rightMargin: 10; y: 12; text: fact.modelData.chapter; mono: true; size: 11.5; muted: true }
                                    }
                                }
                            }
                        }
                    }
                    Say { visible: text !== ""; width: Math.min(700, parent.width); text: !time.d.dated ? "" : [time.how === "lines" ? books.t.timeHow : "", time.d.back || ""].filter(x => x).join(" "); muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.25 }
                    Grid {
                        id: rest
                        width: parent.width
                        readonly property bool two: width > 700 && time.d.none.length > 0 && (left.height > 0)
                        columns: two ? 2 : 1; columnSpacing: 16; rowSpacing: 16
                        Column {
                            id: left
                            width: rest.two ? (rest.width - 16) * 0.545 : rest.width; spacing: 16
                            Panel {
                                visible: time.d.checks.length > 0 || !!time.d.calendar
                                width: parent.width; title: books.t.inCalendarOf
                                Repeater {
                                    model: time.d.checks
                                    RowLayout { id: bad; required property var modelData; width: parent.width; spacing: 8; Icon { name: "warning"; size: 16; color: theme.c.danger; Layout.alignment: Qt.AlignTop; Layout.topMargin: 2 } Say { Layout.fillWidth: true; text: bad.modelData.text; size: 14; wrapMode: Text.WordWrap } Source { of: bad.modelData.source } OButton { visible: !time.ro; kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "check"; iconSize: 14; tip: books.t.asWanted; onClicked: books.fine(bad.modelData.scene, bad.modelData.id) } }
                                }
                                Repeater { model: time.d.offs; RowLayout { id: off; required property var modelData; width: parent.width; Column { Layout.fillWidth: true; Say { width: parent.width; text: off.modelData.text; size: 14; wrapMode: Text.WordWrap } Say { text: off.modelData.sub; size: 12.5; muted: true } } Source { of: off.modelData.source } } }
                                Say { visible: !!time.d.calendar && !time.d.offs.length; width: parent.width; text: books.t.calendarFine; muted: true; wrapMode: Text.WordWrap }
                            }
                            Panel {
                                visible: time.d.ages.length > 0
                                width: parent.width; title: books.t.ages
                                Repeater { model: time.d.ages; RowLayout { id: age; required property var modelData; width: parent.width; spacing: 10; Say { Layout.fillWidth: true; text: age.modelData.name; size: 14; font.weight: Font.Bold; elide: Text.ElideRight } Say { visible: !age.modelData.ask; Layout.maximumWidth: 260; text: age.modelData.ages; size: 14; muted: true; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignRight } Field { visible: !!age.modelData.ask && !time.ro; Layout.preferredWidth: 170; label: books.say("bornOf", { n: age.modelData.name }); compact: true; line: true; size: 14; hint: books.t.bornPh; value: age.modelData.born; onChanged: v => books.setFiche(age.modelData.key, "born", v) } } }
                            }
                        }
                        Panel {
                            visible: time.d.none.length > 0
                            width: rest.two ? rest.width - 16 - (rest.width - 16) * 0.545 : rest.width
                            title: time.d.undated || ""
                            Say { width: parent.width; text: books.t.noDate_s; muted: true; size: 13.5; wrapMode: Text.WordWrap }
                            Repeater { id: blanks; model: time.d.none; RowLayout { id: none; required property var modelData; required property int index; property alias field: f; width: parent.width; spacing: 10; Source { of: none.modelData.source } Say { Layout.fillWidth: true; text: none.modelData.title; size: 14; elide: Text.ElideRight } Field { id: f; Layout.preferredWidth: 140; label: books.t.when + ", " + none.modelData.title; compact: true; line: true; size: 14; hint: books.t.when; value: none.modelData.said; onChanged: v => books.setCard(none.modelData.scene, "date", v); onStepped: by => { const x = blanks.itemAt(none.index + by); if (x) x.field.area.forceActiveFocus() } } } }
                        }
                    }
                }
            }
            Beside { id: beside; Layout.preferredWidth: time.narrow ? time.width : 330; Layout.fillHeight: true }
        }
    }
}
