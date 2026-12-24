// The « Apps » panel, the one of the site, of Search and of the cloud (design/apps/README.md) in Plume: a field that
// finds an app, an action or a word for it, the pinned apps of the account, then every app by family. An app Plume has
// a module for opens in this window; the others, with a small cloud, open in the browser at their own address, signed
// in. Plume's rail never changes: only the apps that are not on it can be pinned here, in the row at the top.
// The list, the search and the pins: plume_core, the apps module (`apps` in QML).
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import QtQuick.Shapes
import "../components"
import "../components/keys.js" as KeyNames

Popup {
    id: panel
    objectName: "appsPanel"
    readonly property var c: theme.c
    signal searchRequested(string text)          // « Chercher plus loin »: Ctrl+K with the same words

    readonly property bool four: parent && parent.width >= 1000
    readonly property string query: field.text.trim()
    property var found: ({ apps: [], actions: [] })
    property string at: ""                        // the address of what is pointed at (the foot of the panel)
    property bool failed: false
    readonly property var columns: four ? [["home"], ["docs"], ["organize"], ["tools", "media"]]
                                        : [["home", "media"], ["docs"], ["organize", "tools"]]

    parent: Overlay.overlay
    x: plume.edition ? Math.round((parent.width - width) / 2) : 84
    y: Math.max(12, parent.height - 12 - height)
    width: Math.min(four ? 900 : 780, parent.width - (plume.edition ? 24 : 96))
    // the height of the whole list, kept while one searches: the field stays under the eyes
    property real whole: 0
    height: Math.min(head.resting + whole + 28 + foot.height, parent.height - 24)
    padding: 0
    modal: true
    focus: true
    closePolicy: Popup.CloseOnPressOutside

    Overlay.modal: Rectangle { color: "transparent" }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 90 } }

    onAboutToShow: { field.text = ""; at = ""; failed = false; body.contentY = 0; apps.refresh() }
    onOpened: field.forceActiveFocus()
    onQueryChanged: { found = apps.find(query); at = ""; body.contentY = 0 }
    Connections {
        target: apps
        function onRefused() { panel.failed = true; if (!panel.visible) plume.toast(plume.t.apps_refused) }
        function onPinsChanged() { panel.failed = false }
    }

    function colour(family) {
        return c["fam" + family.charAt(0).toUpperCase() + family.slice(1)] || c.famTools
    }
    function go(app) {
        close()
        if (app.module) plume.setModule(app.module)
        else apps.open(app.key)
    }
    function act(action) { close(); apps.act(action.key, action.path) }
    function menuFor(app, item, pos) {
        menu.app = app
        menu.parent = item
        menu.x = pos.x
        menu.y = pos.y
        menu.open()
    }
    // next to its neighbour in the row (the pinned apps of the rail, in between, are not seen here)
    function shift(app, by) {
        const row = apps.row, i = row.findIndex(a => a.key === app.key), other = row[i + by]
        if (i >= 0 && other) apps.move(app.key, other.key, by > 0)
    }

    // ── the keyboard: arrows go to the nearest app, letters go back to the field ──
    function targets(from) {
        const out = []
        const walk = it => {
            if (!it.visible) return
            if (it.goes === true) out.push(it)
            for (let i = 0; i < it.children.length; ++i) walk(it.children[i])
        }
        walk(from || content)
        return out
    }
    function step(dx, dy) {
        const all = targets(), now = all.find(t => t.activeFocus)
        if (!now) {
            // from the field: the first one; while searching it is already chosen, the next one
            const next = query && all.length > 1 ? all[1] : all[0]
            if (next && dy > 0) next.forceActiveFocus(Qt.TabFocusReason)
            return
        }
        const r = now.mapToItem(content, 0, 0, now.width, now.height)
        let best = null, cost = 1e9
        for (const t of all) {
            if (t === now) continue
            const b = t.mapToItem(content, 0, 0, t.width, t.height)
            const along = dx ? (dx > 0 ? b.x - r.x : r.x - b.x) : (dy > 0 ? b.y - r.y : r.y - b.y)
            if (along < 4) continue
            const aside = dx ? Math.abs(b.y + b.height / 2 - r.y - r.height / 2)
                             : Math.max(0, b.x - (r.x + r.width), r.x - (b.x + b.width)) + Math.abs(b.x - r.x) / 20
            if (along + aside * 4 < cost) { cost = along + aside * 4; best = t }
        }
        if (best) best.forceActiveFocus(Qt.TabFocusReason)
        else if (dy < 0) field.forceActiveFocus()
    }
    function keyed(event) {
        const inField = field.activeFocus
        if (event.key === Qt.Key_Escape) {
            if (field.text) { field.text = ""; field.forceActiveFocus() } else close()
        } else if (event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) {
            return
        } else if (event.key === Qt.Key_Down) step(0, 1)
        else if (event.key === Qt.Key_Up && !inField) step(0, -1)
        else if (event.key === Qt.Key_Left && !inField) step(-1, 0)
        else if (event.key === Qt.Key_Right && !inField) step(1, 0)
        else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && inField) {
            const first = targets()[0]
            if (query && first) first.clicked()
        } else if (!inField && event.text.length === 1 && event.text > " ") {
            field.forceActiveFocus()
            field.insert(field.length, event.text)
        } else return
        event.accepted = true
    }
    function reveal(item) {
        for (let it = item; it; it = it.parent)
            if (it === body.contentItem) {
                const top = item.mapToItem(body.contentItem, 0, 0).y
                if (top < body.contentY) body.contentY = Math.max(0, top - 10)
                else if (top + item.height > body.contentY + body.height) body.contentY = top + item.height - body.height + 10
                return
            }
    }

    background: Item {
        RectangularShadow { anchors.fill: card; radius: card.radius; blur: 44; offset.y: 18; color: panel.c.shadow }
        Rectangle { id: card; anchors.fill: parent; radius: 10; color: panel.c.bg; border.width: 1; border.color: panel.c.overlayLine }
    }

    contentItem: Item {
        id: content
        Keys.onShortcutOverride: event => {     // the single keys of the module behind are not for it now
            event.accepted = !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        }
        Keys.onPressed: event => panel.keyed(event)

        // ── the Klein head: the field, the pinned apps ─────────────────────────────────────────────────────
        Rectangle {
            id: head
            width: parent.width
            // with the row of pinned apps, even while it leaves its place to the results
            readonly property real resting: 74 + (apps.row.length ? 24 + 84 * Math.ceil(apps.row.length / row.across) + 6 : 0)
            height: panel.query ? 74 : resting
            topLeftRadius: 10; topRightRadius: 10
            color: "#002FA7"
            Shape {                              // the light of the blue field, from the top right
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeWidth: -1
                    fillGradient: RadialGradient {
                        centerX: head.width * 0.85; centerY: 0; focalX: centerX; focalY: centerY; centerRadius: head.width * 0.55
                        GradientStop { position: 0; color: "#0A3FC4" }
                        GradientStop { position: 1; color: "#000A3FC4" }
                    }
                    PathRectangle { width: head.width; height: head.height; topLeftRadius: 10; topRightRadius: 10 }
                }
            }
            Repeater {                           // the graticule
                model: Math.ceil(head.width / 32) - 1
                Rectangle { required property int index; x: 32 * (index + 1) - 1; width: 1; height: head.height; color: "#17FFFFFF" }
            }
            Repeater {
                model: Math.ceil(head.height / 32) - 1
                Rectangle { required property int index; y: 32 * (index + 1) - 1; width: head.width; height: 1; color: "#17FFFFFF" }
            }

            Rectangle {
                id: find
                x: 14; y: 14
                width: parent.width - 28; height: 46
                radius: 8
                color: panel.c.field
                border.width: field.activeFocus ? 2 : 0
                border.color: panel.c.saffron
                Icon { x: 14; anchors.verticalCenter: parent.verticalCenter; name: "search"; size: 20; color: panel.c.muted }
                TextInput {
                    id: field
                    objectName: "appsField"
                    anchors { left: parent.left; right: clear.left; verticalCenter: parent.verticalCenter; leftMargin: 44; rightMargin: 6 }
                    clip: true
                    font.family: "Schibsted Grotesk"; font.pixelSize: 17; font.weight: Font.Medium
                    color: panel.c.text
                    selectByMouse: true
                    selectionColor: panel.c.action; selectedTextColor: panel.c.actionText
                    Accessible.role: Accessible.EditableText
                    Accessible.name: plume.t.apps_find_label
                    Text {
                        textFormat: Text.PlainText
                        visible: field.text === ""
                        text: plume.t.apps_find
                        font: field.font
                        color: panel.c.muted
                    }
                }
                AbstractButton {
                    id: clear
                    visible: field.text !== ""
                    anchors { right: parent.right; rightMargin: 7; verticalCenter: parent.verticalCenter }
                    width: 32; height: 32
                    hoverEnabled: true
                    focusPolicy: Qt.NoFocus
                    Accessible.name: plume.t.apps_clear
                    onClicked: { field.text = ""; field.forceActiveFocus() }
                    background: Rectangle { radius: 6; color: clear.hovered ? panel.c.hover : "transparent" }
                    contentItem: Item { Icon { anchors.centerIn: parent; name: "close"; size: 16; color: panel.c.muted } }
                }
            }

            Column {
                id: pinned
                visible: apps.row.length > 0 && !panel.query
                x: 14; y: 68
                width: parent.width - 28
                spacing: 2
                Text {
                    textFormat: Text.PlainText
                    leftPadding: 2
                    height: 22
                    text: plume.t.apps_pinned
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold
                    color: "#FFFFFF"
                }
                Flow {
                    id: row
                    width: parent.width
                    readonly property int across: Math.max(1, Math.floor(width / 90))
                    readonly property int cell: Math.floor(width / across)
                    move: Transition { NumberAnimation { properties: "x,y"; duration: 180; easing.type: Easing.OutCubic } }
                    Repeater {
                        model: apps.row
                        delegate: PinTile { required property var modelData; app: modelData; width: row.cell }
                    }
                }
            }
        }

        // ── every app, or what is found ────────────────────────────────────────────────────────────────────
        Flickable {
            id: body
            anchors { top: head.bottom; left: parent.left; right: parent.right; bottom: foot.top }
            contentHeight: (panel.query ? results.implicitHeight : families.implicitHeight) + 28
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: body.contentHeight > body.height + 1 ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }

            Column {
                id: families
                visible: !panel.query
                onImplicitHeightChanged: if (!panel.query && implicitHeight > 0) panel.whole = implicitHeight
                x: 14; y: 14
                width: body.width - 28
                spacing: 14
                Row {
                    id: cards
                    width: parent.width
                    spacing: 12
                    Repeater {
                        model: panel.columns
                        delegate: Column {
                            required property var modelData
                            width: (cards.width - 12 * (panel.columns.length - 1)) / panel.columns.length
                            spacing: 12
                            Repeater {
                                model: parent.modelData
                                delegate: FamilyCard { required property var modelData; group: modelData; width: parent.width }
                            }
                        }
                    }
                }
                Column {
                    width: parent.width
                    spacing: 4
                    Rectangle { width: parent.width; height: 1; color: panel.c.line }
                    Heading_ { topPadding: 6; text: plume.t.apps_other; hint: plume.t.apps_other_browser }
                    Flow {
                        width: parent.width
                        Repeater {
                            model: apps.all.filter(a => a.more)
                            delegate: AppRow { required property var modelData; app: modelData; small: true }
                        }
                    }
                }
            }

            Column {
                id: results
                visible: !!panel.query
                x: 14; y: 14
                width: body.width - 28
                spacing: 2
                Heading_ { visible: panel.found.apps.length > 0; text: plume.t.apps; bottomPadding: 4 }
                Repeater {
                    model: panel.found.apps
                    delegate: AppRow {
                        required property var modelData
                        required property int index
                        app: modelData
                        width: results.width
                        found: true
                        best: index === 0
                        chosen: index === 0 && field.activeFocus
                    }
                }
                Heading_ { visible: panel.found.actions.length > 0; text: plume.t.apps_actions; topPadding: 10; bottomPadding: 4 }
                Repeater {
                    model: panel.found.actions
                    delegate: LineRow {
                        required property var modelData
                        required property int index
                        width: results.width
                        glyph: "plus"; tint: panel.colour(modelData.family)
                        text: modelData.name; side: modelData.app; cloud: !modelData.module
                        chosen: index === 0 && !panel.found.apps.length && field.activeFocus
                        onClicked: panel.act(modelData)
                    }
                }
                Heading_ { text: panel.found.apps.length || panel.found.actions.length ? plume.t.apps_further : plume.t.apps_none; topPadding: 10; bottomPadding: 4 }
                LineRow {
                    width: results.width
                    glyph: "search"; text: plume.t.apps_in_plume; side: KeyNames.keys("Ctrl+K")
                    chosen: !panel.found.apps.length && !panel.found.actions.length && field.activeFocus
                    onClicked: { const q = panel.query; panel.close(); panel.searchRequested(q) }
                }
                LineRow {
                    width: results.width
                    glyph: "ornis"; text: plume.t.ask_ornis
                    onClicked: { const q = panel.query; panel.close(); plume.askOrnis(q) }
                }
                LineRow {
                    width: results.width
                    glyph: "globe"; text: plume.t.apps_web; side: "search.orneos.eu"; cloud: true
                    onClicked: { const q = panel.query; panel.close(); apps.openWeb(q) }
                }
            }
        }

        Rectangle {
            id: foot
            anchors.bottom: parent.bottom
            width: parent.width; height: 38
            bottomLeftRadius: 10; bottomRightRadius: 10
            color: panel.c.card
            Rectangle { width: parent.width; height: 1; color: panel.c.line }
            RowLayout {
                anchors { fill: parent; leftMargin: 16; rightMargin: 16 }
                spacing: 6
                Text {
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    readonly property bool plainText: panel.failed || !panel.at
                    text: panel.failed ? plume.t.apps_refused : panel.at || (apps.touched ? "" : plume.t.apps_hint)
                    font.family: plainText ? "Schibsted Grotesk" : "JetBrains Mono"; font.pixelSize: 13
                    color: panel.failed ? panel.c.danger : plainText ? panel.c.muted : panel.c.text
                    elide: Text.ElideRight
                }
                Key_ { text: "↑" }
                Key_ { text: "↓" }
                Text { textFormat: Text.PlainText; rightPadding: 8; text: plume.t.apps_choose; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: panel.c.muted }
                Key_ { text: KeyNames.keys("Enter") }
                Text { textFormat: Text.PlainText; text: plume.t.apps_open; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: panel.c.muted }
            }
        }

        // the pinned app being dragged along the row
        Rectangle {
            id: ghost
            property var app: null
            visible: app !== null
            z: 5
            width: 44; height: 44; radius: 10
            color: panel.c.card
            opacity: 0.92
            Glyph { anchors.centerIn: parent; app: ghost.app; size: 23 }
        }

        OMenu {
            id: menu
            property var app: null
            readonly property bool pinned: !!app && apps.pins.indexOf(app.key) >= 0
            readonly property int place: app ? apps.row.findIndex(a => a.key === app.key) : -1
            implicitWidth: 240
            OMenuItem { text: plume.t.apps_open_app; iconName: "arrow"; onTriggered: panel.go(menu.app) }
            OMenuItem { visible: menu.app && !panel.onRail(menu.app); text: menu.pinned ? plume.t.apps_unpin : plume.t.apps_pin; iconName: "pushpin"; onTriggered: apps.toggle(menu.app.key) }
            OMenuItem { visible: menu.place > 0; text: plume.t.apps_before; iconName: "chevronLeft"; onTriggered: panel.shift(menu.app, -1) }
            OMenuItem { visible: menu.place >= 0 && menu.place < apps.row.length - 1; text: plume.t.apps_after; iconName: "chevronRight"; onTriggered: panel.shift(menu.app, 1) }
            OMenuItem { visible: menu.app && !menu.app.module; text: plume.t.apps_copy; iconName: "copy"; onTriggered: plume.copyText(menu.app.url) }
        }
    }
    // always one click away already: no pin (Plume's rail does not change)
    function onRail(app) { return !plume.edition && app.module !== "" && app.module !== "photos" }

    // ── pieces ──────────────────────────────────────────────────────────────────────────────────────────────
    // the drawing of an app, the one of the site, in its family's colour (the AI's two stars become its mascot)
    component Glyph: Item {
        id: glyph
        property var app: null
        property real size: 18
        property bool lit: false
        property color tint: app ? panel.colour(app.family) : panel.c.muted
        width: size; height: size
        Icon { visible: !!glyph.app && glyph.app.icon === "ornis"; name: visible ? "ornis" : ""; size: glyph.size; color: glyph.tint; hovered: glyph.lit }
        Image {
            visible: !!glyph.app && glyph.app.icon !== "ornis"
            anchors.fill: parent
            sourceSize: Qt.size(glyph.size, glyph.size)
            source: visible ? "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                                                                               + glyph.app.glyph.replace(/currentColor/g, String(glyph.tint)) + "</svg>") : ""
        }
    }
    component Heading_: Row {
        property string text
        property string hint
        leftPadding: 8
        spacing: 6
        Text { textFormat: Text.PlainText; text: parent.text; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: panel.c.muted }
        Text { textFormat: Text.PlainText; visible: text !== ""; text: parent.hint; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: panel.c.faint }
    }
    component Key_: Rectangle {
        property alias text: key.text
        implicitWidth: Math.max(20, key.implicitWidth + 10); implicitHeight: 20
        radius: 4
        color: panel.c.bg
        border.width: 1; border.color: panel.c.line
        Text { id: key; textFormat: Text.PlainText; anchors.centerIn: parent; font.family: "JetBrains Mono"; font.pixelSize: 11; font.weight: Font.DemiBold; color: panel.c.muted }
    }
    component FamilyCard: Surface {
        id: family
        property string group
        readonly property var list: apps.all.filter(a => a.group === group && !a.more)
        readonly property bool here: list.some(a => a.module && a.module === plume.module)
        height: column.implicitHeight + 16
        radius: 10
        Column {
            id: column
            x: 6; y: 10
            width: parent.width - 12
            Row {
                leftPadding: 8; bottomPadding: 4
                spacing: 8
                Rectangle { width: 9; height: 9; radius: 2; anchors.verticalCenter: title.verticalCenter; color: family.list.length ? panel.colour(family.list[0].family) : panel.c.muted }
                Text { id: title; textFormat: Text.PlainText; text: family.list.length ? family.list[0].groupName : ""; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.DemiBold; color: panel.c.text }
            }
            Repeater {
                model: family.list
                delegate: AppRow { required property var modelData; app: modelData; width: column.width }
            }
        }
    }

    // one app of the list: a click opens it, its pin keeps it at the top
    component AppRow: AbstractButton {
        id: line
        property var app
        property bool small: false               // « Autres apps »: a quiet line
        property bool found: false               // a result: its address too
        property bool best: false                // the first result, large
        property bool chosen: false              // what Enter opens
        readonly property bool goes: true
        readonly property bool here: app.module !== "" && app.module === plume.module
        readonly property bool pinnable: !panel.onRail(app)
        readonly property bool isPinned: apps.pins.indexOf(app.key) >= 0
        readonly property bool lit: hovered || pin.hovered || visualFocus || pin.visualFocus
        implicitWidth: small ? 34 + label.implicitWidth + 34 : 200
        implicitHeight: best ? 66 : small ? 32 : found ? 42 : 36
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: app.name
        Accessible.description: app.module ? "" : plume.t.apps_cloud_hint
        ToolTip.visible: hovered && !app.module && !pin.hovered
        ToolTip.delay: 900
        ToolTip.text: plume.t.apps_cloud_hint
        onClicked: panel.go(app)
        onLitChanged: if (lit) panel.at = app.module ? "" : app.address
        onActiveFocusChanged: if (activeFocus) panel.reveal(line)
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: p => panel.menuFor(line.app, line, p.position) }
        Keys.onMenuPressed: panel.menuFor(app, line, Qt.point(30, height))

        background: Rectangle {
            radius: 7
            color: line.best ? panel.c.card : line.lit ? panel.c.hover : "transparent"
            border.width: line.visualFocus || line.chosen ? 2 : line.best ? 1 : 0
            border.color: line.visualFocus ? panel.c.saffron : line.chosen ? panel.c.action : panel.c.hairline
            Band { visible: line.here; x: -6; anchors { top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 } color: panel.c.saffron }
        }
        contentItem: Item {
            Rectangle {
                id: square
                readonly property int edge: line.best ? 46 : line.small ? 20 : 30
                x: line.best || line.found ? 10 : line.small ? 8 : 6
                anchors.verticalCenter: parent.verticalCenter
                width: edge; height: edge; radius: line.best ? 10 : 7
                color: line.small ? "transparent" : Qt.alpha(panel.colour(line.app.family), theme.dark ? 0.17 : 0.1)
                Glyph { anchors.centerIn: parent; app: line.app; size: line.best ? 25 : line.small ? 17 : 18; lit: line.lit
                        tint: line.small && !line.lit ? panel.c.muted : panel.colour(line.app.family) }
            }
            Column {
                anchors { left: square.right; leftMargin: line.best ? 14 : line.small ? 6 : 10; right: side.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
                spacing: 1
                Text {
                    id: label
                    textFormat: Text.PlainText
                    width: line.small ? implicitWidth : parent.width
                    text: line.app.name
                    font.family: "Schibsted Grotesk"; font.pixelSize: line.best ? 18 : 14
                    font.weight: line.best || line.here ? Font.DemiBold : line.small ? Font.Normal : Font.Medium
                    color: panel.c.text
                    elide: Text.ElideRight
                }
                Text {
                    textFormat: Text.PlainText
                    visible: line.best
                    width: parent.width
                    text: [line.app.more ? plume.t.apps_other : line.app.groupName, line.app.by ? plume.t.apps_by.replace("%1", line.app.by) : "",
                           line.app.module ? "" : plume.t.apps_in_browser].filter(s => s).join(" · ")
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13
                    color: panel.c.muted
                    elide: Text.ElideRight
                }
            }
            Row {
                id: side
                anchors { right: parent.right; rightMargin: line.found ? 44 : 10; verticalCenter: parent.verticalCenter }
                visible: !line.small
                spacing: 8
                Text {
                    textFormat: Text.PlainText
                    visible: line.found && !line.app.module
                    text: line.app.address
                    font.family: "JetBrains Mono"; font.pixelSize: 12
                    color: panel.c.muted
                }
                Icon { visible: !line.app.module && !line.found && !(line.pinnable && line.lit) && !line.isPinned; name: "cloud"; size: 14; color: panel.c.faint }
            }
        }
        AbstractButton {
            id: pin
            visible: line.pinnable && (line.lit || (line.isPinned && !line.small) || line.found)
            anchors { right: parent.right; rightMargin: line.found ? 6 : 2; verticalCenter: parent.verticalCenter }
            width: line.small ? 26 : 32; height: line.small ? 28 : 32
            hoverEnabled: true
            focusPolicy: Qt.TabFocus
            checkable: false
            Accessible.role: Accessible.CheckBox
            Accessible.checked: line.isPinned
            Accessible.name: (line.isPinned ? plume.t.apps_unpin_name : plume.t.apps_pin_name).replace("%1", line.app.name)
            ToolTip.visible: hovered
            ToolTip.delay: 500
            ToolTip.text: line.isPinned ? plume.t.apps_unpin : plume.t.apps_pin
            onClicked: { ToolTip.hide(); apps.toggle(line.app.key) }
            background: Rectangle {
                radius: 6
                color: pin.hovered ? panel.c.card : line.isPinned ? panel.c.tint : line.small ? panel.c.hover : "transparent"
                border.width: pin.visualFocus ? 2 : 0; border.color: panel.c.saffron
            }
            contentItem: Item { Icon { anchors.centerIn: parent; name: "pushpin"; size: 17; filled: false; color: line.isPinned || pin.hovered ? panel.c.action : panel.c.muted } }
        }
    }

    // an action, or a place to search further
    component LineRow: AbstractButton {
        id: other
        property string glyph
        property color tint: panel.c.famTools
        property string side
        property bool cloud: false
        property bool chosen: false
        readonly property bool goes: true
        implicitHeight: 42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        onActiveFocusChanged: if (activeFocus) panel.reveal(other)
        onHoveredChanged: if (hovered) panel.at = ""
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
        background: Rectangle {
            radius: 7
            color: other.hovered || other.visualFocus ? panel.c.hover : "transparent"
            border.width: other.visualFocus || other.chosen ? 2 : 0
            border.color: other.visualFocus ? panel.c.saffron : panel.c.action
        }
        contentItem: RowLayout {
            spacing: 10
            Rectangle {
                Layout.leftMargin: 10
                implicitWidth: 30; implicitHeight: 30; radius: 7
                color: Qt.alpha(other.tint, theme.dark ? 0.17 : 0.1)
                Icon { anchors.centerIn: parent; name: other.glyph; size: 18; color: other.tint; hovered: other.hovered }
            }
            Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: other.text; font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: panel.c.text; elide: Text.ElideRight }
            Text { textFormat: Text.PlainText; Layout.rightMargin: other.cloud ? 0 : 14; text: other.side; font.family: "JetBrains Mono"; font.pixelSize: 12; color: panel.c.muted }
            Icon { Layout.rightMargin: 14; visible: other.cloud; name: "cloud"; size: 14; color: panel.c.faint }
        }
    }

    // a pinned app, white on the blue: dragged along the row, or Ctrl+← / →; Suppr or its cross unpins it
    component PinTile: AbstractButton {
        id: tile
        property var app
        readonly property bool goes: true
        property bool dropBefore: false
        property bool dropAfter: false
        height: 84
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: app.name
        Accessible.description: app.module ? "" : plume.t.apps_cloud_hint
        onHoveredChanged: if (hovered) panel.at = app.module ? "" : app.address
        onActiveFocusChanged: if (activeFocus) panel.at = app.module ? "" : app.address
        onClicked: panel.go(app)
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
        Keys.onDeletePressed: { apps.toggle(app.key); field.forceActiveFocus() }
        Keys.onMenuPressed: panel.menuFor(app, tile, Qt.point(20, height))
        Keys.onPressed: event => {
            if ((event.modifiers & Qt.ControlModifier) && (event.key === Qt.Key_Left || event.key === Qt.Key_Right)) {
                const key = app.key
                panel.shift(app, event.key === Qt.Key_Right ? 1 : -1)
                Qt.callLater(() => { const t = panel.targets(row).find(x => x.app.key === key); if (t) t.forceActiveFocus(Qt.TabFocusReason) })
                event.accepted = true
            }
        }
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: p => panel.menuFor(tile.app, tile, p.position) }
        DragHandler {
            id: hand
            target: null
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            property var over: null
            function mark(on) { if (over) { over.tile.dropBefore = on && !over.after; over.tile.dropAfter = on && over.after } }
            onActiveChanged: {
                if (active) { ghost.app = tile.app; return }
                mark(false)
                ghost.app = null
                const to = over
                over = null
                if (to && to.tile !== tile) apps.move(tile.app.key, to.tile.app.key, to.after)
            }
            onCentroidChanged: {
                if (!active) return
                const p = tile.mapToItem(content, centroid.position.x, centroid.position.y)
                ghost.x = p.x + 10; ghost.y = p.y - 20
                mark(false)
                const inRow = tile.mapToItem(row, centroid.position.x, centroid.position.y)
                over = null
                if (inRow.y > -30 && inRow.y < row.height + 30)
                    for (const t of panel.targets(row))
                        if (inRow.x >= t.x && inRow.x < t.x + t.width && inRow.y >= t.y - 30 && inRow.y < t.y + t.height + 30)
                            over = { tile: t, after: inRow.x > t.x + t.width / 2 }
                mark(true)
            }
        }
        background: Rectangle {
            radius: 8
            color: tile.hovered || tile.visualFocus ? "#21FFFFFF" : "transparent"
            border.width: tile.visualFocus ? 2 : 0; border.color: panel.c.saffron
            Rectangle { visible: tile.dropBefore || tile.dropAfter; x: tile.dropAfter ? parent.width - 2 : -1; y: 6; width: 3; height: parent.height - 12; radius: 1.5; color: panel.c.saffron }
        }
        contentItem: Item {
            Rectangle {
                id: white
                anchors.horizontalCenter: parent.horizontalCenter
                y: tile.hovered ? 6 : 8
                Behavior on y { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
                width: 44; height: 44; radius: 10
                color: panel.c.card
                border.width: tile.app.module && tile.app.module === plume.module ? 2 : 0
                border.color: panel.c.saffron
                Glyph { anchors.centerIn: parent; app: tile.app; size: 23; lit: tile.hovered }
            }
            Text {
                textFormat: Text.PlainText
                anchors { top: parent.top; topMargin: 58; horizontalCenter: parent.horizontalCenter }
                width: parent.width - 4
                horizontalAlignment: Text.AlignHCenter
                text: tile.app.short
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                color: "#FFFFFF"
                elide: Text.ElideRight
            }
        }
        AbstractButton {
            id: cross
            visible: tile.hovered || hovered
            x: tile.width / 2 + 11; y: 1
            width: 22; height: 22
            hoverEnabled: true
            focusPolicy: Qt.NoFocus
            Accessible.name: plume.t.apps_unpin_name.replace("%1", tile.app.name)
            ToolTip.visible: hovered; ToolTip.delay: 500; ToolTip.text: plume.t.apps_unpin
            onClicked: apps.toggle(tile.app.key)
            background: Rectangle { radius: 11; color: cross.hovered ? "#C8381E" : "#0F2440"; border.width: 2; border.color: "#002FA7" }
            contentItem: Item { Icon { anchors.centerIn: parent; name: "close"; size: 11; color: "#FFFFFF" } }
        }
    }
}
