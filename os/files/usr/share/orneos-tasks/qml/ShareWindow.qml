// Who sees a list, and what they can do; its public page. d: {href}
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var s: tasks.read("share", [d.href])
    property var found: null
    property bool busy: false
    property string error
    title: s.title || ""
    width: Math.min(540, parent ? parent.width - 32 : 540)
    function again() { s = tasks.read("share", [d.href]) }
    function run(name, args) { busy = true; tasks.act(name, args) }
    onOpened: if (s.mine) who.forceActiveFocus()
    Connections {
        target: tasks
        function onAnswered(name, a) {
            if (name === "share" && a.href === w.d.href) { w.busy = false; w.again() }
            else if (name === "sharees" && a.q === who.text.trim()) { w.error = a.error || ""; w.found = a.q.length < 2 ? null : a.found }
        }
        function onChanged() { w.again() }
        function onSideChanged() { w.again() }
    }
    Timer { id: seek; interval: 280; onTriggered: tasks.act("sharees", [w.d.href, who.text]) }
    OTextField { id: who; visible: !!w.s.mine; Layout.fillWidth: true; iconName: "people"; clearable: true; placeholderText: app.words.sharePh; Accessible.name: placeholderText; onTextChanged: { w.error = ""; if (text.trim().length < 2) w.found = null; seek.restart() }
        onAccepted: if (w.found && w.found.length === 1) w.take(w.found[0]) }
    function take(p) { who.text = ""; found = null; run("shareWith", [d.href, p.principal, true]) }
    Rectangle {
        visible: !!w.found
        Layout.fillWidth: true; Layout.preferredHeight: hits.height + 12
        radius: 8; color: theme.c.bg; border.width: 1; border.color: theme.c.line
        Column {
            id: hits
            x: 6; y: 6; width: parent.width - 12
            Say { visible: !!w.found && w.found.length === 0; width: parent.width; height: 36; leftPadding: 8; verticalAlignment: Text.AlignVCenter; text: w.error || app.words.nobodyFound; color: theme.c.muted }
            Repeater {
                model: w.found || []
                AbstractButton {
                    id: hit
                    required property var modelData
                    width: hits.width; height: 46
                    hoverEnabled: true; focusPolicy: Qt.TabFocus
                    Accessible.name: modelData.name
                    onClicked: w.take(modelData)
                    background: Rectangle { radius: 6; color: hit.hovered || hit.visualFocus ? theme.c.hover : "transparent" }
                    contentItem: RowLayout { spacing: 11; Face { Layout.leftMargin: 8; p: hit.modelData } Column { Layout.fillWidth: true; Say { width: parent.width; text: hit.modelData.name; font.weight: Font.Medium } Say { width: parent.width; visible: text !== ""; text: hit.modelData.sub || ""; font.pixelSize: 13; color: theme.c.muted } } Icon { Layout.rightMargin: 10; name: "plus"; size: 18; color: theme.c.action } }
                }
            }
        }
    }
    Line_ { p: w.s.owner || ({}); sub: app.words.owner }
    Repeater {
        model: w.s.members || []
        Line_ {
            id: m
            required property var modelData
            p: modelData; sub: modelData.sub || ""
            Say { visible: !w.s.mine; text: m.modelData.right; color: theme.c.muted }
            Drop { id: rightBtn; visible: !!w.s.mine; implicitHeight: 32; text: m.modelData.right; enabled: !w.busy
                onClicked: win.menus.show("right", [w.d.href, m.modelData.principal, m.modelData.write], rightBtn) }
        }
    }
    Say { visible: !w.s.mine; Layout.fillWidth: true; text: w.s.note || ""; wrapMode: Text.Wrap; color: theme.c.muted }
    Rectangle { visible: !!w.s.mine; Layout.fillWidth: true; Layout.preferredHeight: 1; color: theme.c.line }
    RowLayout {
        visible: !!w.s.mine
        Layout.fillWidth: true; spacing: 12
        Icon { Layout.leftMargin: 5; name: "globe"; size: 20; color: theme.c.muted }
        Column { Layout.fillWidth: true; Say { width: parent.width; text: app.words.publicLink; font.weight: Font.Medium } Say { width: parent.width; text: app.words.publicLead; wrapMode: Text.Wrap; font.pixelSize: 13; color: theme.c.muted } }
        OSwitch { enabled: !w.busy; checked: !!w.s["public"]; Accessible.name: app.words.publicLink; onToggled: w.run("publish", [w.d.href, checked]) }
    }
    RowLayout {
        visible: !!w.s.mine && !!w.s["public"]
        Layout.fillWidth: true; spacing: 8
        OTextField { Layout.fillWidth: true; readOnly: true; text: w.s["public"] || ""; font.pixelSize: 13; Accessible.name: app.words.publicLink; onActiveFocusChanged: if (activeFocus) selectAll() }
        OButton { iconName: "copy"; text: app.words.copy; onClicked: tasks.act("copyText", [w.s["public"]]) }
    }
    footer: [
        Thinking { visible: w.busy; text: "" },
        Item { Layout.fillWidth: true },
        OButton { kind: "primary"; text: app.words.done; onClicked: w.close() }
    ]
    component Face: Item {
        property var p: ({})
        implicitWidth: 30; implicitHeight: 30
        Avatar { anchors.centerIn: parent; visible: !parent.p.group; who: parent.p; size: 30; named: false }
        Rectangle { anchors.centerIn: parent; visible: !!parent.p.group; width: 30; height: 30; radius: 15; color: theme.c.tint; Icon { anchors.centerIn: parent; name: "people"; size: 17; color: theme.c.tintText } }
    }
    component Line_: RowLayout {
        id: line_
        property var p: ({})
        property string sub
        Layout.fillWidth: true; spacing: 11
        Face { p: line_.p }
        Column { Layout.fillWidth: true; Say { width: parent.width; text: line_.p.name || ""; font.weight: Font.Medium } Say { width: parent.width; visible: text !== ""; text: line_.sub; font.pixelSize: 13; color: theme.c.muted } }
    }
}
