// A file of a message: an image as a vignette, any other file as a pill with its name. In the message box it can be
// removed (a card there, the same as on the web: its vignette or icon, its name, its type, a cross; also Delete when focused) and shows its upload (pulsing) or its failure (saffron, a warning).
import QtQuick
import QtQuick.Controls
import "components"

AbstractButton {
    id: chip
    property string name
    property string kind                 // image, document, text
    property string thumb                // file:// of a vignette, "" for none
    property string state_: "ready"      // uploading, failed, ready
    property bool removable              // in the message box: a card
    property string iconName             // a folder…, instead of the icon of its kind
    property string note                 // under the name, instead of its type
    property bool openable               // a sent file: a click opens it from the Drive
    signal removeRequested()
    signal openRequested()
    readonly property var c: theme.c
    readonly property string glyph: iconName || (kind === "image" ? "image" : /\.pdf$/i.test(name) ? "pdf" : kind === "text" ? "note" : "clip")
    readonly property bool picture: !removable && kind === "image" && thumb !== ""
    implicitWidth: removable ? Math.min(240, cardWords.implicitWidth + 84) : picture ? 64 : Math.min(220, pill.implicitWidth + 20)
    implicitHeight: removable ? 46 : picture ? 64 : 36
    hoverEnabled: true
    focusPolicy: removable || openable ? Qt.StrongFocus : Qt.NoFocus
    HoverHandler { cursorShape: chip.openable ? Qt.PointingHandCursor : Qt.ArrowCursor }
    Accessible.name: removable ? app.t.attach_remove.replace("%1", name) : name
    ToolTip.text: state_ === "failed" ? app.t.attach_failed + " · " + name : state_ === "uploading" ? app.t.attach_uploading + " " + name : name
    ToolTip.delay: 450
    ToolTip.visible: hovered
    onClicked: removable ? removeRequested() : openable ? openRequested() : undefined
    Keys.onDeletePressed: if (removable) removeRequested()
    Keys.onBackPressed: if (removable) removeRequested()

    background: Rectangle {
        radius: chip.picture || chip.removable ? 12 : 10
        color: chip.removable ? (chip.hovered ? chip.c.hover : chip.c.field) : chip.picture ? "transparent" : chip.c.hover
        border.width: chip.state_ === "failed" || chip.visualFocus ? 2 : 1
        border.color: chip.state_ === "failed" || chip.visualFocus ? chip.c.saffron : chip.c.line
        z: chip.picture ? 2 : -1
    }

    contentItem: Item {
        opacity: chip.state_ === "uploading" ? pulse.value : 1
        QtObject {
            id: pulse
            property real value: 1
            SequentialAnimation on value {
                running: chip.state_ === "uploading" && Qt.styleHints.reduceMotion !== true
                loops: Animation.Infinite
                NumberAnimation { to: 0.45; duration: 650; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 650; easing.type: Easing.InOutSine }
            }
        }
        Rectangle {
            visible: chip.picture
            anchors.fill: parent
            radius: 12
            clip: true
            color: chip.c.hover
            Image {
                anchors.fill: parent
                source: chip.picture ? chip.thumb : ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                sourceSize.width: 128; sourceSize.height: 128
            }
        }
        Item {                               // the card of the message box
            visible: chip.removable
            anchors.fill: parent
            Rectangle {
                id: tile
                x: 5; anchors.verticalCenter: parent.verticalCenter
                width: 36; height: 36; radius: 9
                color: chip.state_ === "failed" ? chip.c.saffronTint : chip.c.tint
                Image {
                    id: vignette
                    anchors.fill: parent
                    visible: status === Image.Ready
                    source: chip.removable && chip.kind === "image" ? chip.thumb : ""
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    sourceSize.width: 72; sourceSize.height: 72
                }
                Rectangle {              // its corners rounded, by the card's own colour (an effect needs a graphics card)
                    visible: vignette.visible
                    anchors.fill: parent; anchors.margins: -4
                    radius: 13; color: "transparent"
                    border.width: 4; border.color: chip.background.color
                }
                Icon {
                    visible: !vignette.visible
                    anchors.centerIn: parent
                    name: chip.state_ === "failed" ? "warning" : chip.glyph; size: 18
                    color: chip.state_ === "failed" ? chip.c.saffronInk : chip.c.tintText
                }
            }
            Column {
                id: cardWords
                anchors.verticalCenter: parent.verticalCenter
                x: 50
                Text {
                    textFormat: Text.PlainText
                    width: Math.min(implicitWidth, 156)
                    text: chip.name; elide: Text.ElideMiddle
                    font.family: "Schibsted Grotesk"; font.pixelSize: 13; font.weight: Font.DemiBold
                    color: chip.c.text
                }
                Text {
                    textFormat: Text.PlainText
                    width: Math.min(implicitWidth, 156)
                    text: chip.state_ === "failed" ? app.t.attach_failed : chip.state_ === "uploading" ? app.t.attach_uploading
                          : chip.note || (/\.[a-z0-9]{1,6}$/i.test(chip.name) ? chip.name.split(".").pop().toUpperCase() : "")
                    visible: text !== ""; elide: Text.ElideMiddle
                    font.family: "Schibsted Grotesk"; font.pixelSize: 11
                    color: chip.state_ === "failed" ? chip.c.saffronInk : chip.c.muted
                }
            }
        }
        Row {
            id: pill
            visible: !chip.picture && !chip.removable
            anchors.verticalCenter: parent.verticalCenter
            x: 10
            spacing: 7
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: chip.state_ === "failed" ? "warning" : chip.glyph
                size: 16
                color: chip.state_ === "failed" ? chip.c.saffronInk : chip.c.muted
            }
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, 150)
                text: chip.name
                elide: Text.ElideMiddle
                font.family: "Schibsted Grotesk"; font.pixelSize: 13
                color: chip.c.text
            }
        }
    }

    Icon {                               // the cross: the whole card takes it away
        visible: chip.removable
        z: 3
        anchors { right: parent.right; rightMargin: 11; verticalCenter: parent.verticalCenter }
        name: "close"; size: 12
        color: chip.hovered ? chip.c.text : chip.c.muted
    }
}
