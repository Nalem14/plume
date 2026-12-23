// A line of a call's transcript: who, when, their words (NotesPane, and beside the call in CallStage).
import QtQuick
import QtQuick.Layouts
import "components"

RowLayout {
    id: row
    property var line: ({})
    property color ink
    property color body
    property color muted
    Layout.fillWidth: true
    spacing: 10
    RoomAvatar { Layout.alignment: Qt.AlignTop; size: 28; name: row.line.name || ""
                 source: row.line.userId ? "image://meet/user/" + encodeURIComponent(row.line.userId) : "" }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 1
        RowLayout {
            spacing: 8
            Text { textFormat: Text.PlainText; Layout.maximumWidth: row.width - 100; text: row.line.name || ""; elide: Text.ElideRight; font.pixelSize: 13; font.weight: Font.DemiBold; color: row.ink }
            Text { textFormat: Text.PlainText; text: row.line.time || ""; font.family: "JetBrains Mono"; font.pixelSize: 11; color: row.muted }
        }
        Text { textFormat: Text.PlainText; Layout.fillWidth: true; text: row.line.text || ""; wrapMode: Text.WordWrap; lineHeight: 1.25; font.pixelSize: 13; color: row.body }
    }
}
