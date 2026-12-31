// Idée, En cours, Premier jet, Terminée: the four states of a scene, side by side (two by two when there is no room).
import QtQuick
import QtQuick.Controls

Rectangle {
    id: seg
    property int value: 0
    signal picked(int value)
    readonly property int across: width < 330 ? 2 : 4
    implicitHeight: grid.implicitHeight + 6
    radius: 8
    color: theme.c.hover
    Grid {
        id: grid
        x: 3; y: 3
        columns: seg.across
        Repeater {
            model: books.choices.states
            AbstractButton {
                id: one
                required property string modelData
                required property int index
                readonly property bool on: seg.value === index
                width: (seg.width - 6) / seg.across; height: 28
                hoverEnabled: true
                Accessible.role: Accessible.RadioButton
                Accessible.name: modelData; Accessible.checked: on
                onClicked: seg.picked(index)
                background: Rectangle { radius: 6; color: one.on ? theme.c.card : "transparent"; border.width: one.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                contentItem: Item { Row { anchors.centerIn: parent; spacing: 6; Dot { status: one.index; anchors.verticalCenter: parent.verticalCenter } Say { text: one.modelData; size: 12.5; font.weight: one.on ? Font.DemiBold : Font.Medium; color: one.on || one.hovered ? theme.c.text : theme.c.muted } } }
            }
        }
    }
}
