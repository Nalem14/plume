// The timer, always in sight: the task that runs, or the one paused a moment ago. A click opens it.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "look.js" as Look

AbstractButton {
    id: bar
    readonly property var b: tasks.bar
    readonly property bool shown: !!b.key
    readonly property bool runs: shown && b.timer && b.timer.mine
    implicitHeight: 54
    hoverEnabled: true
    focusPolicy: Qt.TabFocus
    Accessible.name: (b.title || "") + ", " + time.text
    onClicked: tasks.act("toggle", [b.key])
    background: Item {
        RectangularShadow { anchors.fill: face; radius: 10; blur: 12; offset.y: 4; color: theme.c.elev }
        Rectangle { id: face; anchors.fill: parent; radius: 10; color: bar.runs ? theme.c.saffronTint : theme.c.card; border.width: bar.visualFocus ? 2 : 1; border.color: bar.runs || bar.visualFocus ? theme.c.saffron : theme.c.line }
    }
    contentItem: RowLayout {
        spacing: 2
        ColumnLayout {
            Layout.leftMargin: 12; Layout.fillWidth: true
            spacing: 0
            Say { Layout.fillWidth: true; text: bar.b.title || ""; font.weight: Font.DemiBold }
            Say {
                id: time
                Layout.fillWidth: true
                text: !bar.shown ? "" : bar.runs ? Look.clock(Look.spent(bar.b.timer, win.now)) + (bar.b.old ? "  " + app.words.wkFix : "") : app.words.paused + ", " + Look.clock(Look.spent(bar.b.timer, win.now))
                font.family: "JetBrains Mono"; font.pixelSize: 12; font.weight: bar.runs ? Font.DemiBold : Font.Normal
                color: bar.b.old ? theme.c.danger : bar.runs ? theme.c.famOrganize : theme.c.muted
            }
        }
        IconBtn { size: 32; iconName: bar.runs ? "pause" : "play"; tip: app.words[bar.runs ? "wkPause" : "wkResume"]; onClicked: tasks.act("work", [bar.b.key]) }
        IconBtn { size: 32; iconName: "check"; tip: app.words.kDone; onClicked: tasks.act("tick", [bar.b.key]) }
        IconBtn { size: 32; visible: !bar.runs; iconName: "close"; tip: app.words.close; onClicked: tasks.act("workHide", [bar.b.key]) }
        Item { implicitWidth: 4; implicitHeight: 1 }
    }
}
