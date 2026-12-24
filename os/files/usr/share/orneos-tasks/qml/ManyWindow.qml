// Several lines pasted: as many tasks, to check before they are added; or one task, the rest in its note. d: {text, ctx, items, title}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var items: d.items || []
    readonly property var foot: tasks.read("items", [items])
    title: d.title || ""
    width: Math.min(600, parent ? parent.width - 32 : 600)
    Say { Layout.fillWidth: true; text: app.words.pasteLead; wrapMode: Text.Wrap; color: theme.c.muted }
    ItemLines { Layout.fillWidth: true; Layout.preferredHeight: implicitHeight; items: w.items; onChanged: x => w.items = x }
    footer: [
        OButton { text: app.words.asOne; onClicked: { w.close(); tasks.act("addAsOne", [w.d.text, w.d.ctx || null]) } },
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: w.foot.add; enabled: w.foot.n > 0; onClicked: { w.close(); tasks.act("addMany", [w.items, w.d.ctx || null]) } }
    ]
}
