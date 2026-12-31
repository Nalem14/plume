// Asking Ornis for a reading: which ones, of what, and what it should take
import QtQuick
import QtQuick.Layouts
import "../components"

ODialog {
    id: ask
    property var picked: []
    property var scopes: []
    property string scope: "all"
    property var said: ({ text: "", can: false })
    readonly property var all: ["str", "coh", "voi", "ryt", "sty", "typ"]
    title: books.t.rvAsk
    width: Math.min(660, parent ? parent.width - 48 : 660)
    function start(here) {
        books.flush()
        scopes = books.ornis.scopes(here || "")
        if (!scopes.length) { win.toast.show(books.t.rvNothing); return }
        picked = all; scope = scopes[0].value
        weigh(); open()
    }
    function weigh() { said = books.ornis.weigh(picked, scope) }
    Say { Layout.fillWidth: true; text: books.t.rvAskLead; muted: true; size: 14; wrapMode: Text.WordWrap; lineHeight: 1.2 }
    GridLayout {
        Layout.fillWidth: true
        columns: ask.width > 520 ? 2 : 1; columnSpacing: 8; rowSpacing: 8
        Repeater {
            model: ask.all
            Way {
                required property string modelData
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 10
                iconName: ({ str: "list", coh: "clock", voi: "chat", ryt: "sliders", sty: "edit", typ: "text" })[modelData]
                text: books.t["ps_" + modelData]; sub: books.t["ps_" + modelData + "_s"]; on: ask.picked.indexOf(modelData) >= 0
                onClicked: { ask.picked = on ? ask.picked.filter(p => p !== modelData) : ask.all.filter(p => p === modelData || ask.picked.indexOf(p) >= 0); ask.weigh() }
            }
        }
    }
    Say { visible: ask.scopes.length > 1; text: books.t.rvWhat; size: 14.5; font.weight: Font.DemiBold }
    RowLayout {
        visible: ask.scopes.length > 1
        Layout.fillWidth: true; spacing: 8
        Repeater { model: ask.scopes; Way { required property var modelData; Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredWidth: 10; text: modelData.text; sub: modelData.sub; on: ask.scope === modelData.value; onClicked: { ask.scope = modelData.value; ask.weigh() } } }
    }
    Say { Layout.fillWidth: true; text: ask.said.text; muted: true; size: 13.5; wrapMode: Text.WordWrap }
    footer: [Item { Layout.fillWidth: true }, OButton { text: books.t.cancel; onClicked: ask.close() }, OButton { kind: "primary"; text: books.t.rvGo; enabled: ask.said.can; onClicked: { ask.close(); books.ornis.read(ask.picked, ask.scope); book.go("review") } }]
}
