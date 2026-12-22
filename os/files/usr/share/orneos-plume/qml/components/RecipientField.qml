// Addresses as chips, typed or picked from the contacts. Enter, Tab, comma or semicolon adds (the
// highlighted suggestion first); ↑ ↓ move in the suggestions; Backspace on an empty field removes the
// last one. Picking a suggestion with the mouse keeps the focus in the field. A list pasted (« a@x.fr, Jean
// <b@y.fr>; c@z.fr ») becomes as many chips. A double click on a chip puts it back in the field to correct it;
// a chip dragged onto another recipient field (À, Cc, Cci) moves there. A chip says the name of someone known,
// its address on hover; what is typed and is no address stays in the field, in red once left.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

FocusScope {
    id: field
    property var addresses: []
    property string placeholder
    property string label                  // read by a screen reader (« À », « Cc »)
    readonly property var c: theme.c
    property var hits: []
    property int highlighted: 0
    property bool bad: false              // left with something that is not an address
    readonly property string typed: input.text.trim()
    // the names of the people known, by address; two addresses of one person keep their addresses, to tell them apart
    readonly property var names: {
        const found = {}, count = {}
        for (const a of addresses) {
            const name = people.nameOf(a)
            found[a] = name
            count[name] = (count[name] || 0) + 1
        }
        for (const a in found)
            if (count[found[a]] > 1) found[a] = ""
        return found
    }
    function takeFocus() { input.forceActiveFocus() }
    readonly property var addressPattern: /[^\s<>,;"'()\[\]]+@[^\s<>,;"'()\[\]]+\.[^\s<>,;"'()\[\].]{2,}/g
    implicitHeight: Math.max(38, flow.implicitHeight + 8)

    function remove(address) {
        addresses = addresses.filter(a => a.toLowerCase() !== String(address).toLowerCase())
    }
    // a list pasted or typed with its separators: every address of it at once, the rest stays to be typed
    function absorb() {
        const typed = input.text
        if (!/[,;\n]/.test(typed) && (typed.match(/@/g) || []).length < 2)
            return false
        const found = typed.match(addressPattern)
        if (!found)
            return false
        // an address mistyped in the list stays in the field, to be corrected: never left out in silence
        const rest = typed.replace(addressPattern, " ").split(/[,;\n]+/).map(x => x.replace(/[<>"]/g, " ").trim()).filter(x => x.indexOf("@") >= 0)
        add(found.join(","))
        input.text = rest.join(", ")
        field.bad = rest.length > 0
        return true
    }
    // a chip back in the field, to correct it
    function edit(index) {
        const address = addresses[index]
        const l = addresses.slice(); l.splice(index, 1); addresses = l
        input.text = address
        input.forceActiveFocus()
        input.cursorPosition = input.text.length
    }

    function add(text) {
        const parts = String(text).split(/[,;\s]+/).map(x => x.trim().replace(/^<|>$/g, "")).filter(x => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(x))
        if (!parts.length)
            return false
        let list = addresses.slice()
        for (const p of parts)
            if (list.map(a => a.toLowerCase()).indexOf(p.toLowerCase()) === -1)
                list.push(p)
        addresses = list
        input.text = ""
        return true
    }
    // what is typed becomes a chip only when it is an address: a name half typed stays in the field
    function commit() { if (input.text.trim()) add(input.text) }
    // what is typed but not yet an address (kept with the rest, without touching the field)
    function pending() { return input.text.trim() ? [input.text.trim()] : [] }
    // the suggestions open or change under a mouse that does not move: only a real move of it chooses one
    property point pointer: Qt.point(-1, -1)
    function pointed(index, p) {
        const moved = pointer.x >= 0 && (Math.abs(p.x - pointer.x) > 1 || Math.abs(p.y - pointer.y) > 1)
        pointer = Qt.point(p.x, p.y)
        if (moved) highlighted = index
    }
    function pick(index) {
        if (index >= 0 && index < hits.length)
            add(hits[index].email)
        input.forceActiveFocus()
    }
    function refresh() {
        const typed = input.text.trim()
        const taken = addresses.map(a => a.toLowerCase())
        hits = typed ? Array.from(people.suggest(typed)).filter(h => taken.indexOf(String(h.email).toLowerCase()) === -1) : []
        highlighted = 0
        if (hits.length && input.activeFocus) {
            if (!suggestions.opened) pointer = Qt.point(-1, -1)
            suggestions.open()
        }
        else
            suggestions.close()
    }

    // a chip of another recipient field dropped here: it moves
    DropArea {
        anchors.fill: parent
        keys: ["orneos-recipient"]
        onDropped: drop => {
            const chip = drop.source
            if (!chip || chip.owner === field)
                return
            field.add(chip.address)
            chip.owner.remove(chip.address)
            drop.accept()
        }
        Rectangle { anchors.fill: parent; radius: 8; color: "transparent"; border.width: parent.containsDrag ? 2 : 0; border.color: field.c.accent }
    }

    Flow {
        id: flow
        anchors.left: parent.left; anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: 6
        Repeater {
            id: chips
            model: field.addresses
            Rectangle {
                id: chip
                required property string modelData
                required property int index
                readonly property string address: modelData
                readonly property var owner: field
                height: 28; radius: 14
                width: chipRow.implicitWidth + 14
                color: drag.active ? field.c.tint : field.c.hover
                border.width: drag.active ? 1 : 0; border.color: field.c.accent
                Drag.active: drag.active
                Drag.keys: ["orneos-recipient"]
                Drag.hotSpot.x: width / 2; Drag.hotSpot.y: height / 2
                ToolTip.visible: chipHover.hovered && !drag.active
                ToolTip.delay: 700
                ToolTip.text: (field.names[address] ? address + "\n" : "") + plume.t.recipient_chip_tip
                Accessible.role: Accessible.StaticText
                Accessible.name: (field.names[address] ? field.names[address] + ", " : "") + address
                HoverHandler { id: chipHover; cursorShape: drag.active ? Qt.ClosedHandCursor : Qt.PointingHandCursor }
                TapHandler { onDoubleTapped: field.edit(chip.index) }
                DragHandler {
                    id: drag
                    property point home
                    onActiveChanged: {
                        if (active) {
                            home = Qt.point(chip.x, chip.y)
                            return
                        }
                        const target = chip.Drag.target
                        chip.Drag.drop()
                        chip.x = home.x; chip.y = home.y
                        if (!target)
                            flow.forceLayout()
                    }
                }
                // above everything while it moves (it can cross to another field)
                states: State {
                    when: drag.active
                    ParentChange { target: chip; parent: field.Window.contentItem }
                    PropertyChanges { chip.z: 1000 }
                }
                Row {
                    id: chipRow
                    anchors.centerIn: parent
                    spacing: 4
                    Text { textFormat: Text.PlainText; anchors.verticalCenter: parent.verticalCenter; text: field.names[chip.address] || chip.address; width: Math.min(implicitWidth, Math.max(80, flow.width - 48)); elide: Text.ElideMiddle; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: field.c.text }
                    OButton {
                        anchors.verticalCenter: parent.verticalCenter
                        kind: "quiet"; iconName: "close"; iconSize: 11; height_: 18; implicitWidth: 18
                        focusPolicy: Qt.NoFocus
                        tip: plume.t.remove_recipient
                        onClicked: { const l = field.addresses.slice(); l.splice(index, 1); field.addresses = l }
                    }
                }
            }
        }
        TextField {
            id: input
            focus: true
            // what is left of the line of the last chip, the whole next line when that is too little for what is typed
            readonly property real room: {
                let x = 0
                for (let i = 0; i < chips.count; i++) {
                    const chip = chips.itemAt(i)
                    if (!chip) continue
                    if (x > 0 && x + chip.width > flow.width) x = 0
                    x += chip.width + flow.spacing
                }
                return Math.floor(flow.width - x) - 1
            }
            width: room >= Math.max(130, contentWidth + 16) ? room : Math.max(130, flow.width - 1)
            height: 30
            leftPadding: 2
            placeholderText: field.addresses.length ? "" : field.placeholder
            placeholderTextColor: field.c.muted
            color: field.bad ? field.c.danger : field.c.text
            Accessible.name: field.label || field.placeholder
            font.family: "Schibsted Grotesk"; font.pixelSize: 15
            background: null
            selectByMouse: true
            onTextChanged: { field.bad = false; if (!field.absorb()) field.refresh() }
            onAccepted: {
                if (suggestions.opened && field.hits.length)
                    field.pick(field.highlighted)
                else
                    field.commit()
            }
            onActiveFocusChanged: {
                if (activeFocus)
                    return
                // the click on a suggestion takes the focus for a moment: let it land first
                Qt.callLater(() => {
                    if (!input.activeFocus) {
                        suggestions.close()
                        field.commit()
                        field.bad = input.text.trim() !== ""
                    }
                })
            }
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Comma || event.key === Qt.Key_Semicolon) {
                    if (suggestions.opened && field.hits.length) field.pick(field.highlighted)
                    else field.commit()
                    event.accepted = true
                } else if (event.key === Qt.Key_Tab && suggestions.opened && field.hits.length) {
                    field.pick(field.highlighted); event.accepted = true
                } else if (event.key === Qt.Key_Down && suggestions.opened) {
                    field.highlighted = Math.min(field.hits.length - 1, field.highlighted + 1); event.accepted = true
                } else if (event.key === Qt.Key_Up && suggestions.opened) {
                    field.highlighted = Math.max(0, field.highlighted - 1); event.accepted = true
                } else if (event.key === Qt.Key_Escape && suggestions.opened) {
                    suggestions.close(); event.accepted = true
                } else if (event.key === Qt.Key_Backspace && text === "" && field.addresses.length) {
                    field.addresses = field.addresses.slice(0, -1); event.accepted = true
                }
            }
            Popup {
                id: suggestions
                y: input.height + 4
                width: Math.min(380, Math.max(300, flow.width))
                padding: 4
                margins: 8
                closePolicy: Popup.NoAutoClose      // opened and closed by the field only
                focus: false
                background: Rectangle { radius: 10; color: field.c.overlay; border.width: 1; border.color: field.c.overlayLine }
                contentItem: Column {
                    Repeater {
                        model: field.hits
                        AbstractButton {
                            id: hit
                            required property var modelData
                            required property int index
                            readonly property bool current: index === field.highlighted
                            readonly property bool other: !!modelData.other
                            width: suggestions.availableWidth; height: other ? 30 : 44
                            hoverEnabled: true
                            focusPolicy: Qt.NoFocus
                            Accessible.name: modelData.name + " " + modelData.email
                            HoverHandler { onPointChanged: field.pointed(hit.index, point.scenePosition) }
                            onClicked: field.pick(index)
                            background: Rectangle { radius: 6; color: hit.current ? field.c.hover : "transparent" }
                            contentItem: RowLayout {
                                spacing: 10
                                Rectangle {
                                    Layout.leftMargin: 8
                                    opacity: hit.other ? 0 : 1          // another address of the person above
                                    implicitWidth: 28; implicitHeight: hit.other ? 1 : 28; radius: 14; color: field.c.tint
                                    Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: hit.modelData.initials; font.family: "Schibsted Grotesk"; font.pixelSize: 11; font.weight: Font.DemiBold; color: field.c.tintText }
                                }
                                Column {
                                    Layout.fillWidth: true
                                    Text { textFormat: Text.PlainText; visible: !hit.other; width: parent.width; text: hit.modelData.name || hit.modelData.email; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: field.c.text }
                                    Text {
                                        textFormat: Text.PlainText
                                        width: parent.width
                                        visible: !!hit.modelData.name || hit.other
                                        text: hit.modelData.email
                                        elide: Text.ElideRight
                                        font.family: "Schibsted Grotesk"; font.pixelSize: 12; color: field.c.muted
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
