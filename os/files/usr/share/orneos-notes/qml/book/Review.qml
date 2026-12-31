// Reading again, one thing at a time: the order, what does not agree, the voices, the rhythm, the style, the language. What can be counted is, on this computer; the rest is
// what Ornis found when asked. Each remark shows its passage, is corrected there and only there, or left as wanted.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: review
    property var d: ({ passes: [], rows: [], past: [], hits: [] })
    property string pass: books.view.review || ""
    property string only: ""
    property int shown: 40
    property bool past: false
    readonly property bool narrow: width < 860
    function read() { if (books.key) d = books.ornis.review(pass, only, shown) }
    function pick(p) { pass = p; only = ""; shown = 40; past = false; books.setView("review", p); read(); page.contentY = 0 }
    Component.onCompleted: { books.flush(); read() }
    Connections { target: books.ornis; function onFoundChanged() { soon.restart() } }
    Timer { id: soon; interval: 60; onTriggered: review.read() }

    RowLayout {
        anchors.fill: parent
        spacing: 0
        // the readings
        ColumnLayout {
            visible: !review.narrow
            Layout.preferredWidth: 288; Layout.maximumWidth: 288; Layout.fillHeight: true
            spacing: 0
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true
                contentHeight: list.height + 24; clip: true; boundsBehavior: Flickable.StopAtBounds
                Column { id: list; x: 8; y: 10; width: parent.width - 16; spacing: 2; Repeater { model: review.d.passes; Pass { width: list.width } } }
            }
            OButton { visible: review.d.on === true && !review.d.ro; Layout.fillWidth: true; Layout.margins: 12; iconName: "ornis"; text: review.d.note ? books.t.rvAgain : books.t.rvAsk; enabled: !books.ornis.reading.state || books.ornis.reading.state === "stopped"; onClicked: asker.start(books.cur) }
        }
        Rectangle { visible: !review.narrow; Layout.fillHeight: true; Layout.preferredWidth: 1; color: theme.c.line }
        Flickable {
            id: page
            objectName: "reviewPage"
            Layout.fillWidth: true; Layout.fillHeight: true
            contentHeight: body.height + 90; clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: body
                readonly property real side: page.width < 700 ? 16 : 36
                x: Math.max(side, (page.width - 860) / 2); y: 24
                width: Math.min(860, page.width - 2 * side)
                spacing: 14
                Flow { visible: review.narrow; width: parent.width; spacing: 6; Repeater { model: review.d.passes; OButton { required property var modelData; height_: 32; font.pixelSize: 13; kind: modelData.value === review.d.pass ? "accent" : "secondary"; text: modelData.text + (modelData.n ? "  " + modelData.n : ""); onClicked: review.pick(modelData.value) } } OButton { visible: review.d.on === true && !review.d.ro; height_: 32; font.pixelSize: 13; iconName: "ornis"; iconSize: 15; text: review.d.note ? books.t.rvAgain : books.t.rvAsk; enabled: !books.ornis.reading.state || books.ornis.reading.state === "stopped"; onClicked: asker.start(books.cur) } }
                RowLayout {
                    width: parent.width; spacing: 16
                    Column { Layout.fillWidth: true; spacing: 3; Say { width: parent.width; text: review.d.title || ""; size: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; wrapMode: Text.WordWrap } Say { width: parent.width; text: review.d.sub || ""; muted: true; wrapMode: Text.WordWrap } }
                    OButton { visible: (review.d.fixAll || 0) > 0; Layout.alignment: Qt.AlignTop; height_: 32; font.pixelSize: 13; iconName: "check"; iconSize: 14; text: books.say("rvFixAll", { n: review.d.fixAll || 0 }); onClicked: book.confirmDo(books.say("rvFixAll", { n: review.d.fixAll }), books.t.rvFixAll_s, books.t.correct, () => books.ornis.fixAll("typ")) }
                }
                Repeater { model: review.d.wait ? 3 : 0; Skeleton { width: body.width; height: 96 } }
                Progress { width: parent.width; onResumed: books.ornis.resume() }
                // where they are in the book
                Panel {
                    visible: (review.d.count || 0) > 2 && (books.head.scenes || 0) > 2
                    width: parent.width; gap: 0
                    Edge { width: parent.width; height: 34; bare: true; lineHeight: 26; hits: review.d.hits; cur: review.only; onChosen: key => { review.only = review.only === key || review.d.hits.indexOf(key) < 0 ? "" : key; review.shown = 40; review.read() } }
                }
                OButton { visible: !!review.d.only; kind: "accent"; height_: 30; font.pixelSize: 13; iconName: "close"; iconSize: 11; text: review.d.only || ""; onClicked: { review.only = ""; review.read() } }
                Repeater { model: review.d.rows; Panel { id: one; required property var modelData; width: body.width; gap: 0; Remark { width: parent.width; x_: one.modelData; ro: !!review.d.ro } } }
                OButton { visible: (review.d.more || 0) > 0; text: books.say("rvMore", { n: review.d.more || 0 }); onClicked: { review.shown += 60; review.read() } }
                Panel {
                    visible: !review.d.rows.length && !review.d.wait
                    width: parent.width
                    title: review.d.none || ""
                    Say { width: parent.width; text: review.d.none_s || ""; muted: true; size: 14.5; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                    OButton { visible: review.d.on === true && !review.d.note && !review.d.ro; kind: "primary"; iconName: "ornis"; text: books.t.rvAsk; enabled: !books.ornis.reading.state || books.ornis.reading.state === "stopped"; onClicked: asker.start(books.cur) }
                }
                Panel {
                    visible: review.d.pass === "ryt"
                    width: parent.width; title: books.t.rvTension
                    Say { width: parent.width; text: review.d.tension ? books.t.rvTension_s : books.t.rvTensionNone; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                    Edge { visible: review.d.tension === true; width: parent.width; height: 84; bare: true; lineHeight: 76; shows: "tension"; onChosen: key => book.go("write", key, { at: "start" }) }
                    OButton { visible: !review.d.tension; height_: 32; text: books.t.rvToGrid; onClicked: { books.setView("plan", "grid"); book.go("plan") } }
                }
                Panel {
                    visible: review.d.pass === "sty"
                    width: parent.width; title: books.t.rvHabits; gap: 2
                    Say { width: parent.width; bottomPadding: 6; text: (review.d.habits || []).length ? books.t.rvHabits_s : books.t.rvHabitsNone; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                    Repeater {
                        model: review.d.habits || []
                        AbstractButton {
                            id: tic
                            required property var modelData
                            width: parent.width; height: 34; hoverEnabled: true
                            Accessible.name: modelData.word + ", " + modelData.n
                            onClicked: where.start(modelData.word)
                            background: Rectangle { radius: 6; color: tic.hovered ? theme.c.hover : "transparent"; border.width: tic.visualFocus ? 2 : 0; border.color: theme.c.saffron }
                            contentItem: Item {
                                readonly property real wide: Math.min(190, parent.width * 0.32)
                                Say { x: 8; width: parent.wide - 12; anchors.verticalCenter: parent.verticalCenter; text: tic.modelData.word; serif: true; size: 15; elide: Text.ElideRight }
                                Rectangle { x: parent.wide + 6; anchors.verticalCenter: parent.verticalCenter; height: 8; radius: 4; width: Math.max(4, (parent.width - x - 190) * tic.modelData.part); color: theme.c.saffron }
                                Say { anchors.right: every.left; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: tic.modelData.n; mono: true; size: 13 }
                                Say { id: every; anchors.right: parent.right; anchors.rightMargin: 8; width: 130; horizontalAlignment: Text.AlignRight; anchors.verticalCenter: parent.verticalCenter; text: tic.modelData.sub; size: 12.5; muted: true; elide: Text.ElideRight }
                            }
                        }
                    }
                }
                // what was settled
                Panel {
                    visible: review.d.past.length > 0
                    width: parent.width; gap: 4
                    OButton { kind: "quiet"; leading: true; iconName: review.past ? "chevronDown" : "chevronRight"; iconSize: 13; text: books.count("rvPast", review.d.past.length); onClicked: review.past = !review.past }
                    Repeater {
                        model: review.past ? review.d.past : []
                        RowLayout { required property var modelData; width: parent.width; spacing: 10; Column { Layout.fillWidth: true; Say { width: parent.width; text: modelData.title; size: 14; font.weight: Font.DemiBold; wrapMode: Text.Wrap } Say { width: parent.width; text: modelData.sub; size: 12.5; muted: true; elide: Text.ElideRight } } Source { of: modelData.source } OButton { visible: !review.d.ro; kind: "quiet"; height_: 28; font.pixelSize: 13; text: books.t.rvBack; onClicked: books.ornis.reopen(modelData.id) } }
                    }
                }
            }
        }
    }
    component Pass: AbstractButton {
        id: one_
        required property var modelData
        readonly property bool on: modelData.value === review.d.pass
        height: words.implicitHeight + 18; hoverEnabled: true
        Accessible.name: modelData.text + (modelData.n ? ", " + modelData.n : ""); Accessible.selected: on
        onClicked: review.pick(modelData.value)
        background: Item { Surface { anchors.fill: parent; radius: 8; visible: one_.on } Rectangle { anchors.fill: parent; radius: 8; visible: !one_.on; color: one_.hovered ? Qt.alpha(theme.c.text, 0.05) : "transparent" } Rectangle { visible: one_.visualFocus; anchors.fill: parent; radius: 8; color: "transparent"; border.width: 2; border.color: theme.c.saffron } }
        contentItem: Item {
            Column { id: words; x: 12; y: 9; width: parent.width - (one_.modelData.n ? 52 : 20); spacing: 1; Say { width: parent.width; text: one_.modelData.text; size: 14.5; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { width: parent.width; text: one_.modelData.sub; size: 12.5; muted: true; wrapMode: Text.WordWrap } }
            Say { anchors.right: parent.right; anchors.rightMargin: 12; y: 11; text: one_.modelData.n || ""; mono: true; size: 12; color: Ink.ink(theme, "prune"); font.weight: Font.DemiBold }
        }
    }
    ReviewAsk { id: asker }
    Occurrences { id: where }
}
