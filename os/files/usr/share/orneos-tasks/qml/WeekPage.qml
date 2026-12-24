// Seven days side by side: how full each one is, its appointments, its tasks. A task is dragged from one day to another;
// « Équilibrer » lets Ornis propose which ones could go to a lighter day.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "look.js" as Look

ScrollPage {
    id: page
    top_: 1500
    RowLayout {
        x: page.side; width: page.width - 2 * page.side; height: 92
        spacing: 8
        Burger {}
        Column {
            Layout.fillWidth: true
            Say { width: parent.width; text: page.p.title || ""; font.pixelSize: 28; font.weight: Font.DemiBold; font.letterSpacing: -0.8 }
            Say { width: parent.width; text: app.words.weekTip; color: theme.c.muted }
        }
        IconBtn { iconName: "chevronLeft"; tip: app.words.weekBefore + "  (←)"; onClicked: win.go({ v: "week", day: page.p.before }) }
        OButton { text: app.words.today; enabled: !page.p.now; onClicked: win.go({ v: "week" }) }
        IconBtn { iconName: "chevronRight"; tip: app.words.weekAfter + "  (→)"; onClicked: win.go({ v: "week", day: page.p.after }) }
        AbstractButton {
            id: even
            visible: !!page.p.canEven && !page.p.even
            implicitHeight: 34; implicitWidth: evenRow.implicitWidth + 28
            hoverEnabled: true; focusPolicy: Qt.TabFocus
            Accessible.name: app.words.even
            onClicked: tasks.act("even", [])
            background: Rectangle { radius: 6; color: page.p.over || even.hovered ? theme.c.saffronTint : theme.c.card; border.width: even.visualFocus ? 2 : 1; border.color: page.p.over || even.visualFocus ? theme.c.saffron : theme.c.line }
            contentItem: Item { Row { id: evenRow; anchors.centerIn: parent; spacing: 8; Icon { name: "ornis"; size: 18; hovered: even.hovered } Say { text: app.words.even; font.weight: Font.DemiBold } } }
        }
    }
    PlanCard { x: page.side; width: page.width - 2 * page.side; visible: !!page.p.even; lined: true; plan: page.p.even || ({}); onNo: tasks.act("noeven", []); onYes: tasks.act("okeven", []) }
    Item { visible: !!page.p.even; width: 1; height: 16 }
    Flickable {
        id: wide
        x: page.side; width: page.width - 2 * page.side; height: days.height + 14
        contentWidth: days.width; contentHeight: height
        flickableDirection: Flickable.HorizontalFlick; boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.horizontal: ScrollBar { policy: wide.contentWidth > wide.width + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
        Row {
            id: days
            readonly property real each: Math.max(128, (wide.width - 9 * 6) / 7)
            property real tallest: 480
            spacing: 9
            function measure() { let h = 480; for (let i = 0; i < rep.count; ++i) { const it = rep.itemAt(i); if (it) h = Math.max(h, it.wants) } tallest = h }
            Repeater {
                id: rep
                model: page.p.days || []
                Rectangle {
                    id: day
                    required property var modelData
                    readonly property real wants: inner.height + 24
                    onWantsChanged: Qt.callLater(days.measure)
                    width: days.each; height: days.tallest
                    radius: 10
                    color: modelData.today ? theme.c.saffronTint : theme.dark ? "#16253F" : theme.c.chrome
                    border.width: dayDrop.lit ? 2 : 0; border.color: theme.c.action
                    opacity: modelData.past && !dayHover.hovered ? 0.72 : 1
                    HoverHandler { id: dayHover }
                    DropSpot { id: dayDrop; anchors.fill: parent; target: "day:" + day.modelData.day }
                    Rectangle { visible: day.modelData.today; width: parent.width; height: 3; topLeftRadius: 10; topRightRadius: 10; color: theme.c.saffron }
                    Column {
                        id: inner
                        x: 8; y: 10; width: parent.width - 16
                        spacing: 7
                        RowLayout {
                            width: parent.width; height: 26
                            AbstractButton {
                                id: dayName
                                Layout.fillWidth: true
                                hoverEnabled: true; focusPolicy: Qt.TabFocus
                                Accessible.name: day.modelData.n + " " + day.modelData.name
                                onClicked: win.go({ v: "day", day: day.modelData.day })
                                background: null
                                contentItem: Row {
                                    leftPadding: 4; spacing: 6
                                    Say { id: num; text: day.modelData.n; font.family: "JetBrains Mono"; font.pixelSize: 20; font.weight: Font.DemiBold; color: dayName.hovered ? theme.c.action : theme.c.text }
                                    Say { anchors.baseline: num.baseline; text: day.modelData.name; font.weight: Font.DemiBold; color: dayName.hovered ? theme.c.action : theme.c.text }
                                }
                            }
                            IconBtn { opacity: dayHover.hovered || visualFocus ? 1 : 0; size: 26; iconSize: 16; iconName: "plus"; tip: day.modelData.add; onClicked: tasks.act("addIn", ["", "", day.modelData.day]) }
                        }
                        Rectangle {
                            x: 4; width: parent.width - 8; height: 5; radius: 3; color: theme.c.line
                            Rectangle { id: loadBar; width: parent.width * Math.min(1, day.modelData.load); height: 5; radius: 3; color: day.modelData.full ? theme.c.danger : theme.c.action; Behavior on width { NumberAnimation { duration: 220 } } }
                            Rectangle { x: loadBar.width; width: parent.width * Math.max(0, Math.min(1 - Math.min(1, day.modelData.load), day.modelData.busy)); height: 5; color: Qt.alpha(theme.c.text, 0.34) }
                        }
                        Say { leftPadding: 4; width: parent.width; text: day.modelData.text; font.pixelSize: 12; color: theme.c.muted }
                        Repeater {
                            model: day.modelData.events
                            Item {
                                id: ev
                                required property var modelData
                                width: inner.width; height: evText.height + 6
                                Rectangle { x: 1; width: 2; height: parent.height; color: Look.ink(ev.modelData.color, theme.c) }
                                Text {
                                    id: evText
                                    x: 10; y: 3; width: parent.width - 12
                                    textFormat: Text.StyledText
                                    text: (ev.modelData.clock ? "<font face='JetBrains Mono'>" + ev.modelData.clock + "</font> " : "") + String(ev.modelData.t).replace(/&/g, "&amp;").replace(/</g, "&lt;")
                                    wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
                                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: theme.c.muted
                                }
                            }
                        }
                        CardStack { width: parent.width; list: day.modelData.tasks; target: "day:" + day.modelData.day }
                        Repeater {
                            model: day.modelData.ghosts
                            Rectangle {
                                id: ghost
                                required property var modelData
                                width: inner.width; height: ghostCol.height + 16; radius: 7
                                color: theme.c.saffronTint; border.width: 1; border.color: theme.c.saffron
                                Icon { x: 8; y: 9; name: "ornis"; size: 17; color: theme.c.famOrganize }
                                Column {
                                    id: ghostCol
                                    x: 32; y: 8; width: parent.width - 40; spacing: 3
                                    Say { width: parent.width; text: ghost.modelData.title; wrapMode: Text.Wrap; maximumLineCount: 5; font.weight: Font.Medium }
                                    Say { width: parent.width; text: ghost.modelData.from; font.pixelSize: 13; color: theme.c.muted }
                                }
                                NumberAnimation on opacity { from: 0; to: 1; duration: 280 }
                            }
                        }
                    }
                }
            }
        }
    }
    Tray { x: page.side; width: page.width - 2 * page.side; list: page.p.undated || []; n: page.p.undatedAll || 0; more: page.p.more || 0 }
}
