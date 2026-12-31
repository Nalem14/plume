// A reading that goes on: what it found so far, and a way to stop it, or to go on where it stopped
import QtQuick
import QtQuick.Layouts
import "../components"

Surface {
    id: job
    readonly property var j: books.ornis.reading
    signal resumed()
    visible: !!j.state
    height: visible ? line.implicitHeight + 32 : 0
    RowLayout {
        id: line
        x: 18; y: 16; width: parent.width - 36
        spacing: 14
        OrnisThinking { visible: job.j.state === "reading"; text: "" }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 3
            Say { Layout.fillWidth: true; text: job.j.text || ""; size: 15; font.weight: Font.Bold; wrapMode: Text.WordWrap }
            Say { Layout.fillWidth: true; text: job.j.sub || ""; size: 13.5; muted: true; wrapMode: Text.WordWrap }
            Rectangle {
                visible: job.j.state !== "stopped"
                Layout.fillWidth: true; Layout.topMargin: 6; implicitHeight: 6; radius: 3; color: theme.c.hover
                Accessible.role: Accessible.ProgressBar
                Rectangle { height: 6; radius: 3; width: parent.width * (job.j.part || 0); color: theme.c.action; Behavior on width { enabled: Qt.styleHints.reduceMotion !== true; NumberAnimation { duration: 260; easing.type: Easing.OutCubic } } }
            }
        }
        OButton { visible: job.j.state !== "stopped"; kind: "quiet"; height_: 32; text: books.t.rvStop; onClicked: books.ornis.halt() }
        OButton { visible: job.j.state === "stopped" && !books.head.readonly; height_: 32; text: books.t.rvResume; onClicked: job.resumed() }
    }
}
