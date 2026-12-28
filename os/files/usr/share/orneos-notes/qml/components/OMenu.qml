// Ornis popup menu: an overlay card (the only place with a shadow), optional heading, then OMenuItems.
// It takes the keyboard while it is open and gives it back where it was: ↑ ↓ (or Tab), Début, Fin, a letter, Entrée or
// Espace, Échap. Opened from the keyboard, its first line is already lit. keepFocus: true leaves the keyboard to the field
// under it (a menu that only helps the typing). A second click on what opened it closes it.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects

Popup {
    id: menu
    property string heading
    property string subheading
    default property alias items: list.data
    readonly property var c: theme.c
    property bool keepFocus: false
    property Item before                // what had the keyboard when it opened
    property var current: null          // the line of the keyboard
    property bool byKeys: false         // the keyboard moved last: the pointer, still, lights nothing
    property var last: ({ at: 0 })      // where and when it closed by itself (a click outside)

    padding: 6
    implicitWidth: 264
    margins: 8                          // always inside the window, even opened near its edge
    property int maxListHeight: 440     // longer lists (folders) scroll
    // items made by a Repeater only exist once built, some once the menu is open (a model that waits for it): each is
    // linked to this menu, else choosing it would leave the menu open (26/12)
    function link() {
        for (let i = 0; i < list.children.length; ++i)
            if (list.children[i].hasOwnProperty("menu") && list.children[i].menu !== menu)
                list.children[i].menu = menu
    }
    onAboutToShow: {
        link()
        // the press on its own button closed it, the click that follows would open it again
        if (Date.now() - last.at < 350 && last.parent === parent && last.x === x && last.y === y) {
            last = ({ at: 0 })
            Qt.callLater(menu.close)
            return
        }
        current = null
        flick.contentY = 0
        before = parent && parent.Window ? parent.Window.activeFocusItem : null
        byKeys = !!before && before.visualFocus === true
        if (!keepFocus)
            Qt.callLater(takeKeys)
    }
    onAboutToHide: {
        last = ({ at: Date.now(), parent: parent, x: x, y: y })
        giveBack()
        fading = parent && parent.Window ? { had: null, now: parent.Window.activeFocusItem, at: 0 } : null
    }
    function takeKeys() {
        if (!visible)
            return
        // a menu with a field of its own (a filter): the field has it
        if (!keys.holds(keys.Window.activeFocusItem))
            keys.forceActiveFocus(Qt.PopupFocusReason)
        if (byKeys)
            step(1)
    }
    function giveBack() {
        if (before && keys.holds(keys.Window.activeFocusItem))
            before.forceActiveFocus(Qt.PopupFocusReason)
        before = null
    }
    // once faded, Qt gives the keyboard to the page, even to a field nobody sees, though a card or a dialog has it by then
    // (28/12: Échap no longer closed the card of an event). What had it just before that has it again.
    property var fading: null            // {had, now, at}: who has the keyboard while it fades
    Connections {
        target: menu.fading && menu.parent ? menu.parent.Window.window : null
        function onActiveFocusItemChanged() {
            const f = menu.fading, t = Date.now()
            if (!f) return
            if (t - f.at > 30) f.had = f.now
            f.at = t
            f.now = menu.parent.Window.activeFocusItem
        }
    }
    onClosed: {
        const f = fading
        fading = null
        if (f && f.had && f.had !== f.now && f.had.visible && Date.now() - f.at < 30)
            f.had.forceActiveFocus(Qt.PopupFocusReason)
    }
    // a line was chosen: the keyboard goes back first, so that what the line opens or edits keeps it
    function done() {
        giveBack()
        close()
        last = ({ at: 0 })
    }
    // the lines that can be chosen, OMenuItems or buttons of the menu's own
    function lines() {
        const out = []
        for (let i = 0; i < list.children.length; ++i) {
            const it = list.children[i]
            if (it.visible && it.enabled && it.height > 0 && typeof it.clicked === "function" && it.down !== undefined)
                out.push(it)
        }
        return out
    }
    function light(item) {
        byKeys = true
        current = item
        if (!item)
            return
        const top = item.mapToItem(list, 0, 0).y
        if (top < flick.contentY)
            flick.contentY = Math.max(0, top - 4)
        else if (top + item.height > flick.contentY + flick.height)
            flick.contentY = top + item.height - flick.height
        if (item.text)
            keys.Accessible.announce(item.text)
    }
    function step(by) {
        const all = lines()
        if (!all.length)
            return
        const at = all.indexOf(current)
        light(all[at < 0 ? (by > 0 ? 0 : all.length - 1) : (at + by + all.length) % all.length])
    }
    function plain(text) { return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
    function letter(ch) {
        const all = lines()
        const from = all.indexOf(current) + 1
        for (let i = 0; i < all.length; ++i) {
            const it = all[(from + i) % all.length]
            if (plain(it.text).startsWith(plain(ch))) { light(it); return }
        }
    }
    function typed(event) { return event.text.length === 1 && event.text > " " && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)) }
    function key(event) {
        switch (event.key) {
        case Qt.Key_Down: case Qt.Key_Tab: step(1); break
        case Qt.Key_Up: case Qt.Key_Backtab: step(-1); break
        case Qt.Key_Home: case Qt.Key_PageUp: light(lines()[0] || null); break
        case Qt.Key_End: case Qt.Key_PageDown: light(lines().slice(-1)[0] || null); break
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space:
            if (current) current.clicked()
            break
        case Qt.Key_Escape: done(); break
        default:
            if (!typed(event)) return
            letter(event.text)
        }
        event.accepted = true
    }

    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 120; easing.type: Easing.OutCubic } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 100 } }

    background: Item {
        RectangularShadow {
            anchors.fill: card
            radius: card.radius
            blur: 28; offset.y: 10
            color: menu.c.shadow
        }
        Rectangle {
            id: card
            anchors.fill: parent
            radius: 10
            color: menu.c.overlay
            border.width: 1; border.color: menu.c.overlayLine
        }
    }

    contentItem: Column {
        id: keys
        spacing: 0
        Accessible.role: Accessible.PopupMenu
        Accessible.name: menu.heading
        function holds(item) {
            for (let it = item; it; it = it.parent)
                if (it === keys) return true
            return false
        }
        // the keys of the page under it (A archives, Suppr deletes…) are not for the page while a menu is open
        Keys.onShortcutOverride: event => {
            event.accepted = menu.typed(event) || [Qt.Key_Down, Qt.Key_Up, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown,
                Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Delete].indexOf(event.key) >= 0
        }
        Keys.onPressed: event => menu.key(event)
        HoverHandler {
            property point at
            onPointChanged: {
                const p = point.scenePosition
                if (menu.byKeys && at.x >= 0 && (Math.abs(p.x - at.x) > 1 || Math.abs(p.y - at.y) > 1)) { menu.byKeys = false; menu.current = null }
                at = Qt.point(p.x, p.y)
            }
        }
        Column {
            visible: menu.heading !== ""
            width: parent.width
            topPadding: 8; bottomPadding: 10; leftPadding: 10; rightPadding: 10
            spacing: 2
            Text {
                textFormat: Text.PlainText
                width: parent.width - 20
                text: menu.heading
                font.family: "Schibsted Grotesk"; font.pixelSize: 15; font.weight: Font.DemiBold
                color: menu.c.text; elide: Text.ElideRight
            }
            Text {
                textFormat: Text.PlainText
                visible: menu.subheading !== ""
                width: parent.width - 20
                text: menu.subheading
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: menu.c.muted; elide: Text.ElideRight
            }
        }
        Rectangle { visible: menu.heading !== ""; width: parent.width; height: 1; color: menu.c.hairline }
        Item { visible: menu.heading !== ""; width: 1; height: 6 }
        Flickable {
            id: flick
            width: parent.width
            height: Math.min(list.implicitHeight, menu.maxListHeight)
            contentHeight: list.implicitHeight
            interactive: contentHeight > height
            boundsBehavior: Flickable.StopAtBounds
            clip: interactive
            ScrollBar.vertical: ScrollBar { policy: parent.interactive ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
            Rectangle {                  // the line of the keyboard, under the text of the item
                visible: menu.current !== null && menu.current.visible
                y: menu.current ? menu.current.y : 0
                width: parent.width; height: menu.current ? menu.current.height : 0
                radius: 6
                color: menu.c.hover
                border.width: 1; border.color: menu.c.accentLine
            }
            Column {
                id: list
                width: parent.width
                onChildrenChanged: if (menu.visible) menu.link()
            }
        }
    }
}
