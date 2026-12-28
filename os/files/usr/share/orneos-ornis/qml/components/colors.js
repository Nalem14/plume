// Colours that arrive as "#RRGGBB" strings (calendar colours from the cloud): the same hue, lighter.
.pragma library

function tint(hex, alpha) {
    const h = String(hex || "#002FA7").replace("#", "")
    const v = parseInt(h.length === 3 ? h.split("").map(x => x + x).join("") : h.slice(0, 6), 16)
    return Qt.rgba(((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255, alpha)
}

// The same tint over a surface, opaque: what is behind (the lines of the hours) does not show through the text.
function over(tone, alpha, surface) {
    const base = surface.r === undefined ? tint(surface, 1) : surface          // the theme gives text (« #FFFFFF »)
    return Qt.rgba(base.r + (tone.r - base.r) * alpha, base.g + (tone.g - base.g) * alpha, base.b + (tone.b - base.b) * alpha, 1)
}

// A calendar colour as shown: as is on light surfaces, lifted towards white on Nuit de Prusse so a
// Klein calendar stays readable.
function display(hex, dark) {
    if (!dark)
        return String(hex || "#002FA7")
    const base = tint(hex, 1)
    return Qt.rgba(base.r + (1 - base.r) * 0.38, base.g + (1 - base.g) * 0.38, base.b + (1 - base.b) * 0.38, 1)
}

// A calendar colour deep enough to carry white text (4.5:1), whatever was picked for it.
function deep(hex) {
    let c = tint(hex, 1)
    const lin = v => v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
    for (let i = 0; i < 24 && 1.05 / (0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b) + 0.05) < 4.5; ++i)
        c = Qt.rgba(c.r * 0.94, c.g * 0.94, c.b * 0.94, 1)
    return c
}
