// On the first line of a block of code: its language (a menu) and « Copier ». NoteText.qml, helper.codes.
import QtQuick
import QtQuick.Controls
import "components"

Row {
    id: bar
    required property var modelData          // {pos, from, to, lang}
    property var note
    readonly property var area: note.area
    readonly property rect at: { area.layoutTick; return area.positionToRectangle(Math.min(modelData.pos, area.length)) }
    objectName: "codeBar"
    x: area.width - area.rightPadding - width
    y: at.y + (at.height - height) / 2
    spacing: 2
    OButton {
        id: lang
        visible: !bar.note.readOnly || bar.modelData.lang !== ""
        enabled: !bar.note.readOnly
        kind: "quiet"; height_: 24; font.pixelSize: 12
        text: bar.modelData.lang || app.t.code_lang
        onClicked: menu.open()
        OMenu {
            id: menu
            y: lang.height + 2; x: lang.width - width
            implicitWidth: 200
            height: Math.min(implicitHeight, 340)
            OMenuItem { text: app.t.code_plain; iconName: bar.modelData.lang ? "code" : "check"; onTriggered: bar.note.setLanguage(bar.modelData, "") }
            Repeater {
                model: bar.note.languages
                OMenuItem { required property string modelData; text: modelData; iconName: bar.modelData.lang === modelData ? "check" : "code"; onTriggered: bar.note.setLanguage(bar.modelData, modelData) }
            }
        }
    }
    OButton {
        id: copy
        kind: "quiet"; height_: 24; implicitWidth: 30; iconSize: 14
        iconName: done.running ? "check" : "copy"
        tip: done.running ? app.t.copied : app.t.copy_code
        onClicked: { notes.copyText(bar.area.text.slice(bar.modelData.from, bar.modelData.to)); done.restart() }
        Timer { id: done; interval: 1600 }
    }
}
