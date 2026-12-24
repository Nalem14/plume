// A smart list: what a task must be to be in it; how many fit is said at once. d: {fresh, q}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var q: d.q || ({ lists: [], tags: [] })
    readonly property var r: tasks.read("smart", [q])
    title: app.words[d.fresh ? "newSmart" : "editSmart"]
    width: Math.min(560, parent ? parent.width - 32 : 560)
    function put(k, v) { q = Object.assign({}, q, { [k]: v }) }
    function flip(k, v) { put(k, q[k].indexOf(v) >= 0 ? q[k].filter(x => x !== v) : q[k].concat([v])) }
    function several(k, item) { win.menus.showItems(r[k].map(x => x.head ? x : Object.assign({}, x, { again: true })), item, null, v => { w.flip(k, v); Qt.callLater(() => w.several(k, item)) }) }
    function ok() { if (name.text.trim() === "") { name.forceActiveFocus(); return } const out = Object.assign({}, q, { name: name.text.trim() }); close(); tasks.act("saveSmart", [out]) }
    onOpened: { name.text = q.name || ""; words.text = q.text || ""; if (d.fresh) name.forceActiveFocus() }
    OTextField { id: name; Layout.fillWidth: true; placeholderText: app.words.smartPh; Accessible.name: app.words.name; maximumLength: 80; onAccepted: w.ok() }
    Field { label: app.words.lists; Drop { id: listsBtn; text: w.r.listsText; onClicked: w.several("lists", listsBtn) } }
    Field { label: app.words.due; Choice { k: "due" } }
    Field { label: app.words.duration; Choice { k: "minutes" } }
    Field { label: app.words.priority; Choice { k: "priority" } }
    Field { label: app.words.tags; Drop { id: tagsBtn; text: w.r.tagsText; onClicked: w.several("tags", tagsBtn) } }
    Field { label: app.words.givenToHead; Choice { k: "who" } }
    Field { label: app.words.pinnedOnly; OSwitch { checked: !!w.q.flagged; Accessible.name: app.words.pinnedOnly; onToggled: w.put("flagged", checked) } }
    Field { label: app.words.contains; OTextField { id: words; implicitWidth: 230; Accessible.name: app.words.contains; onTextEdited: w.put("text", text) } }
    Field { label: app.words.match; Choice { k: "match" } }
    Swatches { Layout.fillWidth: true; none: true; value: w.q.color || ""; onPicked: c => w.put("color", c) }
    footer: [
        Say { text: w.r.fit; font.weight: Font.DemiBold; color: theme.c.famOrganize; Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: app.words.save; enabled: name.text.trim() !== ""; onClicked: w.ok() }
    ]
    component Choice: OComboBox { property string k; implicitWidth: 230; model: w.r[k]; Component.onCompleted: select(w.q[k]); onActivated: w.put(k, currentValue); onModelChanged: select(w.q[k]) }
}
