// The tags of one or several tasks: a click puts or takes one, a new word makes a new one. d: {keys}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    title: app.words.tags
    width: Math.min(380, parent ? parent.width - 32 : 380)
    function again() { const was = s.at; s.rows = tasks.read("tags", [d.keys, s.text]).map(x => Object.assign({}, x, { title: x.label })); if (was >= 0 && was < s.rows.length) s.at = was }
    onOpened: { again(); s.field.forceActiveFocus() }
    Connections { target: tasks; function onPageChanged() { w.again() } function onCardChanged() { w.again() } }
    SearchList { id: s; Layout.fillWidth: true; hint: app.words.tagPh; onTyped: w.again(); onTaken: x => { tasks.act(x.do[0], x.do[1]); if (text !== "") text = ""; else w.again() } }
    footer: [ Item { Layout.fillWidth: true }, OButton { kind: "primary"; text: app.words.done; onClicked: w.close() } ]
}
