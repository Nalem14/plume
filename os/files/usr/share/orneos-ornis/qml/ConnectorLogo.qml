// A connected service's logo (Settings › Connecteurs): its picture on a white plate (connectors.logos, kept on this
// computer), its initial on its colour until then or when it has none.
import QtQuick
import QtQuick.Effects
import "components"

Item {
    id: logo
    property string cid                    // the connector's id
    property string name
    property string brand: ""              // its colour (#RRGGBB), Klein by default
    property real size: 40
    readonly property var c: theme.c
    readonly property string source: (connectors.logos || {})[cid] || ""
    implicitWidth: size
    implicitHeight: size
    Component.onCompleted: if (cid) connectors.logo(cid)

    RectangularShadow {
        anchors.fill: plate; radius: plate.radius
        blur: 6; offset.y: 1; color: Qt.alpha(logo.c.elev, 0.6)
    }
    Rectangle {
        id: plate
        anchors.fill: parent
        radius: Math.round(logo.size * 0.26)
        color: picture.status === Image.Ready ? "#FFFFFF" : (logo.brand || logo.c.action)
        border.width: picture.status === Image.Ready && !theme.dark ? 1 : 0
        border.color: logo.c.line
        Text {
            textFormat: Text.PlainText
            anchors.centerIn: parent
            visible: picture.status !== Image.Ready
            text: (logo.name || "?").trim().charAt(0).toUpperCase()
            font.family: "Schibsted Grotesk"; font.pixelSize: Math.round(logo.size * 0.42); font.weight: Font.Bold
            color: "#FFFFFF"
        }
        Image {
            id: picture
            anchors.centerIn: parent
            width: Math.round(logo.size * 0.68); height: width
            sourceSize.width: width * 2; sourceSize.height: height * 2
            source: logo.source
            fillMode: Image.PreserveAspectFit
            smooth: true; mipmap: true
            asynchronous: true
            opacity: status === Image.Ready ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 160 } }
        }
    }
}
