// Dictation, as on the web: it records at once, writes what was said, lets Ornis put it in order when one wishes, and keeps the
// sound in the note. What will be written is read again (and changed) before it goes in the open note, or in a new one.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var editor: null                       // the open note, null: a new one
    readonly property var v: ornis.voice
    property string words: ""                       // as said
    property string clean: ""                       // as Ornis wrote them
    property string error: ""
    property int request: -1
    property bool keep: true
    property var levels: []
    readonly property bool done: words !== "" && request < 0
    signal noted(string key)
    width: Math.min(620, parent ? parent.width - 48 : 620)
    title: app.t.dictation
    guard: done

    function start(e) {
        editor = e || null
        words = clean = error = ""; request = -1; keep = true
        levels = Array(56).fill(0.06)
        open()
        v.start()
    }
    // « Réessayer »: what went wrong goes away first, else the same answer looks like a button that does nothing
    Timer { id: again; interval: 350; onTriggered: if (dialog.visible) dialog.start(dialog.editor) }
    function put(text) {
        const key = editor ? editor.key : ""
        if (editor) editor.flush()
        const out = capture.voice(key, text, keep)
        if (out.insert) editor.insertAt(editor.cursor(), out.insert)
        else noted(out.key)
        close()
    }
    onClosed: { if (v.recording) v.cancel(); v.forget(); request = -1 }
    Connections {
        target: dialog.visible ? dialog.v : null
        function onText(said) {
            dialog.words = said
            written.text = said
            if (desk.prefs.cleanVoice) dialog.request = ornis.ask("voice", { text: said })
        }
        function onFailed(message) { dialog.error = message }
    }
    Connections {
        target: ornis
        function onAnswered(id, kind, value) { if (id === dialog.request) { dialog.request = -1; dialog.clean = String(value); written.text = dialog.clean } }
        function onFailed(id, kind, message) { if (id === dialog.request) { dialog.request = -1; dialog.error = message } }
    }
    Timer {
        running: dialog.visible && dialog.v.recording
        interval: 80; repeat: true
        onTriggered: { const l = dialog.levels.slice(1); l.push(Math.max(0.06, dialog.v.level || 0)); dialog.levels = l }
    }

    RowLayout {
        visible: dialog.v.recording
        Layout.fillWidth: true
        spacing: 12
        Rectangle {
            implicitWidth: 11; implicitHeight: 11; radius: 5.5; color: dialog.c.danger
            SequentialAnimation on opacity {
                running: dialog.v.recording && Qt.styleHints.reduceMotion !== true; loops: Animation.Infinite
                NumberAnimation { to: 0.3; duration: 600 }
                NumberAnimation { to: 1; duration: 600 }
            }
        }
        Text {
            textFormat: Text.PlainText
            text: Math.floor(dialog.v.elapsed / 60) + ":" + String(dialog.v.elapsed % 60).padStart(2, "0")
            font.family: "JetBrains Mono"; font.pixelSize: 15
            color: dialog.c.text
        }
        Row {
            id: wave
            Layout.fillWidth: true
            Layout.preferredHeight: 44
            clip: true
            spacing: 3
            Repeater {
                model: 56
                Rectangle {
                    required property int index
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.max(2, (wave.width - 55 * 3) / 56); radius: 1.5
                    height: Math.max(3, 44 * (dialog.levels[index] || 0.06))
                    color: dialog.c.famOrganize
                }
            }
        }
    }
    Text {
        textFormat: Text.PlainText
        visible: dialog.v.recording
        Layout.fillWidth: true
        text: app.t.speak_now
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: dialog.c.muted
    }
    OrnisThinking { visible: dialog.v.busy || dialog.request >= 0; text: dialog.v.busy ? app.t.dictate_busy : app.t.ornis_working }
    Text {
        textFormat: Text.PlainText
        visible: dialog.error !== ""
        Layout.fillWidth: true
        text: dialog.error
        wrapMode: Text.WordWrap
        font.family: "Schibsted Grotesk"; font.pixelSize: 14
        color: dialog.c.danger
    }
    RowLayout {
        visible: dialog.done && dialog.clean !== ""
        spacing: 8
        Icon { name: "ornis-mascot"; size: 24 }
        Text { textFormat: Text.PlainText; text: app.t.cleaned_by_ornis; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold; color: dialog.c.muted }
    }
    OTextArea {
        id: written
        visible: dialog.done
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(320, Math.max(120, implicitHeight))
        Accessible.name: app.t.your_note
    }
    OSwitch {
        visible: !dialog.done
        text: app.t.clean_at_end
        checked: !!desk.prefs.cleanVoice
        onToggled: desk.setPref("cleanVoice", checked)
        ToolTip.text: app.t.clean_at_end_sub; ToolTip.visible: hovered; ToolTip.delay: 450
    }
    OSwitch {
        text: app.t.keep_sound
        checked: dialog.keep
        onToggled: dialog.keep = checked
        ToolTip.text: app.t.keep_sound_sub; ToolTip.visible: hovered; ToolTip.delay: 450
    }
    footer: [
        Item { Layout.fillWidth: true },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { visible: dialog.done && dialog.clean !== ""; text: app.t.keep_words; onClicked: dialog.put(dialog.words) },
        OButton { visible: dialog.error !== "" && dialog.words === "" && !dialog.v.recording; text: app.t.retry; iconName: "refresh"; onClicked: { dialog.error = ""; again.restart() } },
        OButton { visible: dialog.v.recording; kind: "primary"; text: app.t.finish; onClicked: dialog.v.stop() },
        OButton { visible: dialog.done; kind: "primary"; text: dialog.editor ? app.t.add_to_note : app.t.save; enabled: written.text.trim() !== ""; onClicked: dialog.put(written.text) }
    ]
}
