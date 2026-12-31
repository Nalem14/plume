// The card of a scene, beside the text and beside the plan: what happens, who sees it, what is wanted and what stands in the way, when and where, how far it is.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Column {
    id: card
    property string scene
    property var d: ({})
    property bool named: true                        // its name can be changed here
    signal dictated()
    spacing: 14
    function read() { d = scene ? books.card(scene) : {} }
    onSceneChanged: { books.flush(); read() }
    Component.onCompleted: read()
    Connections { target: books; function onChanged() { card.read() } }
    function focusName() { title.area.forceActiveFocus(); title.area.selectAll() }
    function set(field, value) { books.setCard(scene, field, value) }

    Field { id: title; visible: card.named; width: parent.width; label: ""; hint: books.t.sceneNamePh; value: card.d.title || ""; readOnly: !!card.d.readonly; size: 18; weight: Font.Bold; line: true; onChanged: v => card.set("title", v); onStepped: summary.area.forceActiveFocus(); area.Accessible.name: books.t.sceneName }
    Field { id: summary; width: parent.width; label: books.t.summary; hint: books.t.summaryPh; value: card.d.summary || ""; readOnly: !!card.d.readonly; least: 2; onChanged: v => card.set("summary", v) }
    Refs { width: parent.width; label: books.t.layPov; field: "pov"; scene: card.scene; values: card.d.pov || []; readOnly: !!card.d.readonly }
    Field { width: parent.width; label: card.d.wants || ""; hint: books.t.toDefine; value: card.d.goal || ""; readOnly: !!card.d.readonly; onChanged: v => card.set("goal", v) }
    Field { width: parent.width; label: books.t.obstacle; hint: books.t.toDefine; value: card.d.obstacle || ""; readOnly: !!card.d.readonly; onChanged: v => card.set("obstacle", v) }
    Field { width: parent.width; label: books.t.outcome; hint: books.t.toDefine; value: card.d.outcome || ""; readOnly: !!card.d.readonly; onChanged: v => card.set("outcome", v) }
    Refs { width: parent.width; label: books.t.present; field: "who"; scene: card.scene; values: card.d.who || []; readOnly: !!card.d.readonly }
    RowLayout {
        width: parent.width
        spacing: 6
        Field { id: when; Layout.fillWidth: true; label: books.t.when; hint: books.t.datePh; value: card.d.date || ""; readOnly: !!card.d.readonly; line: true; onChanged: v => card.set("date", v) }
        OButton { visible: !card.d.readonly; Layout.alignment: Qt.AlignBottom; kind: "quiet"; height_: 32; implicitWidth: 34; iconName: "calendar"; iconSize: 16; tip: books.t.chooseDate; onClicked: book.chooseDate(this, card.d.iso, iso => card.set("date", iso)) }
    }
    Refs { width: parent.width; label: books.t.where; field: "place"; kind: "place"; scene: card.scene; values: card.d.place || []; readOnly: !!card.d.readonly }
    Refs { width: parent.width; label: books.t.bookThreads; field: "threads"; kind: "thread"; scene: card.scene; values: card.d.threads || []; readOnly: !!card.d.readonly }
    Column {
        width: parent.width
        spacing: 2
        Row { spacing: 7; Say { text: books.t.tension; size: 13; font.weight: Font.DemiBold; muted: true } Say { text: tension.pressed ? Math.round(tension.value) : card.d.tension >= 0 ? card.d.tension : "–"; mono: true; size: 13; font.weight: Font.Bold } }
        Slider {
            id: tension
            width: parent.width; height: 26
            from: 0; to: 10; stepSize: 1; snapMode: Slider.SnapAlways
            enabled: !card.d.readonly
            value: Math.max(0, card.d.tension || 0)
            Accessible.name: books.t.tension
            onPressedChanged: if (!pressed) card.set("tension", Math.round(value))
            onMoved: if (!pressed) card.set("tension", Math.round(value))
            background: Rectangle { x: 0; anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 4; radius: 2; color: theme.c.line; Rectangle { width: tension.visualPosition * parent.width; height: 4; radius: 2; color: theme.c.famSpace } }
            handle: Rectangle { x: tension.visualPosition * (tension.width - width); anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; radius: 8; color: theme.c.card; border.width: 2; border.color: tension.visualFocus ? theme.c.saffron : theme.c.famSpace }
        }
    }
    Column {
        width: parent.width
        spacing: 6
        Say { text: books.t.state; size: 13; font.weight: Font.DemiBold; muted: true }
        States_ { width: parent.width; value: card.d.status === undefined ? 0 : card.d.status; enabled: !card.d.readonly; onPicked: v => card.set("status", v) }
    }
    Say { width: parent.width; text: card.d.size || ""; muted: true; size: 13; wrapMode: Text.WordWrap }
    OButton { visible: books.ornis.on && !card.d.readonly && !!card.scene; height_: 32; font.pixelSize: 13; iconName: "ornis"; iconSize: 15; text: books.t.stuck; onClicked: book.stuck(card.scene) }
}
