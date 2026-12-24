// One line of someone's card or of a meeting: an icon, the words (a click opens it), a date or a second line, a button.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"

RowLayout {
    id: line
    readonly property var c: theme.c
    property string iconName
    property color iconColor: c.muted
    property string iconTip
    property string text
    property string sub                  // under the words
    property string when                 // at their right
    property string action
    property string actionIcon           // an icon alone when there is no text: action is then its tip
    property bool flat                   // nothing to open
    signal opened()
    signal acted()
    spacing: 6
    Layout.fillWidth: true
    AbstractButton {
        id: main
        Layout.fillWidth: true
        implicitHeight: words.implicitHeight + 14
        enabled: !line.flat
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: line.text
        Accessible.description: [line.iconTip, line.sub, line.when].filter(x => x).join(", ")
        onClicked: line.opened()
        ToolTip.text: line.text
        ToolTip.delay: 600
        ToolTip.visible: hovered && words.cut
        background: Rectangle { radius: 8; color: main.hovered ? line.c.hover : "transparent"; border.width: main.visualFocus ? 2 : 0; border.color: line.c.saffron }
        contentItem: RowLayout {
            spacing: 9
            Icon { visible: line.iconName !== ""; Layout.leftMargin: 8; name: line.iconName; size: 16; color: line.iconColor }
            ColumnLayout {
                id: words
                readonly property bool cut: first.truncated
                Layout.fillWidth: true
                Layout.leftMargin: line.iconName !== "" ? 0 : 8
                spacing: 1
                Text {
                    id: first
                    textFormat: Text.PlainText
                    Layout.fillWidth: true
                    text: line.text
                    elide: Text.ElideRight
                    wrapMode: line.sub !== "" ? Text.Wrap : Text.NoWrap
                    maximumLineCount: line.sub !== "" ? 2 : 1
                    font.family: "Schibsted Grotesk"; font.pixelSize: 14
                    color: line.c.text
                }
                Text { textFormat: Text.PlainText; visible: line.sub !== ""; Layout.fillWidth: true; text: line.sub; elide: Text.ElideRight; font.family: "Schibsted Grotesk"; font.pixelSize: 13; color: line.c.muted }
            }
            Text { textFormat: Text.PlainText; visible: line.when !== ""; Layout.rightMargin: 8; text: line.when; font.family: "JetBrains Mono"; font.pixelSize: 12; color: line.c.muted }
        }
    }
    OButton { visible: line.action !== "" && line.actionIcon === ""; height_: 28; text: line.action; onClicked: line.acted() }
    OButton { visible: line.actionIcon !== ""; kind: "quiet"; height_: 30; implicitWidth: 30; iconName: line.actionIcon; iconSize: 16; tip: line.action; onClicked: line.acted() }
}
