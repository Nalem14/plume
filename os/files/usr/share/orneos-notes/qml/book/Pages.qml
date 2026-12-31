// The pages of the book, two by two as when it is open: what is seen here is what the file holds
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: pages
    property string kind: "book"                      // book | ms
    property var r: null                              // {pages, ratio, chapters, count, sheets, turn}
    property int at: 0
    property real done: 0
    property bool busy: false
    readonly property int total: r ? r.pages : 0
    readonly property real ratio: r ? r.ratio : 0.65
    readonly property real roomW: zone.width - (width < 700 ? 24 : 64)
    readonly property real roomH: zone.height - (width < 700 ? 24 : 48)
    readonly property bool two: kind !== "ms" && roomW > 620 && Math.min(roomW / 2, roomH * ratio) > Math.min(roomW, roomH * ratio) * 0.62
    readonly property real pageW: Math.min(two ? roomW / 2 : roomW, roomH * ratio, 900)
    readonly property real pageH: pageW / ratio
    property bool fresh: true
    function set() { busy = true; done = 0; books.press.lay(kind) }
    // the first page is alone on the right: the pairs are 2-3, 4-5…
    function pair(i) { return two ? i % 2 ? i : i - 1 : i }
    function go(i) { if (r) at = Math.max(two ? -1 : 0, Math.min(pair(i), total - 1)) }
    function turn(d) { go(at + d * (two ? 2 : 1)) }
    onTwoChanged: if (r) at = pair(Math.max(0, at))
    onKindChanged: { r = null; fresh = true; first.restart() }
    Timer { id: first; interval: 40; running: true; onTriggered: pages.set() }          // the page is on the screen first
    Connections {
        target: books.press
        function onMoved(part) { pages.done = part }
        function onLaid(r) {
            if (r.kind !== pages.kind) return
            const seen = pages.r ? pages.sceneHere() : "", was = pages.r
            const into = was && seen ? Math.max(0, pages.at) - was.chapters.reduce((a, c) => c.at <= Math.max(0, pages.at) ? c.at : a, 0) : 0, n = was && seen ? was.chapters.filter(c => c.at <= Math.max(0, pages.at)).length - 1 : -1
            pages.r = r; pages.busy = false
            if (pages.fresh) { pages.fresh = false; pages.go(r.chapters.length ? r.chapters[0].at : 0) } else pages.go(n >= 0 && r.chapters[n] ? r.chapters[n].at + into : pages.at)
        }
    }
    function sceneHere() { return books.press.sceneAt(kind, Math.max(0, at)) || (two ? books.press.sceneAt(kind, at + 1) : "") }
    ColumnLayout {
        anchors.fill: parent; spacing: 0
        Rectangle { Layout.fillWidth: true; implicitHeight: 3; color: "transparent"; Rectangle { visible: pages.busy && slow.on; height: 3; width: parent.width * Math.max(0.03, pages.done); color: theme.c.action } Timer { id: slow; property bool on: false; interval: 180; running: pages.busy; onTriggered: on = true; onRunningChanged: if (!running) on = false } }
        Item {
            id: zone
            objectName: "pressZone"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            activeFocusOnTab: true
            Accessible.role: Accessible.Graphic; Accessible.name: books.t.previewOf + ", " + said.text
            Rectangle { visible: zone.activeFocus; anchors.fill: parent; anchors.margins: 4; radius: 8; color: "transparent"; border.width: 2; border.color: theme.c.saffron; opacity: 0.6 }
            Row {
                anchors.centerIn: parent
                Repeater {
                    model: pages.r ? pages.two ? [pages.at, pages.at + 1] : [pages.at] : []
                    Item {
                        id: leaf
                        required property int modelData
                        required property int index
                        readonly property bool there: modelData >= 0 && modelData < pages.total
                        width: pages.pageW; height: pages.pageH
                        Rectangle { visible: leaf.there; anchors.fill: parent; color: "white"; border.width: theme.dark ? 0 : 1; border.color: Qt.alpha("#000000", 0.08) }
                        Image {
                            visible: leaf.there; anchors.fill: parent; asynchronous: false; cache: false; smooth: true
                            source: { pages.r; return leaf.there && pages.pageH > 60 ? books.press.shot(pages.kind, leaf.modelData, Math.round(pages.pageH * Screen.devicePixelRatio)) : "" }
                        }
                        // the fold of the book
                        Rectangle { visible: leaf.there && pages.two; width: 26; height: parent.height; x: leaf.index ? 0 : parent.width - width; gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: leaf.index ? 0 : 1; color: "#26000000" } GradientStop { position: leaf.index ? 1 : 0; color: "transparent" } } }
                    }
                }
            }
            Row { visible: !pages.r; anchors.centerIn: parent; opacity: theme.dark ? 0.12 : 0.6; Repeater { model: pages.two ? 2 : 1; Rectangle { width: pages.pageW; height: pages.pageH; color: "white" } } }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: mouse => { zone.forceActiveFocus(); pages.turn(mouse.x > width / 2 ? 1 : -1) } onWheel: wheel => { if (!still.running) { pages.turn(wheel.angleDelta.y < 0 || wheel.angleDelta.x < 0 ? 1 : -1); still.restart() } } }
            Timer { id: still; interval: 160 }
            Keys.onPressed: event => {
                const k = event.key
                if (k === Qt.Key_Right || k === Qt.Key_PageDown) pages.turn(1); else if (k === Qt.Key_Left || k === Qt.Key_PageUp) pages.turn(-1); else if (k === Qt.Key_Home) pages.go(0); else if (k === Qt.Key_End) pages.go(pages.total - 1); else return
                event.accepted = true
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.leftMargin: 14; Layout.rightMargin: 14; Layout.preferredHeight: 52
            spacing: 6
            OButton { id: list; kind: "quiet"; height_: 34; implicitWidth: 36; iconName: "list"; tip: books.t.goChapter; enabled: !!pages.r; onClicked: chooser.show(list, pages.r.chapters.map(c => ({ text: c.text, hint: String(c.at + 1), run: () => pages.go(c.at) }))) }
            OButton { kind: "quiet"; height_: 34; implicitWidth: 34; iconName: "chevronLeft"; iconSize: 14; tip: books.t.pageBefore; onClicked: pages.turn(-1) }
            Slider {
                id: slide
                Layout.fillWidth: true
                from: 1; to: Math.max(2, pages.total); stepSize: 1; value: Math.max(0, pages.at) + 1
                Accessible.name: books.t.goPage
                onMoved: { const v = Math.round(value); pages.go(v - 1); value = Qt.binding(() => Math.max(0, pages.at) + 1) }
                background: Rectangle { x: 0; anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 4; radius: 2; color: theme.c.line; Rectangle { width: slide.visualPosition * parent.width; height: 4; radius: 2; color: theme.c.action } }
                handle: Rectangle { x: slide.visualPosition * (slide.width - width); anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: theme.c.card; border.width: 2; border.color: slide.visualFocus ? theme.c.saffron : theme.c.action }
            }
            OButton { kind: "quiet"; height_: 34; implicitWidth: 34; iconName: "chevronRight"; iconSize: 14; tip: books.t.pageAfter; onClicked: pages.turn(1) }
            Say { id: said; Layout.preferredWidth: 104; horizontalAlignment: Text.AlignHCenter; text: { if (!pages.r) return ""; const a = Math.max(0, pages.at) + 1, b = Math.min(pages.total, pages.at + 2); return books.say("pageOf", { a: pages.two && b > a && pages.at >= 0 ? a + "-" + b : a, n: books.nb(pages.total) }) } size: 13; muted: true }
            OButton { visible: pages.width > 620; kind: "quiet"; height_: 34; font.pixelSize: 13; iconName: "edit"; iconSize: 14; text: books.t.toText; enabled: { pages.at; return !!pages.r && pages.sceneHere() !== "" } onClicked: book.go("write", pages.sceneHere(), { at: "start" }) }
        }
    }
    Choose { id: chooser; implicitWidth: 360 }
}
