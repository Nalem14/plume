// The rule of the day: the appointments and the tasks on the same line of time. A task is dropped on its hour, its right edge says
// how long it takes; what the plan proposes is dashed. The « now » line moves by itself.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import "components"
import "look.js" as Look

Item {
    id: rule
    objectName: "rule"
    property var r: ({})                          // page.rule
    readonly property int lo: r.lo || 0
    readonly property int hi: r.hi || 1440
    readonly property var places: fit(r.blocks || [], width)
    property int slotAt: -1                       // where a held task would go
    property int slotLong: 30
    implicitHeight: 78 + Math.max(2, places.lanes) * 34

    function px(m) { return (m - lo) / (hi - lo) * width }
    function minuteAt(x, n) { const m = Math.round((lo + x / width * (hi - lo)) / 15) * 15; return Math.max(lo, Math.min(hi - Math.min(n, hi - lo), m)) }
    FontMetrics { id: metrics; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold }
    // the names: inside the block when they fit, else beside it, on the first lane that has room
    function fit(blocks, w) {
        const out = {}, end = [], last = []
        if (w <= 0) return { lanes: 2, of: out }
        for (const b of blocks.slice().sort((a, z) => a.m - z.m)) {
            const x = px(b.m), bw = Math.max(5, px(b.m + b.n) - x - 2), tw = metrics.advanceWidth(b.title) + 16, aside = tw > bw && bw < 116, need = aside ? bw + tw : bw
            let n = end.findIndex(e => x >= e)
            if (n < 0) {
                n = end.length < 2 ? end.length : end.findIndex((e, i) => x >= last[i].x + last[i].w + 30)
                if (n < 0) n = end.length < 5 ? end.length : 0
            }
            if (last[n] && x < end[n]) last[n].label = Math.max(0, x - last[n].x - last[n].w - 6)
            const me = { x: x, w: bw, lane: n, aside: aside, label: aside ? Math.max(0, w - x - bw - 2) : bw }
            out[b.key] = me; end[n] = x + Math.min(need, w - x) + 6; last[n] = me
        }
        return { lanes: end.length, of: out }
    }

    Rectangle { anchors.fill: parent; radius: 6; color: Qt.rgba(1, 1, 1, 0.08); visible: drop.containsDrag }
    Rectangle { visible: !!rule.r.past || (rule.r.now || 0) > rule.lo; y: 20; height: parent.height - 20; width: rule.r.past ? parent.width : Math.min(parent.width, rule.px(rule.r.now || 0)); color: Qt.rgba(0, 0.03, 0.16, 0.3) }
    Repeater {
        model: rule.r.ticks || []
        Item {
            required property var modelData
            required property int index
            x: rule.px(modelData.m); height: rule.height
            Rectangle { y: 20; width: 1; height: parent.height - 20; color: Qt.rgba(1, 1, 1, 0.2) }
            Say { visible: text !== "" && !((rule.r.now || -1) >= rule.lo && rule.r.now <= rule.hi && Math.abs(rule.px(rule.r.now) - rule.px(parent.modelData.m)) < 44); x: parent.index === 0 ? 0 : -width / 2; text: parent.modelData.t; font.family: "JetBrains Mono"; font.pixelSize: 12; color: "#D3DCF6" }
        }
    }
    // the appointments
    Repeater {
        model: rule.r.events || []
        Rectangle {
            id: ev
            required property var modelData
            readonly property int from: Math.max(rule.lo, modelData.a)
            readonly property bool slim: modelData.lanes > 1
            readonly property int tall: slim ? Math.floor(44 / modelData.lanes) - 2 : 42
            x: rule.px(from); width: Math.max(4, rule.px(Math.min(rule.hi, modelData.b)) - x - 2)
            y: 28 + (slim ? modelData.lane * (tall + 2) : 0); height: tall
            radius: 6; color: evHover.hovered ? Qt.rgba(1, 1, 1, 0.18) : Qt.rgba(1, 1, 1, 0.1)
            border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.5)
            opacity: modelData.free ? 0.7 : 1
            Rectangle { width: 3; height: parent.height; topLeftRadius: 6; bottomLeftRadius: 6; color: Look.mix(ev.modelData.color, "#FFFFFF", 0.45) }
            Column {
                x: 8; width: parent.width - 12; anchors.verticalCenter: parent.verticalCenter
                visible: parent.width > 26
                Say { width: parent.width; text: ev.modelData.title; font.pixelSize: ev.slim ? 12 : 13; font.weight: Font.DemiBold; color: "#FFFFFF"; lineHeight: 0.95 }
                Say { visible: !ev.slim; width: parent.width; text: ev.modelData.clock; font.family: "JetBrains Mono"; font.pixelSize: 11; color: "#FFFFFF"; opacity: 0.82 }
            }
            HoverHandler { id: evHover }
            TapHandler { onTapped: tasks.act("agenda", [rule.r.day]) }
            ToolTip.text: modelData.tip; ToolTip.visible: evHover.hovered; ToolTip.delay: 450
        }
    }
    // the tasks that have their hour, and the ones the plan proposes
    Repeater {
        model: rule.r.blocks || []
        Item {
            id: blk
            required property var modelData
            required property int index
            readonly property var at: rule.places.of[modelData.key] || ({ x: 0, w: 10, lane: 0, aside: false, label: 10 })
            property real longer: 0                // while its edge is pulled
            x: at.x; width: Math.max(8, at.w + longer); y: 78 + at.lane * 34; height: 28
            z: blkHover.hovered ? 2 : 1
            opacity: win.dragged.indexOf(modelData.key) >= 0 ? 0.4 : modelData.done ? 0.62 : 1
            Behavior on x { enabled: rule.visible; NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
            // a proposal arrives one after the other
            NumberAnimation on scale { running: !!blk.modelData.ghost; from: 0.7; to: 1; duration: 260 + Math.min(8, blk.index) * 60; easing.type: Easing.OutBack }
            RectangularShadow { visible: !blk.modelData.ghost; anchors.fill: face; radius: 6; blur: 12; offset.y: 5; color: Qt.rgba(0, 0.03, 0.16, 0.5) }
            Rectangle {
                id: face
                anchors.fill: parent; radius: 6
                visible: !blk.modelData.ghost
                color: "#FFFFFF"
                border.width: tasks.sel === blk.modelData.key ? 2 : 0; border.color: "#F0A202"
                Rectangle { width: Math.min(4, parent.width / 2); height: parent.height; topLeftRadius: 6; bottomLeftRadius: 6; color: blk.modelData.color }
            }
            Rectangle { visible: !!blk.modelData.ghost; anchors.fill: parent; radius: 6; color: Qt.rgba(0.94, 0.635, 0.008, 0.2) }
            Canvas {
                visible: !!blk.modelData.ghost
                anchors.fill: parent
                onWidthChanged: requestPaint()
                onVisibleChanged: requestPaint()
                onPaint: { const g = getContext("2d"); g.reset(); g.strokeStyle = "#F0A202"; g.lineWidth = 1.5; g.setLineDash([3, 2.5]); g.beginPath(); g.roundedRect(1, 1, width - 2, height - 2, 5, 5); g.stroke() }
            }
            Say {
                x: blk.at.aside ? blk.width + 5 : 8
                height: 28; verticalAlignment: Text.AlignVCenter
                width: Math.max(0, Math.min(implicitWidth, blk.at.aside ? blk.at.label - 6 : blk.width - 14))
                text: blk.modelData.title; font.pixelSize: 13; font.weight: Font.DemiBold; font.strikeout: blk.modelData.done
                color: blk.at.aside || blk.modelData.ghost ? "#FFFFFF" : "#0F2440"
            }
            HoverHandler { id: blkHover }
            DragSource {
                key: blk.modelData.key; on: blk.modelData.edit; hovered: blkHover.hovered
                onHeld: x => win.grab = Math.round(x / rule.width * (rule.hi - rule.lo))
                onClicked: win.clicked(blk.modelData.key, false)
                onAsked: (x, y) => win.taskMenu(blk.modelData.key, blk, x, y)
            }
            MouseArea {                            // its right edge: how long it takes
                visible: blk.modelData.edit && blk.width > 14
                anchors.right: parent.right; width: 9; height: parent.height
                cursorShape: Qt.SizeHorCursor
                preventStealing: true
                property real from
                onPressed: mouse => from = mapToItem(rule, mouse.x, 0).x
                onPositionChanged: mouse => { if (pressed) blk.longer = mapToItem(rule, mouse.x, 0).x - from }
                onReleased: {
                    const n = Math.max(5, Math.round((blk.at.w + blk.longer + 2) / rule.width * (rule.hi - rule.lo) / 5) * 5)
                    if (Math.abs(blk.longer) > 3) tasks.act("length", [blk.modelData.key, n])
                    blk.longer = 0
                }
                onCanceled: blk.longer = 0
            }
            ToolTip.text: modelData.tip; ToolTip.visible: blkHover.hovered && win.dragged.length === 0; ToolTip.delay: 600
        }
    }
    Row {                                          // what lasts the whole day
        anchors.right: parent.right; anchors.bottom: parent.bottom; spacing: 6
        Repeater {
            model: (rule.r.whole || []).slice(0, 4)
            Rectangle {
                required property var modelData
                width: Math.min(200, wholeText.implicitWidth + 14); height: 20; radius: 4; color: Qt.rgba(1, 1, 1, 0.14)
                Say { id: wholeText; anchors.centerIn: parent; width: Math.min(implicitWidth, 186); text: typeof modelData === "string" ? modelData : modelData.title; font.pixelSize: 12; color: "#FFFFFF" }
            }
        }
    }
    Rectangle {
        visible: rule.slotAt >= 0 && drop.containsDrag
        x: rule.px(rule.slotAt); y: 78; width: Math.max(44, rule.px(rule.slotAt + rule.slotLong) - x); height: rule.height - 84
        radius: 6; color: Qt.rgba(0.94, 0.635, 0.008, 0.28); border.width: 2; border.color: "#F0A202"
        Say { x: 7; anchors.verticalCenter: parent.verticalCenter; text: Look.hm(Math.max(0, rule.slotAt)); font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold; color: "#FFFFFF" }
    }
    Item {                                         // now
        visible: (rule.r.now || -1) >= rule.lo && rule.r.now <= rule.hi
        x: rule.px(rule.r.now || 0); height: parent.height; z: 4
        Behavior on x { NumberAnimation { duration: 400 } }
        Rectangle { x: -1; y: 14; width: 2; height: parent.height - 14; color: "#F0A202" }
        Rectangle {
            x: Math.max(-parent.x, Math.min(rule.width - parent.x - width, -width / 2)); y: -2; width: nowText.implicitWidth + 10; height: 17; radius: 3; color: "#F0A202"
            Say { id: nowText; anchors.centerIn: parent; text: Look.hm(Math.max(0, rule.r.now || 0)); font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: Font.DemiBold; color: "#1C1400" }
        }
    }
    DropArea {
        id: drop
        anchors.fill: parent
        readonly property var held: (rule.r.blocks || []).find(b => win.dragged.indexOf(b.key) >= 0)
        onEntered: drag => drag.accepted = win.takes(drag)
        onPositionChanged: drag => { rule.slotLong = held ? held.n : win.draggedLong; rule.slotAt = rule.minuteAt(drag.x - (held ? win.grab / (rule.hi - rule.lo) * rule.width : 0), rule.slotLong) }
        onExited: rule.slotAt = -1
        onDropped: d => { const m = rule.slotAt >= 0 ? rule.slotAt : rule.minuteAt(d.x, 30); rule.slotAt = -1; win.dropped(d, "rule:" + rule.r.day + ":" + m, null) }
    }
}
