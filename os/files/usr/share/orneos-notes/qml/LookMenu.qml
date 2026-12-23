// « Aa »: how this note looks (its colour, letters, size, paper), the same here and on the web, and « Apply to all notes ».
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "palette.js" as Palette

OMenu {
    id: menu
    property string key
    property var look: ({})
    readonly property var tones: theme.dark ? Palette.dark.lines : Palette.light.lines
    implicitWidth: 360
    maxListHeight: 560
    heading: app.t.display
    function set(name, value) { const o = {}; o[name] = value === desk.prefs[name] ? "" : value; desk.setLook([key], o) }

    component Line: RowLayout {
        property string label
        width: parent ? parent.width : 0
        height: 42
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; Layout.leftMargin: 10; text: parent.label; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: menu.c.text }
    }
    Line {
        label: app.t.note_color
        Row {
            Layout.rightMargin: 6
            Repeater {
                model: ["", "klein", "vdg", "safran", "teal", "prune"]
                AbstractButton {
                    id: tone
                    required property string modelData
                    width: 29; height: 34
                    hoverEnabled: true
                    Accessible.name: app.t["c_" + (modelData || "none")]
                    ToolTip.text: Accessible.name; ToolTip.visible: hovered; ToolTip.delay: 450
                    onClicked: desk.setLook([menu.key], { color: modelData })
                    Rectangle {
                        anchors.centerIn: parent
                        width: 19; height: 19; radius: 9.5
                        color: tone.modelData ? menu.tones[tone.modelData] : "transparent"
                        border.width: tone.modelData ? 0 : 1.5; border.color: menu.c.faint
                        Rectangle { visible: !tone.modelData; anchors.centerIn: parent; width: 15; height: 1.5; rotation: -45; color: menu.c.faint }
                        Rectangle { anchors.centerIn: parent; width: 25; height: 25; radius: 12.5; color: "transparent"; border.width: 2; border.color: menu.c.saffron; visible: tone.modelData === (menu.look.color || "") || tone.visualFocus }
                    }
                }
            }
        }
    }
    Line { label: app.t.font; Segments { Layout.rightMargin: 6; value: menu.look.font; model: [{ value: "sans", text: "Sans" }, { value: "serif", text: "Serif", family: "Literata" }, { value: "mono", text: "Mono", family: "JetBrains Mono" }]; onPicked: v => menu.set("font", v) } }
    Line { label: app.t.size; Segments { Layout.rightMargin: 6; value: menu.look.size; model: [{ value: 15, text: app.t.size_small }, { value: 17, text: app.t.size_normal }, { value: 19, text: app.t.size_large }]; onPicked: v => menu.set("size", v) } }
    Line { label: app.t.width; Segments { Layout.rightMargin: 6; value: desk.prefs.width; model: [{ value: "normal", text: app.t.size_normal }, { value: "wide", text: app.t.width_wide }]; onPicked: v => desk.setPref("width", v) } }
    Item {
        width: parent ? parent.width : 0; height: 108
        Text { textFormat: Text.PlainText; x: 10; y: 8; text: app.t.paper; font.family: "Schibsted Grotesk"; font.pixelSize: 14; color: menu.c.text }
        PaperPicker { x: 10; y: 34; width: parent.width - 20; value: menu.look.paper || "plain"; onPicked: v => menu.set("paper", v) }
    }
    OMenuItem {
        visible: !!menu.look.own
        text: app.t.look_to_all; iconName: "check"
        onTriggered: {
            const l = menu.look
            desk.setPref("font", l.font); desk.setPref("size", l.size); desk.setPref("paper", l.paper)
            desk.setLook([menu.key], { font: "", size: "", paper: "" })
            win.toast.show(app.t.look_for_all)
        }
    }
}
