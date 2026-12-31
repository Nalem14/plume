// The page of the day: where one was, the word left, the days, the calendar, the ideas to place
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: today
    property var d: ({ days: [], ideas: [] })
    readonly property bool ro: !!books.head.readonly
    property var sessions: null
    property string sessionsSaid: ""
    function read() { if (books.key) d = books.today() }
    function leave() { idea.put() }
    Component.onCompleted: { read(); books.loadSessions() }
    Connections { target: books; function onChanged() { later.restart() } function onMineChanged() { later.restart() } function onSessionsReady(list, why) { today.sessions = list; today.sessionsSaid = why } }
    Connections { target: books.ornis; function onReadingChanged() { later.restart() } }
    Timer { id: later; interval: 120; onTriggered: today.read() }
    Flickable {
        id: page
        anchors.fill: parent
        contentHeight: field.height + grid.height + 100
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
        readonly property real side: width < 700 ? 18 : 32
        readonly property real inside: Math.min(1160, width - 2 * side)
        Rectangle {
            id: field
            width: page.width; height: top.implicitHeight + 50
            color: Ink.field(theme)
            clip: true
            Repeater { model: Math.ceil(field.width / 48); Rectangle { required property int index; x: index * 48 + 47; width: 1; height: field.height; color: Ink.grid(theme) } }
            Repeater { model: Math.ceil(field.height / 48); Rectangle { required property int index; y: index * 48 + 47; width: field.width; height: 1; color: Ink.grid(theme) } }
            ColumnLayout {
                id: top
                x: (page.width - page.inside) / 2; y: 30; width: page.inside
                spacing: 22
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 44
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        Say { Layout.fillWidth: true; text: today.d.where || ""; size: 14.5; color: "#D3DCF6"; wrapMode: Text.WordWrap }
                        Text {
                            Layout.fillWidth: true; Layout.topMargin: 10; Layout.bottomMargin: 20
                            textFormat: Text.PlainText
                            text: (today.d.said || "") + (caret.on ? " │" : "  ")
                            font.family: "Literata"; font.pixelSize: page.width < 700 ? 23 : 29; font.letterSpacing: -0.35; lineHeight: 1.12
                            color: today.d.blank ? "#D3DCF6" : "white"
                            wrapMode: Text.WordWrap
                            Accessible.name: today.d.said || ""
                            Timer { id: caret; property bool on: true; interval: 560; repeat: true; running: today.visible && Qt.styleHints.reduceMotion !== true; onTriggered: on = !on }
                        }
                        Flow {
                            Layout.fillWidth: true; spacing: 8
                            component Go: AbstractButton {
                                id: go
                                property string iconName; property bool soft: false
                                implicitHeight: 42; implicitWidth: line.implicitWidth + 36
                                hoverEnabled: true
                                background: Rectangle { radius: 7; color: go.soft ? go.hovered ? "#38FFFFFF" : "#21FFFFFF" : go.hovered ? "#E8EEFF" : "white"; border.width: go.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                                contentItem: Item { Row { id: line; anchors.centerIn: parent; spacing: 10; Icon { name: go.iconName; size: 17; color: go.soft ? "white" : "#0F2440"; anchors.verticalCenter: parent.verticalCenter } Say { text: go.text; size: 15; font.weight: Font.DemiBold; color: go.soft ? "white" : "#0F2440" } } }
                            }
                            Go { visible: !!today.d.scene; iconName: "edit"; text: today.ro ? books.t.readIt : today.d.blank ? books.t.begin : books.t.resume; onClicked: book.go("write", today.d.scene, { place: 0 }) }
                            Go { visible: !!today.d.scene && !today.ro; soft: true; iconName: "maximize"; text: books.t.resumeCalm; onClicked: book.go("write", today.d.scene, { place: 0, calm: true }) }
                            Go { visible: !today.ro; soft: true; iconName: "plus"; text: books.t.noteIdea; onClicked: book.jot() }
                        }
                    }
                    Loader { visible: active && page.width >= 860; active: !!today.d.word; Layout.preferredWidth: 320; Layout.alignment: Qt.AlignBottom; sourceComponent: slip }
                }
                Loader { visible: active; Layout.fillWidth: true; active: !!today.d.word && page.width < 860; sourceComponent: slip }
                Edge { visible: !!today.d.many; Layout.fillWidth: true; Layout.preferredHeight: 104; onDark: true; lineHeight: 46; cur: books.day.last || ""; onChosen: key => book.go("write", key, { at: "start" }) }
            }
            Component {
                id: slip
                Rectangle {
                    implicitHeight: said.implicitHeight + 29; radius: 3; color: theme.c.saffronTint
                    Column { id: said; x: 17; y: 14; width: parent.width - 57; spacing: 5; Say { text: books.t.wordLeft; size: 13.5; font.weight: Font.Bold } Say { width: parent.width; text: today.d.word || ""; serif: true; size: 16; lineHeight: 1.3; wrapMode: Text.Wrap } }
                    OButton { anchors.right: parent.right; anchors.rightMargin: 5; y: 5; kind: "quiet"; height_: 30; implicitWidth: 30; iconName: "close"; iconSize: 12; tip: books.t.wordOff; onClicked: books.setWord("") }
                }
            }
        }
        // the days, the calendar, the ideas
        GridLayout {
            id: grid
            x: (page.width - page.inside) / 2; y: field.height + 22; width: page.inside
            columns: page.width >= 980 ? 3 : page.width >= 640 ? 2 : 1
            columnSpacing: 16; rowSpacing: 16
            Panel {
                Layout.fillWidth: true; Layout.preferredWidth: 440; Layout.alignment: Qt.AlignTop; implicitHeight: height
                title: books.t.tabToday
                Row { spacing: 7; Say { id: n; text: books.nb(today.d.words || 0); size: 38; font.weight: Font.ExtraBold; font.letterSpacing: -1.3 } Say { anchors.baseline: n.baseline; text: today.d.unit || ""; size: 15; font.weight: Font.Medium; muted: true } }
                Item {
                    width: parent.width; height: 80
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: theme.c.line }
                    Row {
                        id: bars
                        height: 74; width: parent.width; spacing: 3; anchors.bottom: parent.bottom
                        Repeater {
                            model: today.d.days
                            Item {
                                id: one
                                required property var modelData
                                required property int index
                                width: (bars.width - 87) / 30; height: 74
                                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: Math.max(1, 74 * one.modelData.part); radius: 1.5; color: one.index === 29 ? theme.c.saffron : theme.c.action; opacity: one.index === 29 || one.modelData.ok ? 0.95 : 0.38 }
                                HoverHandler { id: over }
                                ToolTip.text: modelData.tip; ToolTip.visible: over.hovered; ToolTip.delay: 200
                            }
                        }
                    }
                    Row { visible: (today.d.goalAt || 0) > 0; y: 80 - 74 * (today.d.goalAt || 0); width: parent.width; spacing: 4; clip: true; Repeater { model: Math.ceil(bars.width / 8); Rectangle { width: 4; height: 1; color: theme.c.muted; opacity: 0.7 } } }
                }
                Say { width: parent.width; text: today.d.sofar || ""; size: 14; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                Flow { width: parent.width; spacing: 6; topPadding: 4; OButton { height_: 30; font.pixelSize: 13; text: today.d.goal ? books.t.goalChange : books.t.goalSet; onClicked: book.askGoal() } OButton { visible: !today.d.target && !today.ro; kind: "quiet"; height_: 30; font.pixelSize: 13; text: books.t.targetSet; onClicked: book.settings() } }
            }
            Panel {
                Layout.fillWidth: true; Layout.preferredWidth: 350; Layout.alignment: Qt.AlignTop; implicitHeight: height
                title: books.t.inYourCalendar
                Skeleton { visible: today.sessions === null; width: parent.width; height: 34 }
                Repeater { model: today.sessions || []; Row { required property var modelData; width: parent.width; spacing: 11; topPadding: 4; Icon { name: "calendar"; size: 18; color: theme.c.muted } Column { width: parent.width - 29; Say { width: parent.width; text: modelData.title; size: 14; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { text: modelData.when; size: 12.5; muted: true } } } }
                Say { visible: today.sessions !== null && !today.sessions.length; width: parent.width; text: today.sessionsSaid || books.t.noSessionYet; size: 14; muted: true; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                Item { width: 1; height: 1 }
                OButton { visible: !today.ro; height_: 30; font.pixelSize: 13; iconName: "plus"; iconSize: 14; text: books.t.planSession; onClicked: planner.start() }
            }
            // what the other pages have for today
            Panel {
                visible: (today.d.todos || []).length > 0
                Layout.fillWidth: true; Layout.preferredWidth: 350; Layout.alignment: Qt.AlignTop; implicitHeight: height
                title: books.t.toSettle; gap: 0
                Repeater {
                    model: today.d.todos || []
                    AbstractButton {
                        id: due
                        required property var modelData
                        width: parent.width; height: told.implicitHeight + 18; hoverEnabled: true
                        Accessible.name: modelData.text
                        onClicked: book.go(modelData.page)
                        background: Rectangle { x: -8; width: parent.width + 16; radius: 7; color: due.hovered ? theme.c.hover : "transparent"; border.width: due.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                        contentItem: Item { Icon { y: 11; name: due.modelData.icon; size: 18; color: theme.c.muted } Column { id: told; x: 29; y: 9; width: parent.width - 29; Say { width: parent.width; text: due.modelData.text; size: 14; font.weight: Font.Bold; wrapMode: Text.WordWrap } Say { visible: text !== ""; width: parent.width; text: due.modelData.sub; size: 12.5; muted: true; wrapMode: Text.WordWrap } } }
                    }
                }
            }
            Panel {
                Layout.fillWidth: true; Layout.preferredWidth: 350; Layout.alignment: Qt.AlignTop; implicitHeight: height
                title: books.t.ideas
                OTextArea {
                    id: idea
                    objectName: "idea"
                    visible: !today.ro
                    width: parent.width; height: Math.min(160, Math.max(42, implicitHeight)); padding: 10
                    placeholderText: books.t.ideaPh; Accessible.name: books.t.noteIdea
                    function put() { if (text.trim()) { const t = text; text = ""; books.addIdea(t) } }
                    onActiveFocusChanged: if (!activeFocus) put()
                    Keys.onPressed: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { put(); event.accepted = true } }
                }
                Repeater {
                    model: today.d.ideas
                    Column {
                        id: one
                        required property var modelData
                        required property int index
                        width: parent.width; spacing: 8
                        Rectangle { visible: one.index > 0; width: parent.width; height: 1; color: theme.c.line }
                        RowLayout {
                            width: parent.width; spacing: 6
                            Column { Layout.fillWidth: true; Say { width: parent.width; text: one.modelData.text; size: 14; wrapMode: Text.Wrap } Say { text: one.modelData.when; size: 12.5; muted: true } }
                            OButton { id: put; Layout.alignment: Qt.AlignTop; visible: !today.ro; height_: 28; font.pixelSize: 13; text: books.t.place; onClicked: where.show(put, [{ head: books.t.newSceneIn }].concat(books.places().map(p => p.head ? { head: p.head } : { text: p.text, run: () => books.placeIdea(one.modelData.id, p.chapter) }))) }
                            OButton { Layout.alignment: Qt.AlignTop; visible: !today.ro; kind: "quiet"; height_: 28; implicitWidth: 28; iconName: "close"; iconSize: 11; tip: books.t["delete"]; onClicked: books.dropIdea(one.modelData.id) }
                        }
                    }
                }
                Say { visible: !today.d.ideas.length; width: parent.width; text: books.t.ideasEmpty; size: 14; muted: true; wrapMode: Text.WordWrap }
            }
        }
    }
    Choose { id: where }
    SessionPlan { id: planner }
}
