// « Ajouter avec Ornis »: a text, a photo, a voice; the tasks it holds, to check before they are added. d: {mode, text, links, ctx}
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"
import "look.js" as Look

Win {
    id: w
    property string mode: d.mode || "text"
    property var items: null
    property string busy
    property string shot
    readonly property var foot: items ? tasks.read("items", [items]) : ({ n: 0, addTasks: "" })
    readonly property var voice: ornis.voice
    title: app.words.addOrnis
    width: Math.min(620, parent ? parent.width - 32 : 620)
    guard: true
    function state() { return items && items.length ? "found" + items.length : area.text.trim() }
    function read_() { const s = area.text.trim(); if (s === "") { area.forceActiveFocus(); return } tasks.act("stopOrnis", []); items = null; busy = "aiReading"; tasks.act("ornisRead", [s]) }
    function photo(path) { shot = String(path).indexOf("file:") === 0 ? String(path) : "file://" + path; mode = "photo"; items = null; busy = "photoReading"; tasks.act("stopOrnis", []); tasks.act("ornisPhoto", [String(path)]) }
    function turn(m) {
        if (voice.recording) voice.cancel()
        mode = m; items = null
        if (m === "voice") { if (voice.available) voice.start(); else win.say(app.words.micNo) } else if (m === "photo") { if (!shot) file.open() } else area.forceActiveFocus()
    }
    function go() { if (items && items.length) { const x = items; close(); tasks.act("addMany", [x, d.ctx || null, d.links || []]) } else if (mode === "photo" && area.text.trim() === "") file.open(); else read_() }
    onOpened: {
        area.text = d.mode === "photo" ? "" : d.text || ""
        if (d.mode === "photo" && d.text) photo(d.text)
        else if (mode === "voice") turn("voice")
        else if (mode === "photo") file.open()
        else if (area.text.trim()) read_()
        else area.forceActiveFocus()
    }
    onAboutToHide: { tasks.act("stopOrnis", []); if (voice.recording) voice.cancel() }
    Connections {
        target: tasks
        function onAnswered(name, a) {
            if (name !== "read" && name !== "photo") return
            if (!a.ok) { w.busy = ""; win.say(a.say); return }
            if (name === "photo") { area.text = a.found; if (!a.found) { w.busy = ""; win.say(app.words.photoEmpty) } else w.read_() }
            else { w.busy = ""; w.items = a.found; if (!a.found.length) win.say(app.words.aiNothing) }
        }
    }
    Connections {
        target: w.voice
        function onText(t) { if (!t) { win.say(app.words.voiceEmpty); return } area.text = (area.text.trim() ? area.text.trim() + "\n" : "") + t; w.read_() }
        function onFailed(message) { win.say(message) }
    }
    FileDialog { id: file; nameFilters: [app.words.photo + " (*.jpg *.jpeg *.png *.webp *.gif *.heic *.bmp)"]; onAccepted: w.photo(selectedFile) }
    Seg { Layout.fillWidth: true; wide: true; value: w.mode; onPicked: v => w.turn(v); options: [{ v: "text", icon: "note", t: app.words.aText }, { v: "photo", icon: "image", t: app.words.photo }, { v: "voice", icon: "mic", t: app.words.dictate }] }
    OTextArea {
        id: area
        visible: w.mode === "text" || text.trim() !== ""
        Layout.fillWidth: true; Layout.preferredHeight: Math.max(120, Math.min(220, textArea.implicitHeight + 4))
        placeholderText: app.words.aiPh
        Accessible.name: app.words.aiText
        onTextChanged: if (activeFocus && w.items) w.items = null
        Keys.onPressed: event => { if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && event.modifiers & Qt.ControlModifier) { w.go(); event.accepted = true } }
    }
    ColumnLayout {
        visible: w.mode === "voice" && !w.items && w.busy === "" && !w.voice.busy
        Layout.fillWidth: true; Layout.topMargin: 10; Layout.bottomMargin: 10; spacing: 12
        AbstractButton {
            id: mic
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: 84; implicitHeight: 84
            hoverEnabled: true; focusPolicy: Qt.TabFocus
            Accessible.name: app.words[w.voice.recording ? "stopRec" : "dictate"]
            onClicked: w.voice.toggle()
            background: Item {
                Rectangle { anchors.centerIn: parent; width: 84 + 40 * (w.voice.recording ? w.voice.level : 0); height: width; radius: width / 2; color: Qt.alpha(theme.c.saffron, 0.25); Behavior on width { NumberAnimation { duration: 90 } } }
                Rectangle { anchors.fill: parent; radius: 42; color: w.voice.recording ? theme.c.saffron : mic.hovered ? theme.c.actionHover : theme.c.action; border.width: mic.visualFocus ? 3 : 0; border.color: theme.c.text }
            }
            contentItem: Item { Icon { anchors.centerIn: parent; name: w.voice.recording ? "check" : "mic"; size: 34; color: w.voice.recording ? "#1C1400" : theme.c.actionText } }
        }
        Say { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; text: w.voice.recording ? Look.clock(w.voice.elapsed) + "  " + app.words.voiceOn : app.words.voiceLead; color: theme.c.muted }
    }
    Item {
        visible: w.mode === "photo" && !w.items
        Layout.fillWidth: true; Layout.preferredHeight: w.shot ? 220 : 130
        Rectangle { anchors.fill: parent; radius: 10; color: theme.c.bg; border.width: 1; border.color: dropPhoto.containsDrag || photoTap.containsMouse ? theme.c.action : theme.c.line }
        Image { anchors.fill: parent; anchors.margins: 8; visible: w.shot !== ""; source: w.shot; fillMode: Image.PreserveAspectFit; asynchronous: true; autoTransform: true; cache: false; sourceSize.width: 1200 }
        Column { visible: w.shot === ""; anchors.centerIn: parent; spacing: 8; width: parent.width - 40; Icon { anchors.horizontalCenter: parent.horizontalCenter; name: "image"; size: 30; color: theme.c.action } Say { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; text: app.words.photoLead; color: theme.c.muted } }
        MouseArea { id: photoTap; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: file.open() }
        DropArea { id: dropPhoto; anchors.fill: parent; onDropped: drop => { if (drop.hasUrls) { w.photo(drop.urls[0]); drop.accept() } } }
    }
    Thinking { visible: w.busy !== "" || w.voice.busy; Layout.fillWidth: true; text: app.words[w.busy || "voiceReading"] }
    ItemLines { visible: !!w.items && w.items.length > 0; Layout.fillWidth: true; Layout.preferredHeight: implicitHeight; items: w.items || []; onChanged: x => w.items = x }
    footer: [
        Say { Layout.fillWidth: true; text: app.words.aiPrivate; font.pixelSize: 12; wrapMode: Text.Wrap; maximumLineCount: 3; color: theme.c.muted },
        OButton { kind: "primary"; text: w.items && w.items.length ? w.foot.addTasks : app.words.findTasks; enabled: w.busy === "" && !w.voice.recording && !w.voice.busy && (!w.items || !w.items.length || w.foot.n > 0); onClicked: w.go() }
    ]
}
