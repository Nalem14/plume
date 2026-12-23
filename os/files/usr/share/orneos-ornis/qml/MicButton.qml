// Dictation, in the bar of every message box of Ornis. While one speaks, DictationBar takes the place of the box.
import QtQuick
import QtQuick.Controls
import "components"

AbstractButton {
    id: mic
    readonly property var v: chat.voice
    readonly property var c: theme.c
    visible: v.available
    implicitWidth: 34; implicitHeight: 34
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    enabled: !v.busy
    onClicked: v.toggle()
    Accessible.role: Accessible.Button
    Accessible.name: v.busy ? app.t.dictate_busy : app.t.dictate
    ToolTip.text: Accessible.name; ToolTip.delay: 450; ToolTip.visible: hovered
    background: Rectangle {
        radius: height / 2
        color: mic.hovered ? mic.c.hover : "transparent"
        border.width: mic.visualFocus ? 2 : 0; border.color: mic.c.saffron
    }
    contentItem: Item {
        Icon { anchors.centerIn: parent; name: "mic"; size: 18; color: mic.hovered ? mic.c.text : mic.c.muted; opacity: mic.v.busy ? 0.5 : 1 }
    }
}
