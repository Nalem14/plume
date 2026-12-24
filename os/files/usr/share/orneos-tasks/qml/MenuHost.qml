// Every menu of Tâches: its lines come from the engine (tasks.menu), a line may open another menu in its place (‹ goes back).
// The keyboard drives it: ↑ ↓, Début, Fin, a letter, Entrée, → and ← for the menu inside, Échap.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "components/keys.js" as KeyNames

Popup {
    id: host
    property var stack: []                // [{name, args, items, at}]
    readonly property var here: stack.length ? stack[stack.length - 1] : ({ items: [] })
    property int at: -1                   // the line of the keyboard
    property bool byKeys: false
    property var chosen: null             // a line with a value: given back to who asked
    property var under: null
    property var before: null             // who had the keyboard: it gets it back
    property bool passive: false          // it helps the typing: the field keeps the keyboard
    readonly property var usable: here.items.map((x, i) => x.sep || x.head || x.off ? -1 : i).filter(i => i >= 0)
    width: 288; padding: 6; margins: 8
    focus: !passive
    closePolicy: passive ? Popup.CloseOnPressOutside : Popup.CloseOnEscape | Popup.CloseOnPressOutside
    parent: Overlay.overlay

    function show(name, args, item, point, then, keys) { showItems(tasks.menu(name, args), item, point, then, keys, name, args) }
    function showItems(items, item, point, then, keys, name, args) {
        if (!items || !items.length) { close(); return }
        passive = keys === "passive"
        chosen = then || null
        under = item || null
        stack = [{ name: name || "", args: args || [], items: items }]
        byKeys = !!keys; at = keys ? (usable.length ? usable[0] : -1) : -1
        const p = point ? item.mapToItem(parent, point.x, point.y) : item ? item.mapToItem(parent, 0, item.height + 4) : Qt.point(40, 40)
        x = item && !point && p.x + width > parent.width - 8 ? item.mapToItem(parent, item.width, 0).x - width : p.x
        const h = Math.min(list.contentHeight + 12, 452)
        y = p.y + h > parent.height - 8 && item && !point ? Math.max(8, item.mapToItem(parent, 0, 0).y - h - 4) : p.y
        if (!opened) before = win.Window.activeFocusItem
        open()
        if (!passive) list.forceActiveFocus()
    }
    function into(x) { stack = stack.concat([{ name: x.menu[0], args: x.menu[1], items: tasks.menu(x.menu[0], x.menu[1]) }]); at = byKeys && usable.length ? usable[0] : -1; list.contentY = 0 }
    function out() { if (stack.length > 1) { stack = stack.slice(0, -1); at = byKeys && usable.length ? usable[0] : -1 } }
    function run(x) {
        if (!x || x.off || x.sep || x.head) return
        if (x.menu) { into(x); return }
        const then = chosen
        if (x.stay) {                      // several can be chosen: the menu stays, read again
            tasks.act(x.do[0], x.do[1])
            const was = at
            stack = stack.slice(0, -1).concat([Object.assign({}, here, { items: tasks.menu(here.name, here.args) })])
            at = was
            return
        }
        close()
        if (x.do && x.do[0]) tasks.act(x.do[0], x.do[1])
        else if (x.fn) x.fn()
        else if (x.value !== undefined && then) then(x.value)
    }
    function step(d) {
        byKeys = true
        if (!usable.length) return
        const i = usable.indexOf(at)
        at = usable[i < 0 ? (d > 0 ? 0 : usable.length - 1) : (i + d + usable.length) % usable.length]
        list.positionViewAtIndex(at, ListView.Contain)
    }
    function enter_() { if (at >= 0) run(here.items[at]) }
    // what the line did may have put the keyboard elsewhere already (a window, a field): it stays there
    onClosed: {
        const now = win.Window.activeFocusItem, root = win.Window.contentItem, back = before
        stack = []; before = null
        if (passive || now && now !== list && now !== root && now.parent !== root) return
        if (back && back !== list && back.visible && back.enabled) back.forceActiveFocus(); else win.takeFocus()
    }

    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 110 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 80 } }
    background: Item {
        RectangularShadow { anchors.fill: sheet; radius: 10; blur: 28; offset.y: 10; color: theme.c.shadow }
        Rectangle { id: sheet; anchors.fill: parent; radius: 10; color: theme.c.overlay; border.width: 1; border.color: theme.c.overlayLine }
    }
    contentItem: ListView {
        id: list
        implicitHeight: Math.min(contentHeight, Math.max(320, Math.min(620, (host.parent ? host.parent.height : 600) * 0.72)))
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        header: AbstractButton {
            visible: host.stack.length > 1
            width: list.width; height: visible ? 34 : 0
            focusPolicy: Qt.NoFocus
            hoverEnabled: true
            onClicked: host.out()
            background: Rectangle { radius: 6; color: parent.hovered ? theme.c.hover : "transparent" }
            contentItem: RowLayout {
                spacing: 10
                Icon { Layout.leftMargin: 10; name: "chevronLeft"; size: 16; color: theme.c.muted }
                Say { Layout.fillWidth: true; text: app.words.goBack; color: theme.c.muted; font.weight: Font.DemiBold; font.pixelSize: 13 }
            }
        }
        model: host.here.items
        delegate: AbstractButton {
            id: item
            required property var modelData
            required property int index
            readonly property var x_: modelData
            readonly property color tone: x_.danger ? theme.c.danger : theme.c.text
            width: list.width
            height: x_.sep ? 13 : x_.head ? 28 : x_.sub ? 50 : 36
            enabled: !x_.sep && !x_.head && !x_.off
            hoverEnabled: true
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.MenuItem
            Accessible.name: x_.label || x_.head || ""
            onClicked: host.run(x_)
            onHoveredChanged: if (hovered) { host.byKeys = false; host.at = index }
            background: Rectangle { radius: 6; color: host.at === item.index && item.enabled ? theme.c.hover : "transparent" }
            contentItem: Item {
                Rectangle { visible: !!item.x_.sep; anchors.centerIn: parent; width: parent.width - 8; height: 1; color: theme.c.hairline }
                Say { visible: !!item.x_.head; x: 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 20; text: item.x_.head || ""; font.pixelSize: 13; font.weight: Font.DemiBold; color: theme.c.muted }
                RowLayout {
                    visible: !item.x_.sep && !item.x_.head
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                    spacing: 11
                    opacity: item.x_.off ? 0.5 : 1
                    Item {
                        implicitWidth: 18; implicitHeight: 18
                        Icon { anchors.centerIn: parent; visible: !!item.x_.icon; name: item.x_.icon || ""; size: 18; hovered: item.hovered; color: item.x_.danger ? theme.c.danger : theme.c.muted }
                        Rectangle { anchors.centerIn: parent; visible: !!item.x_.dot && !item.x_.icon; width: 11; height: 11; radius: 3; color: item.x_.dot || "transparent" }
                        Avatar { anchors.centerIn: parent; visible: !!item.x_.who; who: item.x_.who || ({}); size: 19; named: false }
                    }
                    Column {
                        Layout.fillWidth: true
                        Say { width: parent.width; text: item.x_.label || ""; font.pixelSize: 14; font.strikeout: !!item.x_.done; color: item.x_.done ? theme.c.muted : item.tone }
                        Say { width: parent.width; visible: text !== ""; text: item.x_.sub || ""; font.pixelSize: 13; color: theme.c.muted }
                    }
                    Say { visible: text !== ""; text: KeyNames.keys(item.x_.key || ""); font.family: "JetBrains Mono"; font.pixelSize: 11; color: theme.c.muted }
                    Icon { visible: !!item.x_.checked; name: "check"; size: 17; color: theme.c.action }
                    Icon { visible: !!item.x_.menu; name: "chevronRight"; size: 15; color: theme.c.muted }
                }
            }
        }
        Keys.onPressed: event => {
            const k = event.key
            if (k === Qt.Key_Down || k === Qt.Key_Tab) host.step(1)
            else if (k === Qt.Key_Up || k === Qt.Key_Backtab) host.step(-1)
            else if (k === Qt.Key_Home) { host.at = -1; host.step(1) }
            else if (k === Qt.Key_End) { host.at = -1; host.step(-1) }
            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) host.enter_()
            else if (k === Qt.Key_Right) { if (host.at >= 0 && host.here.items[host.at].menu) host.enter_() }
            else if (k === Qt.Key_Left && host.stack.length > 1) host.out()
            else if (k === Qt.Key_Escape) host.close()
            else if (event.text > " " && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier))) {
                const f = event.text.toLowerCase(), n = host.usable.length, from = host.usable.indexOf(host.at)
                for (let i = 1; i <= n; ++i) {
                    const j = host.usable[(from + i + n) % n]
                    if (String(host.here.items[j].label || "").toLowerCase().startsWith(f)) { host.byKeys = true; host.at = j; list.positionViewAtIndex(j, ListView.Contain); break }
                }
            } else return
            event.accepted = true
        }
        ScrollBar.vertical: ScrollBar { policy: list.contentHeight > list.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
    }
}
