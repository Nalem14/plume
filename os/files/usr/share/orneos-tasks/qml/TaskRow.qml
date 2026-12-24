// A task as a line (or one of its steps, indented under it): its box, title and what matters at a glance; on hover the timer,
// tomorrow, the date and the menu. A click opens its card, Ctrl or Maj picks several, it is dragged anywhere.
import QtQuick
import QtQuick.Controls
import "components"
import "look.js" as Look

Item {
    id: line
    property var row: ({})
    property bool first: false
    property bool last: false
    property bool inCard: false                                          // a step, in its task's card
    readonly property bool sub: row.k === "sub"
    readonly property bool sel: tasks.sel === row.key && !inCard
    readonly property bool picked: tasks.picked.indexOf(row.key) >= 0
    readonly property bool lit: hover.hovered || (win.cur === row.key && win.byKeys)
    readonly property bool working: !!row.timer && row.timer.mine
    property bool over: false                                            // a task held above: it would become a step
    implicitHeight: sub ? (inCard ? 36 : 34) : 58
    objectName: "row:" + (row.key || "")
    Accessible.role: Accessible.ListItem
    Accessible.name: row.title || ""

    HoverHandler { id: hover }
    Rectangle {
        anchors.fill: parent
        topLeftRadius: line.first ? 9 : 0; topRightRadius: topLeftRadius
        bottomLeftRadius: line.last ? 9 : 0; bottomRightRadius: bottomLeftRadius
        color: line.over || line.sel || line.picked ? theme.c.tint
             : line.sub && !line.inCard ? Look.mix(theme.c.chrome, theme.c.card, line.lit ? 0.75 : 0.45)
             : line.lit && !line.inCard ? Look.mix(theme.c.text, theme.c.card, 0.03) : line.inCard ? "transparent" : theme.c.card
        Behavior on color { ColorAnimation { duration: 90 } }
        Rectangle { visible: line.picked; width: 3; height: parent.height; color: theme.c.action }
        Rectangle {                                                       // the keyboard is here
            anchors.fill: parent; anchors.margins: 2; radius: 7; color: "transparent"
            visible: line.over || win.cur === line.row.key && win.byKeys
            border.width: 2; border.color: line.over ? theme.c.action : theme.c.saffron
        }
    }
    Item {
        id: body
        anchors.fill: parent
        opacity: win.dragged.indexOf(line.row.key) >= 0 ? 0.35 : 1
        // ticked: struck, then it leaves
        states: State {
            when: !!line.row.leaving
            PropertyChanges { body.opacity: 0; body.x: 24 }
        }
        transitions: Transition {
            to: "*"; from: ""
            SequentialAnimation {
                PauseAnimation { duration: 400 }
                NumberAnimation { properties: "opacity,x"; duration: 240; easing.type: Easing.InCubic }
            }
        }

        DragSource {
            key: line.row.key || ""; on: !!line.row.edit; hovered: hover.hovered
            onClicked: win.clicked(line.row.key, line.inCard)
            onDoubled: if (line.row.edit) win.editTitle(line.row.key)
            onAsked: (x, y) => win.taskMenu(line.row.key, line, x, y)
        }

        Tick {
            id: box
            x: line.inCard ? 0 : line.sub ? 50 + (line.row.depth - 1) * 24 : 14
            anchors.verticalCenter: parent.verticalCenter
            row: line.row
            size: line.sub ? (line.inCard ? 21 : 19) : 24
        }
        Column {
            id: words
            visible: !line.sub
            anchors.left: box.right; anchors.leftMargin: 12
            anchors.right: tools.left; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            spacing: 1
            Row {
                width: parent.width
                spacing: 5
                Icon { id: pin; anchors.verticalCenter: parent.verticalCenter; visible: !!line.row.pinned; name: "pushpin"; size: 14; color: theme.c.famOrganize }
                Say { id: mark; visible: !!line.row.mid; text: "!!"; font.family: "JetBrains Mono"; font.pixelSize: 13; font.weight: Font.DemiBold; color: theme.c.famOrganize; height: 22; verticalAlignment: Text.AlignVCenter }
                Title { width: Math.min(implicitWidth, words.width - (pin.visible ? 19 : 0) - (mark.visible ? mark.width + 5 : 0)); row: line.row }
            }
            Meta { width: parent.width; row: line.row }
        }
        Title {
            visible: line.sub
            anchors.left: box.right; anchors.leftMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, line.width - box.x - box.width - 24 - (subMeta.visible ? Math.min(subMeta.implicitWidth, line.width * 0.4) + 10 : 0))
            row: line.row; size: 14
        }
        Meta {
            id: subMeta
            visible: line.sub && (running || (line.row.meta || []).length > 0 || !!line.row.minutes)
            anchors.right: parent.right; anchors.rightMargin: line.inCard ? 0 : 14
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, line.width * 0.4)
            row: line.row; small: true; oneLine: true
        }

        Row {
            id: tools
            visible: !line.sub
            anchors.right: parent.right; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            spacing: 0
            readonly property bool can: !!line.row.edit && !line.row.closed && !line.row.leaving
            Avatar { visible: !!line.row.who; who: line.row.who || ({}); size: 26; anchors.verticalCenter: parent.verticalCenter }
            Item { visible: !!line.row.who; width: 6; height: 1 }
            IconBtn {
                visible: tools.can && (line.lit || line.working)
                iconName: line.working ? "pause" : "play"; iconSize: 17
                tone: line.working ? theme.c.famOrganize : hovered ? theme.c.text : theme.c.muted
                tip: app.words[line.working ? "wkPause" : line.row.timer ? "wkResume" : "wkStart"] + "  (C)"
                onClicked: tasks.act("work", [line.row.key])
            }
            IconBtn { visible: tools.can && line.lit && line.width > 520 && !!line.row.tomorrow; iconName: "arrow"; tip: app.words.toTomorrow; onClicked: tasks.act("tomorrow", [line.row.key]) }
            IconBtn { id: whenBtn; visible: tools.can && line.lit && line.width > 440; iconName: "calendar"; tip: app.words.when + "  (D)"; onClicked: win.menu("when", [[line.row.key]], whenBtn) }
            IconBtn { id: moreBtn; visible: line.lit; iconName: "more"; tip: app.words.more; onClicked: win.menu("task", [line.row.key], moreBtn) }
            IconBtn {
                visible: (line.row.kids || 0) > 0
                iconName: "chevronDown"; tip: app.words.subtasks
                rotation: line.row.open ? 180 : 0
                Behavior on rotation { NumberAnimation { duration: 140 } }
                onClicked: tasks.act("unfold", [line.row.key])
            }
            IconBtn {
                visible: !!line.row.edit && !line.row.closed
                iconName: "star"; filled: !!line.row.star; tone: line.row.star ? theme.c.saffron : hovered ? theme.c.text : theme.c.muted
                tip: app.words.important + "  (S)"
                onClicked: tasks.act("star", [[line.row.key]])
            }
        }
    }
    component Title: Say {
        id: title
        property var row: ({})
        property int size: 15
        text: row.title || ""
        height: 22; verticalAlignment: Text.AlignVCenter
        font.pixelSize: size; font.weight: Font.Medium
        color: row.done ? theme.c.muted : theme.c.text
        Rectangle {                                                       // the stroke draws itself
            y: 12; height: 1.5; color: parent.color
            width: title.row.done ? title.width : 0
            Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        }
        HoverHandler { id: titleHover; enabled: title.truncated }
        ToolTip.text: text; ToolTip.visible: titleHover.hovered && truncated; ToolTip.delay: 700
    }
}
