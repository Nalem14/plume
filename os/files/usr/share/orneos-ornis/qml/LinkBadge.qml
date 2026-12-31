// A badge above the text of the composer (Work and Code): what « @ » linked (a file, a folder) or « / » chose
// (a skill, an MCP server). A click on × takes it away; it goes with the message.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"

Rectangle {
    id: badge
    property string label
    property string iconName: "note"
    property string tip
    property bool action: false            // « / » (tinted) rather than « @ »
    // what the page beside lends (a book, a character): a second line, its face, a menu
    property string small
    property var face: null
    property Component faceView: null
    property bool menu: false
    readonly property bool tall: small !== ""
    signal removeRequested()
    signal menuRequested()
    readonly property var c: theme.c
    height: tall ? 46 : 32
    width: tall ? Math.min(Math.max(lbl.implicitWidth, line2.implicitWidth) + (menu ? 104 : 86), 340) : Math.min(lbl.implicitWidth + 61, 300)
    radius: tall ? 12 : height / 2
    color: action ? c.tint : menu && opener.hovered ? c.hover : c.card
    border.width: 1
    border.color: action ? c.accentLine : c.line
    Accessible.role: Accessible.StaticText
    Accessible.name: small ? label + ", " + small : label
    HoverHandler { id: hover }
    ToolTip.visible: hover.hovered && tip !== "" && !menu
    ToolTip.delay: 500
    ToolTip.text: tip
    AbstractButton {
        id: opener
        objectName: "aboutOpener"
        anchors.fill: parent; anchors.rightMargin: 34
        enabled: badge.menu; visible: badge.menu
        hoverEnabled: true; focusPolicy: Qt.StrongFocus
        Accessible.name: badge.Accessible.name
        Accessible.role: Accessible.ButtonMenu
        onClicked: badge.menuRequested()
        background: Rectangle { radius: badge.radius; color: "transparent"; border.width: opener.visualFocus ? 2 : 0; border.color: badge.c.saffron }
    }
    RowLayout {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        x: 8
        width: badge.width - 16
        spacing: badge.tall ? 9 : 6
        Loader {
            id: faceBox
            readonly property bool on: badge.tall && !!badge.faceView && !!badge.face && Object.keys(badge.face).length > 0
            active: on; visible: on
            sourceComponent: on ? badge.faceView : null
            onLoaded: item.face = Qt.binding(() => badge.face)
        }
        Icon { visible: !faceBox.on; name: badge.iconName; size: badge.tall ? 16 : 13; color: badge.action ? badge.c.tintText : badge.c.muted }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0
            Text {
                id: lbl
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: badge.label
                elide: Text.ElideMiddle
                font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: badge.tall ? Font.DemiBold : Font.Medium
                color: badge.action ? badge.c.tintText : badge.c.text
            }
            Text {
                id: line2
                visible: badge.tall
                textFormat: Text.PlainText
                Layout.fillWidth: true
                text: badge.small
                elide: Text.ElideRight
                font.family: "Schibsted Grotesk"; font.pixelSize: 12
                color: badge.c.muted
            }
        }
        Icon { visible: badge.menu; name: "chevronDown"; size: 12; color: badge.c.muted }
        AbstractButton {
            implicitWidth: 18; implicitHeight: 18
            onClicked: badge.removeRequested()
            Accessible.name: app.t.delete
            contentItem: Icon { name: "close"; size: 11; color: badge.c.muted }
        }
    }
}
