// « À placer »: the tasks without an hour, beside the grid. Dragged onto it, or put by a touch in the next free time.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../components/colors.js" as Colors
import "words.js" as W

Rectangle {
    id: tray
    readonly property var c: theme.c
    property var tasks: []
    signal closed()
    signal placed(var items)                 // [{uid, title, day, minute, minutes}]
    signal said(string text)
    color: c.card
    Rectangle { width: 1; height: parent.height; color: tray.c.line }

    // the next free time long enough, before its date when it has one
    function nextFor(task, taken) {
        const now = Date.now() / 1000, found = agenda.web.slots(task.minutes, 60).map(s => s.a).filter(s => s > now)
        const free = s => !taken.some(b => b.at < s + task.minutes * 60 && b.at + b.minutes * 60 > s)
        return found.find(s => free(s) && (!task.day || W.at(s).day <= task.day)) || found.find(free) || 0
    }
    function place(list) {
        const out = []
        for (const task of list) {
            const at = nextFor(task, out)
            if (at) out.push({ uid: task.uid, title: task.title, at: at, day: W.at(at).day, minute: W.at(at).min, minutes: task.minutes })
        }
        if (out.length) placed(out)
        else said(W.t("noFree"))
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 10
        RowLayout {
            Txt { Layout.fillWidth: true; text: W.t("toPlace"); font.pixelSize: 19; font.weight: Font.ExtraBold; Accessible.role: Accessible.Heading }
            OButton { kind: "quiet"; iconName: "close"; iconSize: 14; implicitWidth: 34; tip: W.t("close"); onClicked: tray.closed() }
        }
        Txt { Layout.fillWidth: true; text: W.t(tray.tasks.length ? "trayTip" : "trayEmpty"); font.pixelSize: 13; color: tray.c.muted }
        ListView {
            id: list
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            spacing: 6
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: tray.tasks
            delegate: Rectangle {
                id: card
                required property var modelData
                readonly property color tone: Colors.display(modelData.color, theme.dark)
                width: ListView.view.width
                height: line.implicitHeight + 18
                radius: 8
                color: hand.containsMouse ? tray.c.hover : tray.c.bg
                border.width: 1; border.color: Qt.alpha(tone, 0.45)
                opacity: hand.drag.active ? 0.5 : 1
                Item {
                    id: proxy
                    width: card.width; height: card.height
                    Drag.active: hand.drag.active
                    Drag.dragType: Drag.Automatic
                    Drag.hotSpot.x: 20; Drag.hotSpot.y: 10
                    Drag.mimeData: ({ "application/x-orneos-link": JSON.stringify([{ url: card.modelData.url, title: card.modelData.title, kind: "task", uid: card.modelData.uid, minutes: card.modelData.minutes }]), "text/plain": card.modelData.url })
                }
                MouseArea {
                    id: hand
                    anchors.fill: parent
                    hoverEnabled: true
                    drag.target: proxy
                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    onClicked: agenda.openTask(card.modelData.uid)
                }
                RowLayout {
                    id: line
                    anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 10; rightMargin: 6 }
                    spacing: 10
                    AbstractButton {
                        id: tick
                        implicitWidth: 20; implicitHeight: 20
                        hoverEnabled: true
                        Accessible.role: Accessible.CheckBox
                        Accessible.name: W.t("markDone")
                        onClicked: agenda.tickTask(card.modelData.uid)
                        background: Rectangle { radius: 10; color: tick.hovered ? Qt.alpha(card.tone, 0.2) : "transparent"; border.width: 1.6; border.color: card.tone; Icon { anchors.centerIn: parent; visible: tick.hovered; name: "check"; size: 12; color: card.tone } }
                    }
                    Column {
                        Layout.fillWidth: true
                        Txt { width: parent.width; text: (card.modelData.marks ? card.modelData.marks + " " : "") + card.modelData.title; font.weight: Font.Medium; maximumLineCount: 2; elide: Text.ElideRight }
                        Txt { width: parent.width; wrapMode: Text.NoWrap; elide: Text.ElideRight; font.pixelSize: 12; color: tray.c.muted
                              text: [W.dur(card.modelData.minutes) + (card.modelData.day ? ", " + W.t("beforeD", { d: W.dayName(card.modelData.day, true) }) : ""), card.modelData.listName].filter(x => x).join(", ") }
                    }
                    OButton { kind: "quiet"; iconName: "clock"; height_: 30; implicitWidth: 32; tip: W.t("placeNext"); onClicked: tray.place([card.modelData]) }
                }
            }
        }
        OButton {
            id: all
            visible: tray.tasks.length > 1
            Layout.fillWidth: true
            implicitHeight: Math.max(34, allText.implicitHeight + 14)
            text: W.t("placeAll")
            onClicked: tray.place(tray.tasks.slice(0, 40))
            contentItem: Txt { id: allText; text: all.text; leftPadding: 8; rightPadding: 8; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap; font.pixelSize: 14; font.weight: Font.Medium }     // two lines in a narrow window
        }
    }
}
