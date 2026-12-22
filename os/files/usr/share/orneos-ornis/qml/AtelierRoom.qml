// The Atelier's room: the bots of bots.room at their desks, drawn in isometric (atelier/room.js, from the maquette
// design/maquettes/atelier-bots.html). The floor and the walls are painted once (per size or theme); each piece of
// furniture has a small canvas of its own, stacked with the bots by depth (z), so a bot walks behind a desk and in
// front of the next. The bots are BotFace, the same face as in the list. Nothing here asks a model anything.
import QtQuick
import QtQuick.Window
import "components"
import "atelier/room.js" as Room
import "atelier/palette.js" as Palette

Item {
    id: room
    property var rows: []                     // bots.room, given by AtelierView while it shows
    property bool calm: false                 // Calme: everyone at their desk, nothing walks
    signal botClicked(string id, real x, real y)   // where, in the room (its quick card opens there)
    signal deskClicked(string id, string tab)  // a bot's desk: its owner, and the tab it opens (Room.deskTab)
    signal shelfClicked()                      // the shelf: the open bot's files
    signal doorClicked()                      // the door: a new bot
    signal youClicked()                       // the person's desk: the requests
    signal boardClicked()                     // the whiteboard: the week of the routines
    signal hint(string text)                  // Miette purrs, the radio is switched on or off
    readonly property var c: theme.c
    // the canvases are in item pixels: a Canvas already paints at the screen's density (Retina, 200 %); sized again
    // by it, each showed a quarter of its picture, doubled (the room in pieces on a Mac, 07/12)
    readonly property real dpr: 1
    property var panX: null                   // narrow: where the room was slid to (null: centred)
    readonly property var lay: Room.layout(width, height, panX)
    readonly property real s: lay.scale
    readonly property var pal: theme.dark ? Palette.dark : Palette.light
    property int tick: 0                      // one per frame: what moves reads it
    property int calendar: 0                  // one per change of day (season, feast): what depends on it reads it
    property int courierCount: 0              // the couriers bringing a message (read from Room.couriers by index)
    property int botCount: 0                  // the bots are read from Room.bots by index (a JS model would hand copies)
    clip: true

    function labels() { return { you_short: app.t.atelier_you_short, lang: app.lang } }
    function repaint() {
        Room.setTheme(theme.dark, labels())
        calendar++
        base.requestPaint()
        windowFx.requestPaint()
        glow.requestPaint()
        youCanvas.requestPaint()
        for (let i = 0; i < pieces.count; i++) { const p = pieces.itemAt(i); if (p) p.requestPaint() }
    }
    function resync() {
        Room.sync(rows || [])
        botCount = Room.bots.length
    }
    onRowsChanged: resync()
    onLayChanged: repaint()
    onWidthChanged: if (width >= 640) panX = null
    onCalmChanged: Room.calm = calm
    Component.onCompleted: { Room.calm = calm; Room.setTheme(theme.dark, labels()); resync() }
    Connections { target: theme; function onChanged() { room.repaint() } }

    Timer {
        id: frame
        property double last: 0
        interval: room.calm ? 250 : 33
        running: room.visible && room.width > 0
        repeat: true
        onRunningChanged: last = Date.now()
        onTriggered: {
            const t = Date.now()
            Room.update(Math.min(0.25, (t - (last || t)) / 1000))
            last = t
            room.tick++
            if (windowFx.visible && !room.calm) windowFx.requestPaint()
            if (Room.couriers.length !== room.courierCount) room.courierCount = Room.couriers.length
            if (Room.busyFx() || fx.drawn) { fx.drawn = Room.busyFx(); fx.requestPaint() }
            if (!room.calm) miette.requestPaint()
            if (!room.calm || youCanvas.pose !== "sit") youCanvas.requestPaint()
        }
    }

    // a new day: the season, the feast (in the account's language), the room dressed for it
    Timer {
        interval: 60000; repeat: true; running: room.visible
        onTriggered: if (Room.setCalendar(Room.FORCED || new Date(), app.lang)) room.repaint()
    }

    // the floor, the rugs, the walls and what hangs on them
    Canvas {
        id: base
        anchors.fill: parent
        canvasSize: Qt.size(Math.ceil(width * room.dpr), Math.ceil(height * room.dpr))
        onCanvasSizeChanged: requestPaint()
        onPaint: Room.drawBase(getContext("2d"), canvasSize.width, canvasSize.height, room.s * room.dpr,
                               room.lay.ox * room.dpr, room.lay.oy * room.dpr)
    }

    // what falls past the window (snow, petals, leaves, bats): over the window only
    Canvas {
        id: windowFx
        z: 0.5
        visible: { room.calendar; return Room.windowFalls() !== "" }
        x: room.lay.ox + Room.WINDOW.x * room.s
        y: room.lay.oy + Room.WINDOW.y * room.s
        width: Room.WINDOW.w * room.s
        height: Room.WINDOW.h * room.s
        canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
        onCanvasSizeChanged: requestPaint()
        onPaint: Room.drawWindowFx(getContext("2d"), room.s * room.dpr, Date.now() / 1000 % 100000)
    }

    // the furniture, one canvas each
    Repeater {
        id: pieces
        model: Room.PIECES
        Canvas {
            required property var modelData
            readonly property var bb: Room.bounds(modelData)
            // a desk shows its owner's state on its screen: painted again only when that changes
            readonly property string sig: {
                room.tick
                if (modelData.kind !== "desk") return ""
                const o = Room.ownerOf(modelData.seat)
                return o ? o.id + o.mode + o.tool + o.color + o.source + (o.unread ? "u" : "") + (o.kit || []).join(",")
                           + (modelData.ref.mugDown ? "m" : "") : "-"
            }
            x: room.lay.ox + bb.x * room.s
            y: room.lay.oy + bb.y * room.s
            width: bb.w * room.s
            height: bb.h * room.s
            z: modelData.key
            canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
            onSigChanged: requestPaint()
            onCanvasSizeChanged: requestPaint()
            onPaint: Room.drawPiece(getContext("2d"), modelData, room.s * room.dpr, bb.x, bb.y,
                                    modelData.kind === "desk" ? Room.ownerOf(modelData.seat) : null)
        }
    }

    // the bots: a shadow, the face of the list, stacked with the furniture
    Repeater {
        model: room.botCount
        Item {
            id: bot
            required property int index
            readonly property var modelData: { room.botCount; return Room.bots[index] || ({ face: {}, c: 0, r: 0, z: 0, path: [] }) }
            readonly property var p: { room.tick; return Room.place(modelData) }
            readonly property bool off: { room.tick; return modelData.mode === "offline" }
            readonly property real size: 36 * room.s
            x: room.lay.ox + p.x * room.s
            y: room.lay.oy + p.y * room.s
            z: p.key
            Rectangle {                                   // its shadow, on the floor
                x: (bot.p.gx - bot.p.x) * room.s - width / 2
                y: (bot.p.gy - bot.p.y) * room.s - height / 2
                width: 30 * room.s; height: 14 * room.s; radius: height / 2
                color: "black"; opacity: theme.dark ? 0.4 : 0.18
            }
            Rectangle {                                   // the bot open in the panel
                visible: code.bot === bot.modelData.id
                x: (bot.p.gx - bot.p.x) * room.s - width / 2
                y: (bot.p.gy - bot.p.y) * room.s - height / 2
                width: 42 * room.s; height: 20 * room.s; radius: height / 2
                color: "transparent"; border.width: 2; border.color: theme.dark ? room.c.accent : room.c.famCommunicate
            }
            BotFace {
                x: -width / 2
                y: -height
                rotation: bot.p.rot || 0
                size: Math.round(bot.size)
                face: bot.off ? ({ shape: (bot.modelData.face || {}).shape, color: Palette.pigments.offline }) : (bot.modelData.face || ({}))
                opacity: bot.off ? 0.55 : 1
            }
            Canvas {                                      // what it wears (Room.hat): painted again only when it changes
                id: acc
                readonly property real fs: Math.round(bot.size)
                readonly property string wear: { room.tick; return Room.hat(bot.modelData) }
                readonly property string shape: (bot.modelData.face || {}).shape || "hexagon"
                x: -fs * 0.7
                y: -fs * 1.2
                width: fs * 1.4; height: fs * 1.4
                visible: wear !== ""
                opacity: bot.off ? 0.55 : 1
                canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
                onWearChanged: requestPaint()
                onShapeChanged: requestPaint()
                onCanvasSizeChanged: requestPaint()
                onPaint: Room.drawAcc(getContext("2d"), fs * room.dpr, shape, wear)
            }
        }
    }

    // Miette, the office cat: her own small canvas, stacked by depth
    Canvas {
        id: miette
        readonly property var p: { room.tick; return Room.catPlace() }
        visible: !room.calm
        x: room.lay.ox + (p.x - 32) * room.s
        y: room.lay.oy + (p.y - 40) * room.s
        z: p.key
        width: 64 * room.s; height: 48 * room.s
        canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
        onCanvasSizeChanged: requestPaint()
        onPaint: Room.drawCat(getContext("2d"), room.s * room.dpr)
    }

    // a courier bringing a new message, from the door to the bot's desk and back
    Repeater {
        model: room.courierCount
        Item {
            id: courier
            required property int index
            readonly property var p: { room.tick; const c = Room.couriers[index]; return c ? Room.courierPlace(c) : ({ x: 0, y: 0, key: 0 }) }
            readonly property real size: 32 * room.s
            x: room.lay.ox + p.x * room.s
            y: room.lay.oy + p.y * room.s
            z: p.key
            BotFace {
                x: -width / 2; y: -height
                size: Math.round(courier.size)
                face: ({ shape: "blob", color: Palette.pigments.handle })
            }
            Canvas {                                      // its cap
                readonly property real fs: Math.round(courier.size)
                x: -fs * 0.7; y: -fs * 1.2
                width: fs * 1.4; height: fs * 1.4
                canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
                onCanvasSizeChanged: requestPaint()
                onPaint: Room.drawAcc(getContext("2d"), fs * room.dpr, "blob", "cap")
            }
        }
    }

    // the room's life over it: confetti, steam, hearts, music notes, a paper plane, a nap's « z »
    Canvas {
        id: fx
        property bool drawn: false
        anchors.fill: parent
        z: 930
        canvasSize: Qt.size(Math.ceil(width * room.dpr), Math.ceil(height * room.dpr))
        onPaint: Room.drawFx(getContext("2d"), canvasSize.width, canvasSize.height, room.s * room.dpr,
                             room.lay.ox * room.dpr, room.lay.oy * room.dpr)
    }

    // at night, the lamps glow
    Canvas {
        id: glow
        anchors.fill: parent
        z: 900
        visible: theme.dark
        canvasSize: Qt.size(Math.ceil(width * room.dpr), Math.ceil(height * room.dpr))
        onCanvasSizeChanged: requestPaint()
        onPaint: Room.drawGlows(getContext("2d"), canvasSize.width, canvasSize.height, room.s * room.dpr,
                                room.lay.ox * room.dpr, room.lay.oy * room.dpr)
    }

    // the zones' names, on top
    Repeater {
        model: Room.ZONES
        Rectangle {
            required property var modelData
            readonly property var at: Room.iso(modelData[1], modelData[2], 0)
            z: 950
            visible: room.s > 0.45
            x: room.lay.ox + at[0] * room.s - width / 2
            y: room.lay.oy + at[1] * room.s - height / 2
            width: zoneText.implicitWidth + 12; height: 16; radius: 8
            color: room.pal.label; opacity: 0.86
            Text {
                id: zoneText
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: app.t["atelier_zone_" + parent.modelData[0]] || ""
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: room.pal.muted
            }
        }
    }

    // you, at your desk (Room.drawYou): small mimics, your feet on the desk now and then
    Canvas {
        id: youCanvas
        objectName: "atelierYou"
        readonly property var p: { room.tick; return Room.youPlace() }
        property string pose: p.pose
        onPoseChanged: requestPaint()
        x: room.lay.ox + (p.x - 60) * room.s
        y: room.lay.oy + (p.y - 104) * room.s
        z: p.key
        width: 120 * room.s; height: 120 * room.s
        canvasSize: Qt.size(Math.max(1, Math.ceil(width * room.dpr)), Math.max(1, Math.ceil(height * room.dpr)))
        onCanvasSizeChanged: requestPaint()
        onPaint: Room.drawYou(getContext("2d"), room.s * room.dpr)
    }
    // what you wrote to a bot, a moment, above you: « @Kiro … » (a long message: its start)
    Connections {
        target: code
        // hidden, the room's clock stands still: the bubble would wait for the return
        function onSpoke(id, text) { if (room.visible) Room.youSay(id, text) }
    }
    Rectangle {
        id: youSays
        objectName: "atelierYouSays"
        readonly property var say: { room.tick; return Room.youBubble() }
        visible: say !== null
        z: 961
        x: Math.max(4, Math.min(room.width - width - 4, youCanvas.x + youCanvas.width / 2 - width / 2))
        y: youCanvas.y + 56 * room.s - height
        width: Math.min(260, sayText.implicitWidth + 20); height: sayText.height + 10; radius: 10
        color: room.c.card
        border.width: 1; border.color: room.c.line
        Text {
            id: sayText
            x: 10; y: 5
            width: Math.min(240, implicitWidth)
            text: youSays.say ? "<b>@" + youSays.say.name.replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</b> "
                                + youSays.say.text.replace(/&/g, "&amp;").replace(/</g, "&lt;") : ""
            textFormat: Text.StyledText
            wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
            font.family: "Schibsted Grotesk"; font.pixelSize: 11
            color: room.c.text
        }
    }

    // what each bot is doing, above it (a tool changes only this, never where it is)
    Repeater {
        model: room.botCount
        Rectangle {
            id: chip
            required property int index
            readonly property var modelData: { room.botCount; return Room.bots[index] || ({ face: {}, c: 0, r: 0, z: 0, path: [] }) }
            readonly property var p: { room.tick; return Room.place(modelData) }
            readonly property var k: { room.tick; return Room.chip(modelData) }
            readonly property string label: !k ? "" : k.t.indexOf("atelier_") === 0 || k.t.indexOf("bots_") === 0
                                            ? ((app.t[k.t] || "").split("|")[k.i || 0] || "") : k.t
            visible: label !== ""
            z: 960
            x: room.lay.ox + p.x * room.s - width / 2
            y: room.lay.oy + p.y * room.s - 36 * room.s - height - 6
            width: chipText.implicitWidth + 14; height: 20; radius: 10
            color: !k ? "transparent" : k.c === "ask" ? room.c.saffron : k.c === "done" ? room.c.ok : k.c === "work" || k.c === "say" ? room.c.card : room.c.field
            border.width: k && (k.c === "work" || k.c === "soft" || k.c === "say") ? 1 : 0
            border.color: room.c.line
            Text {
                id: chipText
                textFormat: Text.PlainText
                anchors.centerIn: parent
                text: chip.label
                font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold
                color: !chip.k ? room.c.text : chip.k.c === "ask" ? room.c.saffronText : chip.k.c === "done" ? room.c.actionText : chip.k.c === "soft" ? room.c.muted : room.c.text
            }
        }
    }

    // a touch: a bot, its desk, the door, the person's desk; narrow, a slide moves the room sideways
    MouseArea {
        anchors.fill: parent
        z: 1000
        hoverEnabled: true
        preventStealing: room.lay.pannable
        property real startX: 0
        property real startPan: 0
        property bool sliding: false
        function under(mx, my) { return Room.hit((mx - room.lay.ox) / room.s, (my - room.lay.oy) / room.s, room.s) }
        onPressed: mouse => { startX = mouse.x; startPan = room.lay.pan; sliding = false }
        onPositionChanged: mouse => {
            if (pressed && room.lay.pannable) {
                if (Math.abs(mouse.x - startX) > 6) sliding = true
                if (sliding) { room.panX = startPan + mouse.x - startX; return }
            }
            cursorShape = under(mouse.x, mouse.y) ? Qt.PointingHandCursor : Qt.ArrowCursor
        }
        onClicked: mouse => {
            if (sliding) return
            const h = Room.touch(under(mouse.x, mouse.y))
            if (!h) return
            if (h.kind === "bot") room.botClicked(h.id, mouse.x, mouse.y)
            else if (h.kind === "cat") room.hint(app.t.atelier_cat)
            else if (h.kind === "radio") room.hint(h.on ? app.t.atelier_radio_on : app.t.atelier_radio_off)
            else if (h.kind === "desk") room.deskClicked(h.id, h.tab)
            else if (h.kind === "shelf") room.shelfClicked()
            else if (h.kind === "door") room.doorClicked()
            else if (h.kind === "you") room.youClicked()
            else if (h.kind === "board") room.boardClicked()
        }
    }
}
