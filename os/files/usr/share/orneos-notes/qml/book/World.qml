// The world: a card for each character, place and thread, who knows which secret and since when, the ties between people, the research
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "ink.js" as Ink

Item {
    id: world
    readonly property var c: theme.c
    readonly property bool ro: !!books.head.readonly
    readonly property bool narrow: width < 860
    property string at: ""                            // a card, « secrets » or « links »
    property bool one: false                          // narrow: the card rather than the list
    property var groups: []
    function read() {
        if (!books.key) return
        groups = books.world()
        if (/^k/.test(at) && !groups.some(g => g.rows.some(r => r.key === at)) && !books.fiche(at).key) at = first()
        if (at === "" ) at = first()
    }
    function first() { for (const g of groups.slice(0, 3)) if (g.rows.length) return g.rows[0].key; return "" }
    function begin(a) { read(); if (a.key) show(a.key) }
    function show(key) { const f = /^k/.test(key) ? books.fiche(key) : null; books.flush(); at = f && f.kind === "secret" ? "secrets" : f && !f.key ? first() : key; one = true; page.contentY = 0 }
    Connections { target: books; function onChanged() { world.read() } }
    function add(kind) { book.ask(({ person: books.t.newPerson, place: books.t.newPlace, thread: books.t.newThread, research: books.t.newResearch })[kind], "", kind === "thread" ? books.t.threadPh : books.t.name, v => { const key = books.newCard(kind, v).split(" ")[0]; world.show(key) }) }
    component Entry: AbstractButton {
        id: entry
        property string target; property var face; property string sub; property string iconName
        readonly property bool on: world.at === target && !(world.narrow && !world.one)
        width: parent ? parent.width : 0; height: 50
        hoverEnabled: true
        Accessible.name: text + ", " + sub
        onClicked: { books.flush(); world.at = target; world.one = true; page.contentY = 0 }
        background: Item { Surface { anchors.fill: parent; visible: entry.on; radius: 8 } Rectangle { anchors.fill: parent; radius: 8; visible: !entry.on; color: entry.hovered ? Qt.alpha(theme.c.text, 0.05) : "transparent" } Rectangle { visible: entry.visualFocus; anchors.fill: parent; radius: 8; color: "transparent"; border.width: 2; border.color: theme.c.saffron } }
        contentItem: Item { CardFace { id: f; x: 10; anchors.verticalCenter: parent.verticalCenter; face: entry.face || ({}); iconName: entry.iconName } Column { x: 57; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 65; Say { width: parent.width; text: entry.text; size: 14.5; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: entry.sub; size: 12.5; muted: true; elide: Text.ElideRight } } }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Flickable {
            id: list
            visible: !world.narrow || !world.one
            Layout.fillHeight: true; Layout.fillWidth: world.narrow; Layout.preferredWidth: 284
            contentHeight: rows.height + 50
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            Column {
                id: rows
                x: 8; width: parent.width - 16
                Repeater {
                    model: world.groups
                    Column {
                        id: group
                        required property var modelData
                        width: parent.width
                        visible: modelData.rows.length > 0 || !world.ro
                        RowLayout { width: parent.width; height: 44; Say { Layout.fillWidth: true; Layout.topMargin: 12; leftPadding: 10; text: group.modelData.title; size: 13; font.weight: Font.Bold; muted: true } OButton { visible: !world.ro; Layout.topMargin: 12; kind: "quiet"; height_: 28; implicitWidth: 30; iconName: "plus"; iconSize: 15; tip: ({ person: books.t.newPerson, place: books.t.newPlace, thread: books.t.newThread, research: books.t.newResearch })[group.modelData.kind]; onClicked: world.add(group.modelData.kind) } }
                        Repeater { model: group.modelData.rows; Entry { required property var modelData; target: modelData.key; text: modelData.name; sub: modelData.sub; face: modelData.face } }
                        Say { visible: !group.modelData.rows.length; x: 10; width: parent.width - 20; text: ({ person: books.t.peopleNone_s, place: books.t.placesNone, thread: books.t.threadsNone, research: books.t.researchNone })[group.modelData.kind]; muted: true; size: 13; wrapMode: Text.WordWrap; lineHeight: 1.2 }
                    }
                }
                Say { height: 44; verticalAlignment: Text.AlignBottom; bottomPadding: 8; leftPadding: 10; text: books.t.together; size: 13; font.weight: Font.Bold; muted: true }
                Entry { target: "secrets"; text: books.t.whoKnows; sub: { world.groups; return books.count("secretsN", books.secretsCount()) } iconName: "lock"; face: ({ color: "prune" }) }
                Entry { target: "links"; text: books.t.ties; sub: books.t.ties_s; iconName: "link"; face: ({ color: "prune" }) }
            }
        }
        Rectangle { Layout.fillHeight: true; Layout.preferredWidth: 1; color: world.c.line; visible: list.visible && page.visible }
        Flickable {
            id: page
            objectName: "worldPage"
            visible: !world.narrow || world.one
            Layout.fillWidth: true; Layout.fillHeight: true
            contentHeight: stage.y + stage.height + 80
            clip: true; boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
            OButton { visible: world.narrow; x: 10; y: 10; kind: "quiet"; iconName: "chevronLeft"; iconSize: 14; text: books.t.cards; onClicked: world.one = false }
            Loader {
                id: stage
                objectName: "worldStage"
                readonly property real side: page.width < 700 ? 16 : 40
                x: Math.max(side, (page.width - 960) / 2); y: world.narrow ? 54 : 26
                width: Math.min(960, page.width - 2 * side)
                sourceComponent: world.at === "secrets" ? secrets_ : world.at === "links" ? ties_ : world.at ? fiche_ : none_
            }
        }
    }
    Component { id: none_; Panel { title: books.t.worldNone; Say { width: parent.width; text: books.t.worldNone_s; muted: true; size: 14.5; lineHeight: 1.25; wrapMode: Text.WordWrap } Flow { visible: !world.ro; width: parent.width; spacing: 8; topPadding: 6; OButton { kind: "primary"; iconName: "plus"; text: books.t.newPerson; onClicked: world.add("person") } OButton { iconName: "plus"; text: books.t.newPlace; onClicked: world.add("place") } } } }
    Component { id: fiche_; Fiche { card: world.at } }
    Component { id: secrets_; Secrets {} }
    Component { id: ties_; Ties {} }
}
