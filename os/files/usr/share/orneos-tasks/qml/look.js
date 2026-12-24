// The colours worked out from a list's own (the web's « --c » and « --ct »), and the time as it runs.
.pragma library

function rgb(x) {
    if (x && x.r !== undefined) return x
    const h = String(x || "#4F72E8").replace("#", "")
    const s = h.length === 3 ? h.split("").map(v => v + v).join("") : h.length === 8 ? h.slice(2) : h.slice(0, 6)
    const v = parseInt(s, 16) || 0
    return Qt.rgba(((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255, 1)
}
// p of the first colour, the rest of the second
function mix(a, b, p) {
    const x = rgb(a), y = rgb(b)
    return Qt.rgba(x.r * p + y.r * (1 - p), x.g * p + y.g * (1 - p), x.b * p + y.b * (1 - p), 1)
}
// a list's colour, readable on the page; its tint, under a text
function ink(hex, c) { return mix(hex, c.text, 0.68) }
function pale(hex, c) { return mix(hex, c.card, 0.14) }

// « 4:09 », « 1:04:09 »
function clock(s) {
    s = Math.max(0, Math.floor(s))
    const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), z = String(s % 60).padStart(2, "0")
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + z
}
// the seconds of a timer now: what was spent when it was read, and what ran since, for each one at work
function spent(timer, now) { return timer ? timer.s + timer.n * Math.max(0, now - timer.at) : 0 }

// « 9:05 » of a minute of the day
function hm(m) { return Math.floor(m / 60) + ":" + String(m % 60).padStart(2, "0") }
