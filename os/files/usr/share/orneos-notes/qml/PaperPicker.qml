// The four papers, each drawn as it is: plain, lined, squared, Séyès.
import QtQuick
import QtQuick.Controls
import "components"
import "palette.js" as Palette

Row {
    id: papers
    readonly property var c: theme.c
    readonly property var p: theme.dark ? Palette.dark : Palette.light
    property string value: "plain"
    signal picked(string value)
    spacing: 8
    Accessible.role: Accessible.Grouping
    Accessible.name: app.t.paper
    Repeater {
        model: ["plain", "lines", "grid", "seyes"]
        AbstractButton {
            id: one
            required property string modelData
            readonly property bool on: papers.value === modelData
            width: (papers.width - 24) / 4; height: 62
            hoverEnabled: true
            Accessible.role: Accessible.RadioButton
            Accessible.name: app.t["paper_" + modelData]; Accessible.checked: on
            onClicked: papers.picked(modelData)
            Rectangle {
                id: leaf
                width: parent.width; height: 40; radius: 6
                color: papers.c.card
                clip: true
                Repeater {
                    model: one.modelData === "plain" ? 0 : one.modelData === "seyes" ? 13 : one.modelData === "grid" ? 5 : 4
                    Rectangle {
                        required property int index
                        readonly property bool strong: one.modelData !== "seyes" || index % 4 === 3
                        x: 1; width: leaf.width - 2; height: 1; y: (index + 1) * (one.modelData === "seyes" ? 3 : one.modelData === "grid" ? 8 : 10)
                        color: strong ? papers.p.rule : papers.p.rule2
                    }
                }
                Repeater {
                    model: one.modelData === "grid" ? Math.floor(leaf.width / 8) : one.modelData === "seyes" ? Math.floor(leaf.width / 12) : 0
                    Rectangle { required property int index; y: 1; height: leaf.height - 2; width: 1; x: (index + 1) * (one.modelData === "grid" ? 8 : 12); color: papers.p.rule }
                }
                Rectangle { anchors.fill: parent; radius: 6; color: "transparent"; border.width: one.on || one.visualFocus ? 2 : 1; border.color: one.on ? papers.c.action : one.visualFocus ? papers.c.saffron : one.hovered ? papers.c.faint : papers.c.line }
            }
            Text {
                textFormat: Text.PlainText
                anchors.bottom: parent.bottom; anchors.horizontalCenter: parent.horizontalCenter
                text: app.t["paper_" + one.modelData]
                font.family: "Schibsted Grotesk"; font.pixelSize: 12; font.weight: one.on ? Font.DemiBold : Font.Medium
                color: one.on ? papers.c.text : papers.c.muted
            }
        }
    }
}
