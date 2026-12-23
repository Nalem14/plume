// A photo read as text: the photo on one side, what Ornis read of it on the other, to correct before it goes in the note.
import QtCore as Std
import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

ODialog {
    id: dialog
    property var editor: null
    property string path: ""
    property int request: -1
    property string error: ""
    signal noted(string key)
    readonly property bool wide: width > 640
    width: Math.min(880, parent ? parent.width - 48 : 880)
    title: app.t.photo_text
    guard: true

    function start(e) { editor = e || null; picker.open() }
    function take(url) {
        path = capture.small(url)
        error = ""
        read.text = ""
        if (!path) { win.toast.show(app.t.photo_type); return }
        open()
        request = ornis.photo(path)
    }
    function put(text) {
        const key = editor ? editor.key : ""
        if (editor) editor.flush()
        const out = capture.photo(key, text, path)
        if (out.insert) editor.insertAt(editor.cursor(), out.insert)
        else noted(out.key)
        close()
    }
    onClosed: request = -1
    FileDialog {
        id: picker
        title: app.t.photo_text
        nameFilters: ["Images (*.jpg *.jpeg *.png *.webp *.heic *.heif *.avif *.bmp *.tif *.tiff)"]
        currentFolder: Std.StandardPaths.writableLocation(Std.StandardPaths.PicturesLocation)
        onAccepted: dialog.take(String(selectedFile))
    }
    Connections {
        target: ornis
        function onAnswered(id, kind, value) { if (id === dialog.request) { dialog.request = -1; read.text = String(value || ""); if (!read.text) dialog.error = app.t.nothing_read } }
        function onFailed(id, kind, message) { if (id === dialog.request) { dialog.request = -1; dialog.error = message } }
    }

    component Head: Text { textFormat: Text.PlainText; font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.Bold; color: dialog.c.muted }
    GridLayout {
        Layout.fillWidth: true
        columns: dialog.wide ? 2 : 1
        columnSpacing: 20; rowSpacing: 14
        uniformCellWidths: dialog.wide
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            spacing: 8
            Head { text: app.t.your_photo }
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: dialog.wide ? 380 : 220
                radius: 8; color: dialog.c.hover; clip: true
                Image { anchors.fill: parent; anchors.margins: 6; source: dialog.path ? "file://" + (dialog.path[0] === "/" ? "" : "/") + dialog.path : ""; fillMode: Image.PreserveAspectFit; asynchronous: true; autoTransform: true }
            }
        }
        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            spacing: 8
            Head { text: app.t.what_ornis_read }
            OrnisThinking { visible: dialog.request >= 0 }
            Text {
                textFormat: Text.PlainText
                visible: dialog.error !== ""
                Layout.fillWidth: true
                text: dialog.error
                wrapMode: Text.WordWrap
                font.family: "Schibsted Grotesk"; font.pixelSize: 14
                color: dialog.c.danger
            }
            OTextArea { id: read; visible: dialog.request < 0 && dialog.error === ""; Layout.fillWidth: true; Layout.preferredHeight: dialog.wide ? 380 : 220; Accessible.name: app.t.what_ornis_read }
        }
    }
    footer: [
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: /==[^=]+==/.test(read.text) ? app.t.unsure_words.replace(/^[^:]+/, "==…==") : ""; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: dialog.c.muted },
        OButton { text: app.t.cancel; onClicked: dialog.close() },
        OButton { text: app.t.image_only; onClicked: dialog.put("") },
        OButton { kind: "primary"; text: dialog.editor ? app.t.add_to_note : app.t.save; enabled: read.text.trim() !== ""; onClicked: dialog.put(read.text) }
    ]
}
