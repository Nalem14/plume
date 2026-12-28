// The frame of a page of Agenda (invitations, polls, booking, times sent, time spent, trash): a way back, its name, what it
// is for, its button, then its cards. What it reads of the cloud may be coming, or refused: said in one place.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "words.js" as W

Rectangle {
    id: frame
    readonly property var c: theme.c
    property string title
    property string sub
    property bool wide: false
    property string state_: "ready"         // ready, reading, error
    property string why
    default property alias content: cards.data
    property alias actions: side.data
    property alias flick: flick
    readonly property bool narrow: width < 720
    signal back()
    signal again()
    color: c.bg

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: inside.implicitHeight + 60
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: inside
            y: 22
            width: Math.min(frame.wide ? 1080 : 760, frame.width - (frame.narrow ? 32 : 56))
            x: (frame.width - width) / 2
            spacing: 14
            RowLayout {
                width: parent.width
                spacing: 12
                OButton { Layout.alignment: Qt.AlignTop; kind: "quiet"; iconName: "chevronLeft"; implicitWidth: 36; height_: 36; tip: W.t("back"); onClicked: frame.back() }
                Column {
                    Layout.fillWidth: true
                    spacing: 2
                    Txt { width: parent.width; text: frame.title; font.pixelSize: 26; font.weight: Font.ExtraBold; font.letterSpacing: -0.6; Accessible.role: Accessible.Heading }
                    Txt { width: parent.width; text: frame.sub; color: frame.c.muted }
                }
                RowLayout { id: side; spacing: 8 }
            }
            Card {
                visible: frame.state_ === "reading"
                Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; text: W.t("reading"); color: frame.c.muted }
            }
            Nothing { visible: frame.state_ === "error"; title: W.t("notRead"); text: frame.why
                OButton { anchors.horizontalCenter: parent.horizontalCenter; text: W.t("tryAgain"); onClicked: frame.again() } }
            Column { id: cards; visible: frame.state_ === "ready"; width: parent.width; spacing: 14 }
        }
    }
}
