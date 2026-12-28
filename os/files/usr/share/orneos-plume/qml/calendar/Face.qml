// Someone, by the initials of their name (or their address): a colour of theirs, always the same.
import QtQuick
import "../components"

Rectangle {
    id: face
    property string name
    property string email
    property real size: 26
    readonly property var tints: [["#E2F1EE", "#1F5A4D"], ["#DCE3F7", "#002FA7"], ["#F3E1EE", "#6B2F60"], ["#D9ECF3", "#1A5F7A"], ["#FDF1D6", "#7A5200"]]
    readonly property var tint: { let k = 0; const s = email || name; for (let i = 0; i < s.length; ++i) k = (k * 31 + s.charCodeAt(i)) % 9973; return tints[k % tints.length] }
    readonly property string who: name || email.split("@")[0].replace(/[._-]+/g, " ")
    width: size; height: size; radius: size / 2
    color: tint[0]
    Accessible.role: Accessible.StaticText
    Accessible.name: name || email
    Text {
        textFormat: Text.PlainText
        anchors.centerIn: parent
        text: { const w = face.who.trim().split(/\s+/); return ((w[0] || "?")[0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase() }
        font.family: "Schibsted Grotesk"; font.pixelSize: Math.round(face.size * 0.4); font.weight: Font.Bold
        color: face.tint[1]
    }
}
