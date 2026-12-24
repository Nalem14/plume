// The day (or a list) as the ring of Orneos: one arc per task, the ones done lit.
import QtQuick

FullRing {
    id: ring
    property int n: 0
    property int k: 0
    property color on: theme.c.saffron
    property color off: Qt.alpha(theme.c.text, 0.18)
    property string text
    property color ink: theme.c.text
    readonly property int parts: Math.max(1, Math.min(n, 40))
    trackColor: n === 0 ? off : "transparent"
    gap: Math.max(1.5, width / 12)
    lineWidth: 5
    segments: {
        if (n <= 0) return []
        const out = [], done = n > 40 ? Math.round(k / n * 40) : k
        for (let i = 0; i < parts; ++i) out.push({ from: i / parts, to: (i + 1) / parts, color: i < done ? on : off })
        return out
    }
    Say { anchors.centerIn: parent; visible: ring.text !== ""; text: ring.text; font.family: "JetBrains Mono"; font.pixelSize: Math.round(ring.width * (ring.text.length > 4 ? 0.21 : 0.26)); font.weight: Font.DemiBold; color: ring.ink }
}
