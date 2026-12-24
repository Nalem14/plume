// The colours of a list, and any other.
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import "components"

Flow {
    id: s
    property string value
    property bool none: false                      // « no colour » can be chosen
    signal picked(string color)
    readonly property bool other: value !== "" && !tasks.colors.some(c => c.toLowerCase() === value.toLowerCase())
    spacing: 8
    Repeater {
        model: (s.none ? [""] : []).concat(tasks.colors, s.other ? [s.value] : [])
        AbstractButton {
            id: b
            required property string modelData
            readonly property bool on: modelData.toLowerCase() === s.value.toLowerCase()
            implicitWidth: 34; implicitHeight: 34
            hoverEnabled: true; focusPolicy: Qt.TabFocus
            Accessible.name: app.words.color + " " + modelData; Accessible.checked: on
            onClicked: s.picked(modelData)
            background: Rectangle { radius: 8; color: b.modelData || "transparent"; border.width: b.visualFocus || b.modelData === "" ? 2 : 0; border.color: b.visualFocus ? theme.c.text : theme.c.line; scale: b.hovered ? 1.06 : 1; Behavior on scale { NumberAnimation { duration: 90 } } }
            contentItem: Item { Icon { anchors.centerIn: parent; visible: b.on; name: "check"; size: 18; color: b.modelData ? "#FFFFFF" : theme.c.text } }
        }
    }
    IconBtn { iconName: "more"; tip: app.words.otherColor; onClicked: pick.open() }
    ColorDialog { id: pick; selectedColor: s.value || "#4F72E8"; onAccepted: s.picked(String(selectedColor).slice(0, 7).toUpperCase()) }
}
