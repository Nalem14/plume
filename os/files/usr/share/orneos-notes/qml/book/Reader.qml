// The e-book as a reader shows it: a chapter at a time, letters as big as one likes
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

Item {
    id: reader
    property var d: ({ chapters: [], html: "" })
    property int at: 0
    property real size: Number(app.prefs.epub_size) || 17
    function read() { d = books.press.reader(at, size); if (d.at !== undefined) at = d.at }
    function turn(d) { at += d; read(); page.contentY = 0 }
    function big(by) { size = Math.max(13, Math.min(28, size + by)); app.setPref("epub_size", size); read() }
    Component.onCompleted: { const i = books.scenes().filter(s => s.key === books.cur)[0]; at = i ? i.chapter - 1 : 0; read() }
    Rectangle {
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 32); height: Math.min(parent.height - 32, 860)
        radius: 26; color: theme.dark ? "#1a1f2b" : "#2a3142"
        Rectangle {
            anchors.fill: parent; anchors.margins: 14; radius: 14; color: theme.c.card; clip: true
            ColumnLayout {
                anchors.fill: parent; spacing: 0
                RowLayout {
                    Layout.fillWidth: true; Layout.preferredHeight: 46; Layout.leftMargin: 8; Layout.rightMargin: 8; spacing: 2
                    OButton { id: ti; Layout.fillWidth: true; clip: true; kind: "quiet"; height_: 34; font.pixelSize: 13; text: reader.d.title || ""; tip: books.t.goChapter; onClicked: chooser.show(ti, reader.d.chapters.map(c => ({ text: c.text, checked: c.value === reader.at, run: () => { reader.at = c.value; reader.read(); page.contentY = 0 } }))) }
                    OButton { kind: "quiet"; height_: 34; implicitWidth: 34; font.pixelSize: 13; text: "A"; tip: books.t.letSmall; Accessible.name: books.t.letSmall; onClicked: reader.big(-1.5) }
                    OButton { kind: "quiet"; height_: 34; implicitWidth: 34; font.pixelSize: 18; text: "A"; tip: books.t.letBig; Accessible.name: books.t.letBig; onClicked: reader.big(1.5) }
                }
                Flickable {
                    id: page
                    objectName: "readerPage"
                    Layout.fillWidth: true; Layout.fillHeight: true
                    contentHeight: words.height + 60; clip: true; boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    TextEdit { id: words; x: 30; width: parent.width - 60; readOnly: true; textFormat: TextEdit.RichText; wrapMode: TextEdit.Wrap; text: reader.d.html || ""; font.family: "Literata"; font.pixelSize: Math.round(reader.size); color: theme.c.text }
                }
                RowLayout {
                    Layout.fillWidth: true; Layout.preferredHeight: 46; Layout.leftMargin: 8; Layout.rightMargin: 8
                    OButton { kind: "quiet"; height_: 34; implicitWidth: 40; iconName: "chevronLeft"; iconSize: 14; tip: books.t.chapterBefore; enabled: reader.at > 0; onClicked: reader.turn(-1) }
                    Say { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; text: reader.d.said || ""; size: 13; muted: true }
                    OButton { kind: "quiet"; height_: 34; implicitWidth: 40; iconName: "chevronRight"; iconSize: 14; tip: books.t.chapterAfter; enabled: reader.at < reader.d.chapters.length - 1; onClicked: reader.turn(1) }
                }
            }
        }
    }
    Choose { id: chooser; implicitWidth: 360 }
}
