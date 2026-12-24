// « Se concentrer »: one task, its time on a dial, its steps and its note, nothing else.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

Rectangle {
    id: view
    readonly property var f: tasks.focus
    readonly property bool on: !!f.key
    readonly property real rest: !on ? 0 : f.pause ? f.left : Math.max(0, f.end - win.now)
    readonly property bool tall: width < 860
    visible: on
    color: theme.c.rail
    focus: on
    onOnChanged: if (on) { forceActiveFocus() } else win.takeFocus()
    onRestChanged: if (on && rest <= 0 && !f.pause) tasks.act("focusRung", [])
    Keys.onEscapePressed: tasks.act("focusEnd", [])
    Keys.onSpacePressed: tasks.act("focusPause", [])
    Grid48 { anchors.fill: parent }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true }

    RowLayout {
        x: 24; y: 18; width: parent.width - 48; height: 40
        Say { Layout.fillWidth: true; text: app.words.focusLead; font.pixelSize: 15; color: "#DDE4FA" }
        IconBtn { onField: true; size: 40; iconName: "close"; tip: app.words.close; onClicked: tasks.act("focusEnd", []) }
    }
    GridLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 80, 940)
        columns: view.tall ? 1 : 2; columnSpacing: 72; rowSpacing: 26
        Item {
            id: dial
            Layout.alignment: Qt.AlignCenter
            readonly property real d: Math.min(380, view.height * (view.tall ? 0.34 : 0.46))
            implicitWidth: d; implicitHeight: d
            FullRing {
                anchors.fill: parent
                lineWidth: dial.d * 0.035; marks: true
                trackColor: Qt.rgba(1, 1, 1, 0.22)
                segments: view.on ? [{ from: 0, to: Math.max(0, Math.min(1, 1 - view.rest / Math.max(1, view.f.all))), color: "#F0A202" }] : []
            }
            Column {
                anchors.centerIn: parent; spacing: 6
                Say { anchors.horizontalCenter: parent.horizontalCenter; text: Look.clock(view.rest); font.family: "JetBrains Mono"; font.pixelSize: Math.round(dial.d * 0.17); font.weight: Font.DemiBold; font.letterSpacing: -2; color: "#FFFFFF" }
                Say { anchors.horizontalCenter: parent.horizontalCenter; text: !view.on ? "" : view.f.pause ? app.words.paused : view.rest <= 0 ? app.words.timeUp : view.f.until; color: "#DDE4FA" }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true; Layout.alignment: Qt.AlignVCenter
            spacing: 10
            Say { Layout.fillWidth: true; text: view.f.list || ""; color: "#DDE4FA" }
            Say { Layout.fillWidth: true; text: view.f.title || ""; wrapMode: Text.Wrap; maximumLineCount: 4; font.pixelSize: view.tall ? 24 : 32; font.weight: Font.DemiBold; font.letterSpacing: -0.8; lineHeight: 1.05; color: "#FFFFFF" }
            ListView {
                visible: count > 0
                Layout.fillWidth: true; Layout.preferredHeight: Math.min(contentHeight, view.height * 0.34)
                clip: true; boundsBehavior: Flickable.StopAtBounds
                model: view.f.steps || []
                delegate: RowLayout {
                    id: step
                    required property var modelData
                    width: ListView.view.width; height: 38; spacing: 12
                    Tick { Layout.leftMargin: 2; size: 21; onField: true; row: step.modelData }
                    Say { Layout.fillWidth: true; text: step.modelData.title; font.pixelSize: 16; font.strikeout: !!step.modelData.done; color: "#FFFFFF"; opacity: step.modelData.done ? 0.65 : 1 }
                }
                ScrollBar.vertical: ScrollBar {}
            }
            Flickable {
                visible: !!view.f.note
                Layout.fillWidth: true; Layout.preferredHeight: Math.min(noteText.height, view.height * 0.26)
                contentHeight: noteText.height; clip: true; boundsBehavior: Flickable.StopAtBounds
                Say { id: noteText; width: parent.width; text: view.f.note || ""; wrapMode: Text.Wrap; elide: Text.ElideNone; font.pixelSize: 15; lineHeight: 1.25; color: "#DDE4FA" }
            }
        }
    }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 28
        spacing: 10
        FieldButton { tall: 42; iconName: view.f.pause ? "play" : "pause"; text: view.f.pause ? app.words.resume : app.words.pause; onClicked: tasks.act("focusPause", []) }
        FieldButton { tall: 42; iconName: "plus"; text: app.words.plus5; onClicked: tasks.act("focusMore", []) }
        FieldButton { tall: 42; solid: true; iconName: "check"; text: app.words.kDone; onClicked: tasks.act("focusDone", []) }
    }
}
