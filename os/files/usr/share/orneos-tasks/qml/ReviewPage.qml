// « Faire le point »: the tasks that drag on, one at a time, and what to do of each with one key.
import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import QtQuick.Layouts
import "components"
import "look.js" as Look

ScrollPage {
    id: page
    readonly property var t: p.task || null
    function key(event) {                          // 1 today, 2 the lightest day, 3 one day, 4 done, 5 keep, Suppr delete, → keep, ← the one before
        const what = { [Qt.Key_1]: ["day", p.today], [Qt.Key_2]: ["day", p.light], [Qt.Key_3]: ["some"], [Qt.Key_4]: ["done"], [Qt.Key_5]: ["keep"], [Qt.Key_Delete]: ["del"], [Qt.Key_Backspace]: ["del"], [Qt.Key_Right]: ["keep"] }[event.key]
        if (t && what) { tasks.act("review", what); return true }
        if (event.key === Qt.Key_Left && (p.i || 0) > 0) { tasks.act("reviewBack", []); return true }
        return false
    }
    contentHeight: Math.max(height, col.height + 48)
    Item {
        width: page.width; height: Math.max(page.height, col.height + 48)
        Blank {
            visible: !!page.p.end
            anchors.centerIn: parent; width: Math.min(540, parent.width - 32)
            e: page.p.end ? Object.assign({ kind: "end" }, page.p.end) : ({})
        }
        Column {
            id: col
            visible: !!page.t
            anchors.centerIn: parent
            width: Math.min(620, parent.width - 32)
            spacing: 22
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 4
                Repeater { model: Math.min(40, page.p.n || 0); Rectangle { required property int index; width: Math.max(3, Math.min(26, (col.width * 0.9 - 4 * ((page.p.n || 1) - 1)) / (page.p.n || 1))); height: 4; radius: 2; color: index <= page.p.i ? theme.c.famOrganize : theme.c.line } }
            }
            Item {                                              // the task, over the ones that follow
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(540, parent.width); height: card.height + 18
                Repeater { model: 2; Rectangle { required property int index; anchors.horizontalCenter: parent.horizontalCenter; y: 18 - index * 9; width: parent.width * (0.93 + index * 0.035); height: card.height; radius: 12; color: theme.c.card; border.width: 1; border.color: theme.c.line; opacity: 0.7 + index * 0.3 } }
                RectangularShadow { anchors.fill: card; radius: 12; blur: 22; offset.y: 8; color: theme.c.elev }
                Rectangle {
                    id: card
                    width: parent.width; height: Math.max(232, inner.height + 52)
                    radius: 12; color: theme.c.card; border.width: 1; border.color: theme.c.line
                    Column {
                        id: inner
                        x: 28; y: 26; width: parent.width - 56; spacing: 8
                        RowLayout {
                            width: parent.width
                            Rectangle { implicitWidth: 9; implicitHeight: 9; radius: 3; color: page.t ? Look.ink(page.t.color, theme.c) : "transparent" }
                            Say { Layout.fillWidth: true; text: page.t ? page.t.list : ""; font.pixelSize: 13; color: theme.c.muted }
                            Say { text: page.p.of || ""; font.family: "JetBrains Mono"; font.pixelSize: 12; color: theme.c.muted }
                        }
                        AbstractButton {
                            id: name
                            width: parent.width; hoverEnabled: true; focusPolicy: Qt.TabFocus
                            onClicked: tasks.act("open", [page.t.key])
                            Accessible.name: page.t ? page.t.title : ""
                            contentItem: Say { text: page.t ? page.t.title : ""; wrapMode: Text.Wrap; maximumLineCount: 4; font.pixelSize: 25; font.weight: Font.DemiBold; font.letterSpacing: -0.5; lineHeight: 1.05; color: name.hovered ? theme.c.action : theme.c.text }
                        }
                        Say { width: parent.width; text: page.t ? page.t.why : ""; wrapMode: Text.Wrap; font.pixelSize: 15; color: theme.c.muted }
                        Say { width: parent.width; visible: text !== ""; text: page.t ? page.t.note : ""; wrapMode: Text.Wrap; maximumLineCount: 4; color: theme.c.muted }
                        Item { width: 1; height: 8 }
                        Rectangle {
                            width: parent.width; height: Math.max(48, hintRow.height + 20); radius: 8; color: theme.c.saffronTint
                            RowLayout {
                                id: hintRow
                                x: 14; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 24; spacing: 10
                                Icon { name: page.p.icon || ""; size: 18; color: theme.c.famOrganize }
                                Say { Layout.fillWidth: true; text: page.p.hint || ""; wrapMode: Text.Wrap }
                                OButton { visible: !!page.p.ask; height_: 28; iconName: "ornis"; iconSize: 16; text: app.words.askOrnis; onClicked: tasks.act("reviewAsk", []) }
                            }
                        }
                    }
                }
            }
            Centred {
                width: parent.width
                OButton { kind: "primary"; height_: 38; text: app.words.today; onClicked: tasks.act("review", ["day", page.p.today]) }
                OButton { height_: 38; text: page.p.lightName || ""; onClicked: tasks.act("review", ["day", page.p.light]) }
                OButton { height_: 38; iconName: "calendar"; text: app.words.otherDate; onClicked: tasks.act("review", ["pick"]) }
                OButton { height_: 38; text: app.words.someDay; onClicked: tasks.act("review", ["some"]) }
                OButton { visible: ornis.usable; height_: 38; iconName: "ornis"; text: app.words.split; onClicked: tasks.act("review", ["split"]) }
                OButton { height_: 38; text: app.words.alreadyDone; onClicked: tasks.act("review", ["done"]) }
                OButton { height_: 38; text: app.words.keepIt; onClicked: tasks.act("review", ["keep"]) }
                OButton { height_: 38; danger: true; text: app.words.delete; onClicked: tasks.act("review", ["del"]) }
            }
            Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: app.words.reviewKeys; wrapMode: Text.Wrap; font.pixelSize: 13; color: theme.c.muted }
            OButton { visible: (page.p.i || 0) > 0; anchors.horizontalCenter: parent.horizontalCenter; kind: "quiet"; iconName: "chevronLeft"; text: app.words.goBack; onClicked: tasks.act("reviewBack", []) }
        }
    }
}
