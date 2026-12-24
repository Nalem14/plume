// One thing to write: a name, an address, a length. d: {title, text, value, hint, label, do}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    title: d.title || ""
    width: Math.min(440, parent ? parent.width - 32 : 440)
    function ok() { const v = field.text.trim(); if (v === "") { field.forceActiveFocus(); return } close(); if (d.then) d.then(v); else tasks.act(d.do[0], d.do[1].concat([v])) }
    onOpened: { field.text = d.value || ""; field.forceActiveFocus(); field.selectAll() }
    Say { visible: !!w.d.text; Layout.fillWidth: true; text: w.d.text || ""; wrapMode: Text.Wrap; color: theme.c.muted }
    OTextField { id: field; Layout.fillWidth: true; placeholderText: w.d.hint || ""; maximumLength: 500; Accessible.name: w.title; onAccepted: w.ok() }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: w.d.label || app.words.save; enabled: field.text.trim() !== ""; onClicked: w.ok() }
    ]
}
