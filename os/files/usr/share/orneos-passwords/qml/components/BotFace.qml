// A bot's face: a little bird of Ornis's flock (maquette design/maquettes/bots-oiseaux.html). Its shape is its species
// (hexagon owl, circle tit, triangle cardinal, teardrop hoopoe, cloud sparrow, blob robin, pill penguin, square parrot),
// its colour is the person's choice; every bird has round eyes, a saffron beak (the mascot's, the AI star's) and cheeks.
// Under 24 px only the silhouette, the eyes and the beak are drawn. Drawn in a 100 × 100 square scaled to `size`
// (tufts and crests may rise a little above it).
import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property var face: ({ shape: "hexagon", color: "#7C5CFF" })
    property int size: 28
    property bool busy: false
    width: size; height: size

    readonly property color fill: (face && face.color) ? face.color : "#7C5CFF"
    readonly property string shapeName: (face && face.shape) || "hexagon"
    readonly property bool small: size < 24
    readonly property color dark: Qt.darker(fill, 1.55)
    readonly property color light: Qt.tint(fill, "#B8FFFFFF")
    readonly property color saffron: "#F0A202"
    readonly property color saffronLight: "#FFC94D"
    readonly property color ink: "#0F2440"
    // where the eyes are (the triangle's face sits lower), and how far apart
    readonly property real ey: ({ triangle: 62, cloud: 52, pill: 46, teardrop: 58 })[shapeName] || 47
    readonly property real ex: shapeName === "triangle" ? 13 : 16
    readonly property real er: small ? 10 : 8.5
    readonly property real k: size / 100

    readonly property string body: {
        switch (shapeName) {
        case "hexagon": return "M25 2H75L98 50 75 98H25L2 50Z"
        case "circle": return "M2 50A48 48 0 1 0 98 50A48 48 0 1 0 2 50Z"
        case "triangle": return "M50 2L98 94H2Z"
        case "teardrop": return "M50 2C90 38 113 90 50 98C-13 90 10 38 50 2Z"
        case "cloud": return "M20 85C-10 80 0 35 22 38C18 -8 80 -8 82 38C110 35 110 85 80 85Z"
        case "blob": return "M48 3C80 -3 110 40 90 70C80 105 30 105 8 75C-12 40 20 12 48 3Z"
        case "pill": return "M32 18H68A30 30 0 0 1 98 48V52A30 30 0 0 1 68 82H32A30 30 0 0 1 2 52V48A30 30 0 0 1 32 18Z"
        default: return "M14 2H86Q98 2 98 14V86Q98 98 86 98H14Q2 98 2 86V14Q2 2 14 2Z"
        }
    }
    // behind the head: the owl's tufts, the hoopoe's saffron feathers, the sparrow's ruffled tufts
    readonly property string crest: small ? "" : shapeName === "hexagon" ? "M22 6L18 -10 38 4Z M78 6L82 -10 62 4Z"
        : shapeName === "teardrop" ? "M50 6C44 -6 40 -10 42 -12C50 -8 52 0 50 6Z M50 6C52 -8 58 -12 62 -10C60 -2 54 4 50 6Z M50 6C46 -6 34 -6 32 -4C38 0 46 4 50 6Z"
        : shapeName === "cloud" ? "M44 6C40 -4 46 -10 50 -8C48 -2 50 2 52 6Z M56 7C58 -2 66 -4 68 0C62 2 60 4 58 8Z" : ""
    // the species' mark on the head, and its colour
    readonly property string mark: {
        if (small) return ""
        switch (shapeName) {
        case "circle": return "M8 32A46 46 0 0 1 92 32C78 24 22 24 8 32Z"
        case "hexagon": return "M19 " + ey + "A15 15 0 1 0 49 " + ey + "A15 15 0 1 0 19 " + ey + "Z M51 " + ey + "A15 15 0 1 0 81 " + ey + "A15 15 0 1 0 51 " + ey + "Z"
        case "triangle": return "M26 " + (ey - 9) + "H74L66 " + (ey + 10) + "H34Z"
        case "blob": return "M22 80C30 66 70 66 80 78C70 96 34 98 22 80Z"
        case "pill": return "M22 30C34 22 66 22 78 30C86 44 82 66 66 74C56 70 44 70 34 74C18 66 14 44 22 30Z"
        default: return "M28 80A22 11 0 1 0 72 80A22 11 0 1 0 28 80Z"          // a light breast
        }
    }
    readonly property color markColor: shapeName === "circle" || shapeName === "triangle" ? Qt.rgba(ink.r, ink.g, ink.b, .82)
        : shapeName === "hexagon" ? Qt.tint(fill, "#8CFFFFFF") : shapeName === "blob" ? saffron
        : shapeName === "pill" ? "#FFFFFF" : light
    readonly property real by: ey + 9
    readonly property string beak: shapeName === "square" && !small
        ? "M42 " + by + "Q50 " + (by - 6) + " 60 " + by + "Q64 " + (by + 10) + " 54 " + (by + 17) + "Q56 " + (by + 8) + " 42 " + (by + 4) + "Z"
        : small ? "M41 " + by + "L59 " + by + "L50 " + (by + 11) + "Z" : "M43 " + by + "L57 " + by + "L50 " + (by + 9) + "Z"

    Item {
        id: head
        anchors.fill: parent
        opacity: root.busy ? 0.85 : 1
        Shape {
            width: 100; height: 100
            scale: root.k
            transformOrigin: Item.TopLeft
            antialiasing: true
            ShapePath {
                fillColor: root.shapeName === "teardrop" ? root.saffron : root.dark
                strokeWidth: -1
                PathSvg { path: root.crest }
            }
            ShapePath {
                fillColor: root.fill
                strokeWidth: -1
                PathSvg { path: root.body }
            }
            ShapePath {
                fillColor: root.markColor
                strokeWidth: -1
                PathSvg { path: root.mark }
            }
            ShapePath {
                fillColor: root.saffron
                strokeWidth: -1
                PathSvg { path: root.beak }
            }
            ShapePath {                                     // the beak's light upper half
                fillColor: root.shapeName === "square" && !root.small ? "transparent" : root.saffronLight
                strokeWidth: -1
                PathSvg { path: root.small ? "M41 " + root.by + "L59 " + root.by + "L50 " + (root.by + 3) + "Z"
                                           : "M43 " + root.by + "L57 " + root.by + "L50 " + (root.by + 3) + "Z" }
            }
        }
        // cheeks
        Repeater {
            model: root.small ? 0 : 2
            Rectangle {
                required property int index
                width: 12 * root.k; height: 7.2 * root.k; radius: height / 2
                x: (50 + (index ? 1 : -1) * (root.ex + 6) - 6) * root.k
                y: (root.ey + 14 - 3.6) * root.k
                color: "#FF8F70"; opacity: 0.55
            }
        }
        // the eyes: white, a dark pupil, a glint
        Repeater {
            model: 2
            Item {
                required property int index
                readonly property real cx: 50 + (index ? 1 : -1) * root.ex
                Rectangle {
                    width: 2 * root.er * root.k; height: width; radius: width / 2
                    x: (parent.cx - root.er) * root.k; y: (root.ey - root.er) * root.k
                    color: "#FFFFFF"
                }
                Rectangle {
                    readonly property real pr: root.er * .55
                    width: 2 * pr * root.k; height: width; radius: width / 2
                    x: (parent.cx + 1 - pr) * root.k; y: (root.ey + 1 - pr) * root.k
                    color: root.ink
                }
                Rectangle {
                    visible: !root.small
                    width: 3.6 * root.k; height: width; radius: width / 2
                    x: (parent.cx + 3 - 1.8) * root.k; y: (root.ey - 2.5 - 1.8) * root.k
                    color: "#FFFFFF"
                }
            }
        }
        SequentialAnimation on opacity {
            running: root.busy && Qt.styleHints.reduceMotion !== true
            loops: Animation.Infinite
            NumberAnimation { from: 1; to: 0.45; duration: 650; easing.type: Easing.InOutSine }
            NumberAnimation { from: 0.45; to: 1; duration: 650; easing.type: Easing.InOutSine }
        }
    }
}
