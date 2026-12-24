// One line of a task's card: what it is, what it says, and what opens to change it (a menu, a window, a field typed in place).
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Item {
    id: line
    property var r: ({})
    property bool edit: false
    property bool typing: false
    property string taskKey
    signal typed(bool open)
    readonly property bool slider: r.slider !== undefined
    readonly property bool can: edit && !slider || r.id === "kanban" && !!(r.menu || r.do)
    height: Math.max(42, words.height + 16)
    function run() {
        if (r.field) typed(true)
        else if (r.menu) win.menu(r.menu[0], r.menu[1], value)
        else if (r.do) tasks.act(r.do[0], r.do[1])
    }
    AbstractButton {
        id: button
        anchors.fill: parent
        enabled: line.can && !line.typing
        hoverEnabled: true; focusPolicy: Qt.TabFocus
        Accessible.name: (line.r.label || "") + " " + (line.r.value || line.r.none || "")
        onClicked: line.run()
        background: Rectangle { color: "transparent"; border.width: button.visualFocus ? 2 : 0; border.color: theme.c.saffron; radius: 6 }
    }
    Icon { y: (Math.min(line.height, 42) - 18) / 2; name: line.r.icon || ""; size: 18; color: button.hovered ? theme.c.action : theme.c.muted }
    Say { x: 32; y: 0; height: 42; verticalAlignment: Text.AlignVCenter; width: 100; text: line.r.label || ""; color: button.hovered ? theme.c.action : theme.c.muted }
    Item {
        id: value
        x: 142; width: parent.width - 142; height: parent.height
        Column {
            id: words
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - (link.visible ? 60 : 0)
            visible: !line.typing && !line.slider
            Repeater { model: line.r.lines || []; Say { required property string modelData; width: words.width; text: modelData; wrapMode: Text.Wrap; font.weight: Font.Medium; color: button.hovered ? theme.c.action : theme.c.text } }
            Row {
                visible: !!line.r.who; spacing: 7
                Avatar { who: line.r.who || ({}); size: 20 }
                Say { text: line.r.who ? line.r.who.name : ""; font.weight: Font.Medium; color: button.hovered ? theme.c.action : theme.c.text }
            }
            Say {
                visible: !line.r.who && (line.r.lines || []).length === 0
                width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 4
                text: line.r.value || line.r.none || ""
                font.weight: line.r.value ? Font.Medium : Font.Normal
                color: button.hovered || line.r.id === "url" && !!line.r.value ? theme.c.action : line.r.value ? theme.c.text : theme.c.muted
            }
            Say { visible: !!line.r.sub; width: parent.width; text: line.r.sub || ""; font.pixelSize: 13; color: theme.c.muted }
        }
        IconBtn { id: link; visible: !!line.r.href && !line.typing; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; size: 30; iconSize: 16; iconName: "openExternal"; tip: app.words.open; onClicked: app.openUrl(line.r.href) }
        TextField {
            visible: line.typing
            anchors.fill: parent; anchors.topMargin: 6; anchors.bottomMargin: 6
            padding: 0; maximumLength: 2000
            placeholderText: line.r.hint || ""; placeholderTextColor: theme.c.muted
            font.family: "Schibsted Grotesk"; font.pixelSize: 14; font.weight: Font.Medium; color: theme.c.text; selectionColor: theme.c.tint; selectedTextColor: theme.c.text
            background: Rectangle { color: "transparent"; Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 2; color: theme.c.action } }
            property bool dropped: false
            onVisibleChanged: if (visible) { dropped = false; text = line.r.raw !== undefined ? line.r.raw : line.r.value || ""; forceActiveFocus(); selectAll() }
            function keep() { if (dropped) return; dropped = true; if (text.trim() !== (line.r.raw !== undefined ? line.r.raw : line.r.value || "")) tasks.act("text", [line.taskKey, line.r.field, text.trim()]); line.typed(false) }
            onAccepted: keep()
            onActiveFocusChanged: if (!activeFocus && visible) keep()
            Keys.onEscapePressed: { dropped = true; line.typed(false) }
        }
        RowLayout {
            visible: line.slider
            anchors.fill: parent
            spacing: 10
            Slider {
                id: slide
                Layout.fillWidth: true
                enabled: !!line.r.edit
                from: 0; to: 100; stepSize: 5; snapMode: Slider.SnapAlways
                value: line.r.slider || 0
                Accessible.name: line.r.label || ""
                onPressedChanged: if (!pressed && value !== line.r.slider) tasks.act("pct", [line.taskKey, value])
                Keys.onReleased: event => { if (!event.isAutoRepeat && (event.key === Qt.Key_Left || event.key === Qt.Key_Right) && value !== line.r.slider) tasks.act("pct", [line.taskKey, value]) }
                background: Rectangle {
                    x: slide.leftPadding; y: slide.topPadding + slide.availableHeight / 2 - 2; width: slide.availableWidth; height: 4; radius: 2; color: theme.c.line
                    Rectangle { width: slide.visualPosition * parent.width; height: 4; radius: 2; color: theme.c.action }
                }
                handle: Rectangle { x: slide.leftPadding + slide.visualPosition * (slide.availableWidth - width); y: slide.topPadding + slide.availableHeight / 2 - 8; width: 16; height: 16; radius: 8; color: theme.c.action; border.width: slide.visualFocus ? 3 : 2; border.color: slide.visualFocus ? theme.c.saffron : theme.c.card }
            }
            Say { Layout.preferredWidth: 42; horizontalAlignment: Text.AlignRight; text: Math.round(slide.value) + "\u00a0%"; font.family: "JetBrains Mono"; font.pixelSize: 13 }
        }
    }
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.c.line }
}
