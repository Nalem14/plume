// « Ranger »: Ornis proposes a list, a day, tags for what has none; nothing changes before « Appliquer ». d: {text}
import QtQuick
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var items: null
    readonly property int n: (items || []).filter(x => !x.off).length
    title: app.words.tidy
    width: Math.min(600, parent ? parent.width - 32 : 600)
    onOpened: tasks.act("ornisTidy", [])
    onAboutToHide: tasks.act("stopOrnis", [])
    Connections { target: tasks; function onAnswered(name, a) { if (name !== "tidy") return; if (a.ok) w.items = a.found; else { w.close(); win.say(a.say) } } }
    Thinking { visible: !w.items; Layout.fillWidth: true; text: w.d.text || "" }
    Say { visible: !!w.items; Layout.fillWidth: true; text: w.items && w.items.length ? app.words.tidyLead : app.words.tidyNothing; wrapMode: Text.Wrap; color: theme.c.muted }
    ItemLines { visible: !!w.items; edits: false; Layout.fillWidth: true; Layout.preferredHeight: implicitHeight; items: w.items || []; onChanged: x => w.items = x }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.words.cancel; onClicked: w.close() },
        OButton { kind: "primary"; text: !w.items ? app.words.adopt : w.items.length ? app.count("applyN", w.n) : app.words.done; enabled: !!w.items && (w.items.length === 0 || w.n > 0); onClicked: { const x = w.items; w.close(); if (x.length) tasks.act("tidied", [x]) } }
    ]
}
