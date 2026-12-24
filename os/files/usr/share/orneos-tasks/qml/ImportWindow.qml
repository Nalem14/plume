// Bring tasks from another app: where to find the file, then each of its lists and where it goes. d: {from, files}
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

Win {
    id: w
    property var got: null                         // {lists, found, done, bad}
    property var into: ({})
    property bool closed: false                    // the done ones too
    property int from: 0
    property bool reading: (d.files || []).length > 0
    property real part: -1                         // bringing them in: 0 to 1
    readonly property var foot: got ? tasks.read("importFoot", [into, closed]) : ({ n: 0, text: "" })
    title: app.words.importTitle
    width: Math.min(600, parent ? parent.width - 32 : 600)
    closePolicy: part >= 0 ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
    function take(urls) { reading = true; got = null; tasks.act("readFiles", [urls.map(String)]) }
    Connections {
        target: tasks
        function onAnswered(name, a) {
            if (name === "import") { const t = {}; a.lists.forEach(l => t[l.name] = l.into); w.into = t; w.got = a; w.reading = false }
            else if (name === "importing") { if (a.done) w.close(); else w.part = a.of ? a.n / a.of : 1 }
        }
    }
    FileDialog { id: file; fileMode: FileDialog.OpenFiles; nameFilters: ["(*.ics *.csv *.json *.txt *.md *.zip)", "(*)"]; onAccepted: w.take(selectedFiles) }
    Flow {
        visible: !w.got
        Layout.fillWidth: true; spacing: 6
        Repeater { model: w.d.from || []; Pick { required property var modelData; required property int index; text: modelData.label; on: w.from === index; onClicked: w.from = index } }
    }
    Say { visible: !w.got && !!w.d.from; Layout.fillWidth: true; text: w.d.from ? w.d.from[w.from].how : ""; wrapMode: Text.Wrap; lineHeight: 1.25; color: theme.c.muted }
    Item {
        visible: !w.got
        Layout.fillWidth: true; Layout.preferredHeight: 130
        Rectangle { anchors.fill: parent; radius: 10; color: drop_.containsDrag ? theme.c.tint : theme.c.bg; border.width: drop_.containsDrag ? 2 : 1; border.color: drop_.containsDrag || tap.containsMouse ? theme.c.action : theme.c.line }
        Column { visible: !w.reading; anchors.centerIn: parent; width: parent.width - 40; spacing: 8; Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "import"; size: 30; color: theme.c.action } Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: app.words.impDrop; wrapMode: Text.Wrap; font.weight: Font.Medium } }
        Thinking { visible: w.reading; anchors.centerIn: parent; text: app.words.impReading }
        MouseArea { id: tap; anchors.fill: parent; enabled: !w.reading; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: file.open() }
        DropArea { id: drop_; anchors.fill: parent; onDropped: drop => { if (drop.hasUrls) { w.take(drop.urls); drop.accept() } } }
    }
    Say { visible: !!w.got; Layout.fillWidth: true; text: !w.got ? "" : w.got.found + w.got.done ? app.count("impFound", w.got.found) : app.words.impNone; font.weight: Font.DemiBold; font.pixelSize: 16; wrapMode: Text.Wrap }
    Notice { visible: !!w.got && w.got.bad.length > 0; Layout.fillWidth: true; Layout.preferredHeight: implicitHeight; bad: true; icon: "warning"; text: w.got ? app.say("impBad", { f: w.got.bad.join(", ") }) : "" }
    Repeater {
        model: w.got ? w.got.lists : []
        Field {
            id: line
            required property var modelData
            readonly property var here: tasks.menu("importInto", [w.into[modelData.name]]).find(x => x.checked) || ({})
            label: modelData.name; sub: app.count("nTasks", w.closed ? modelData.all : modelData.n)
            Icon { name: "arrow"; size: 16; color: theme.c.muted }
            Drop { id: where; most: 230; text: line.here.label || ""; enabled: w.part < 0; onClicked: win.menus.show("importInto", [w.into[line.modelData.name]], where, null, v => w.into = Object.assign({}, w.into, { [line.modelData.name]: v })) }
        }
    }
    Field { visible: !!w.got && w.got.done > 0; label: app.words.impDone; sub: w.got ? app.count("nTasks", w.got.done) : ""; OSwitch { checked: w.closed; enabled: w.part < 0; Accessible.name: app.words.impDone; onToggled: w.closed = checked } }
    Rectangle { visible: w.part >= 0; Layout.fillWidth: true; Layout.preferredHeight: 6; radius: 3; color: theme.c.line; Rectangle { width: parent.width * Math.max(0, w.part); height: 6; radius: 3; color: theme.c.action; Behavior on width { NumberAnimation { duration: 120 } } } }
    footer: [
        Say { Layout.fillWidth: true; text: app.t.import_private; font.pixelSize: 12; wrapMode: Text.Wrap; maximumLineCount: 3; color: theme.c.muted },
        OButton { visible: !!w.got && w.got.lists.length > 0 && w.part < 0; text: app.words.impChoose; onClicked: file.open() },
        OButton { kind: "primary"; text: w.got && w.got.lists.length ? w.foot.text : app.words.impChoose; enabled: !w.reading && w.part < 0 && (!w.got || !w.got.lists.length || w.foot.n > 0); onClicked: { if (w.got && w.got.lists.length) { w.part = 0; tasks.act("addFiles", [w.into, w.closed]) } else file.open() } }
    ]
}
