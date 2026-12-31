// « Écrire à plusieurs »: the folder of the book, with the people who write in it or read it
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: share
    property string key
    property var sheet: ({ title: "", owner: "" })
    property var people: []
    property var found: null                          // null: nothing asked
    width: Math.min(520, parent ? parent.width - 48 : 520)
    title: sheet.title
    function start(k) { key = k; sheet = books.share.sheet(k); people = books.share.people(k); found = null; who.text = ""; books.share.load(k); open(); Qt.callLater(() => who.forceActiveFocus()) }
    function add(p) { books.share.add(key, p.type, p["with"], p.name, edit.checked); who.text = ""; found = null; who.forceActiveFocus() }
    Connections { target: books.share; enabled: share.visible; function onPeopleChanged(k) { if (k === share.key) share.people = books.share.people(k) } function onFound(words, rows) { if (words === who.text) share.found = rows } }
    Timer { id: soon; interval: 280; onTriggered: books.share.find(share.key, who.text) }
    component Person: RowLayout {
        id: one
        property string name
        property string sub: ""
        property int kind: 0
        default property alias acts: slot.data
        Layout.fillWidth: true; spacing: 12
        Rectangle { implicitWidth: 34; implicitHeight: 34; radius: 17; color: theme.c.tint; Say { visible: one.kind === 0; anchors.centerIn: parent; text: (w => (w[0][0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase())((one.name || "?").trim().split(/\s+/)); size: 13; font.weight: Font.Bold; color: theme.c.tintText } Icon { visible: one.kind !== 0; anchors.centerIn: parent; name: "people"; size: 17; color: theme.c.tintText } }
        Column { Layout.fillWidth: true; Say { width: parent.width; text: one.name; size: 15; font.weight: Font.DemiBold; elide: Text.ElideRight } Say { visible: text !== ""; width: parent.width; text: one.sub; size: 13; muted: true; elide: Text.ElideRight } }
        Row { id: slot; spacing: 6 }
    }
    Say { Layout.fillWidth: true; text: books.t.shareDir_s; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    Say { visible: !notes.online; Layout.fillWidth: true; text: app.t.error_offline_action; color: theme.c.saffronInk; size: 13.5; wrapMode: Text.WordWrap }
    OTextField { id: who; objectName: "coauthor"; Layout.fillWidth: true; iconName: "search"; placeholderText: app.t.share_search; Accessible.name: app.t.share_search; enabled: notes.online; onTextChanged: if (text.trim().length > 1) soon.restart(); else { soon.stop(); share.found = null } onAccepted: if (share.found && share.found.length) share.add(share.found[0]) }
    OSwitch { id: edit; checked: true; text: app.t.share_can_edit }
    Say { visible: share.found !== null && !share.found.length; Layout.fillWidth: true; text: app.t.share_nobody; muted: true; size: 14; wrapMode: Text.WordWrap }
    Repeater { model: share.found || []; Person { required property var modelData; name: modelData.name; kind: modelData.type; sub: modelData.type === 0 ? modelData.sub || modelData["with"] : modelData.type === 1 ? app.t.share_kind_group : app.t.share_kind_team; OButton { height_: 32; text: app.t.share_add; Accessible.name: app.t.share_add + ", " + modelData.name; onClicked: share.add(modelData) } } }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: theme.c.line }
    Person { visible: name !== ""; name: share.sheet.owner; sub: app.t.share_owner }
    Repeater {
        model: share.people
        Person {
            required property var modelData
            name: modelData.name; kind: modelData.type; sub: modelData.type === 1 ? app.t.share_kind_group : modelData.type === 7 ? app.t.share_kind_team : ""; opacity: modelData.pending ? 0.6 : 1
            OSwitch { anchors.verticalCenter: parent.verticalCenter; text: app.t.share_can_edit; Accessible.name: app.t.share_can_edit + ", " + modelData.name; checked: modelData.editable; enabled: notes.online && !modelData.pending; onToggled: books.share.setRight(share.key, modelData.id, checked) }
            OButton { kind: "quiet"; height_: 32; implicitWidth: 32; iconName: "close"; iconSize: 14; tip: app.t.share_stop; enabled: notes.online && !modelData.pending; onClicked: books.share.remove(share.key, modelData.id) }
        }
    }
    footer: [Item { Layout.fillWidth: true }, OButton { kind: "primary"; text: app.t.done; onClicked: share.close() }]
}
