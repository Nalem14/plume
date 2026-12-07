.pragma library
.import "palette.js" as Palette
// The Atelier's room: geometry, drawing and how the bots move (maquette: design/maquettes/atelier-bots.html, the
// reference for both). The drawing functions are the maquette's, ported to QML's Context2D (no Path2D, no filter,
// ellipse(x, y, w, h)); colours come from design/tokens.json (palette.js). Nothing here calls a model: the bots'
// states come from bots.room (Bots._activity), the rest is drawn.
//
// Rules against fidgeting (validated on the maquette): only lasting states move a bot (work, approval, pause, free
// time); a tool only changes its chip and its screen; a bot waiting for an approval comes to the person's desk after
// ASK_DELAY; a finished bot stays seated DONE_DELAY, then has slow free time; Calme: everyone at their desk, no walk.

var TW = 64, TH = 32, ZH = 30, COLS = 14, ROWS = 12, WALLH = 2.6, SPEED = 2.3, ASK_DELAY = 2, DONE_DELAY = 4

var X = null                 // the Context2D being drawn on
var T = Palette.light        // the room's palette (light | dark)
var P = Palette.pigments     // the fixed colours of the objects (books, mugs, plants…)
var NIGHT = false
var SEASON = "winter"
var L = {}                   // texts drawn in the room (« Vous » on the person's desk)

var SEASONS = {
    spring: { sky: ["sky_spring0", "sky_spring1"], hills: "hills_spring", tree: "tree_spring", bloom: "bloom" },
    summer: { sky: ["sky_summer0", "sky_summer1"], hills: "hills_summer", tree: "tree_summer" },
    autumn: { sky: ["sky_autumn0", "sky_autumn1"], hills: "hills_autumn", tree: "tree_autumn" },
    winter: { sky: ["sky_winter0", "sky_winter1"], hills: "hills_winter", tree: null }
}

function setTheme(dark, labels) {
    T = dark ? Palette.dark : Palette.light
    NIGHT = !!dark
    L = labels || {}
    setCalendar(FORCED || new Date(), L.lang || "fr")
}
var FORCED = null            // a day to show instead of today (the test bench)

// ---- the calendar: the season, and the day's feast in the account's language (only drawn: nothing is asked) ---------
var EVENT = null             // newyear, epiphany, candlemas, pancakes, carnival, valentine, aprilfools, easter, mayday,
                             // music, halloween, thanksgiving, martin, nikolaus, christmas
var FRIDAY = false, XMAS = false, LANG = "fr", TODAY = ""
function easter(y) {
    var a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25)
    var g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4
    var l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451)
    return new Date(y, Math.floor((h + l - 7 * m + 114) / 31) - 1, ((h + l - 7 * m + 114) % 31) + 1)
}
function sameDay(a, b) { return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate() }
function shifted(d, days) { return new Date(d.getFullYear(), d.getMonth(), d.getDate() + days) }
// the season and the feast of a day; returns what changed the drawing (the room repaints when it is different)
function setCalendar(date, lang) {
    LANG = lang === "en" || lang === "de" ? lang : "fr"
    var m = date.getMonth(), day = date.getDate(), md = (m + 1) * 100 + day, y = date.getFullYear()
    SEASON = m < 2 || m === 11 ? "winter" : m < 5 ? "spring" : m < 8 ? "summer" : "autumn"
    var E = { 101: "newyear", 1231: "newyear", 214: "valentine", 1031: "halloween", 1224: "christmas", 1225: "christmas" }
    if (LANG === "fr") { E[106] = "epiphany"; E[202] = "candlemas"; E[401] = "aprilfools"; E[501] = "mayday"; E[621] = "music" }
    if (LANG === "en") { E[401] = "aprilfools"; E[1226] = "christmas" }
    if (LANG === "de") { E[106] = "epiphany"; E[1111] = "martin"; E[1206] = "nikolaus"; E[1226] = "christmas" }
    EVENT = E[md] || null
    var e = easter(y)
    if (!EVENT && Math.abs((date - e) / 86400000) <= 1.5 && (sameDay(date, e) || sameDay(date, shifted(e, -1)) || sameDay(date, shifted(e, 1))))
        EVENT = "easter"
    if (!EVENT && LANG === "en" && sameDay(date, shifted(e, -47))) EVENT = "pancakes"         // Shrove Tuesday
    if (!EVENT && LANG === "de" && (sameDay(date, shifted(e, -48)) || sameDay(date, shifted(e, -47)))) EVENT = "carnival"
    if (!EVENT && LANG === "en" && m === 10 && date.getDay() === 4 && day >= 22 && day <= 28) EVENT = "thanksgiving"
    FRIDAY = date.getDay() === 5
    XMAS = m === 11 || EVENT === "newyear"
    var was = TODAY
    TODAY = SEASON + "|" + EVENT + "|" + FRIDAY + "|" + XMAS + "|" + LANG + "|" + md
    return TODAY !== was
}
function birthday(b) {                         // a year (or more) since the bot was made, to the day
    if (!b || !b.born) return false
    var d = FORCED || new Date(), md = String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0")
    return b.born.slice(5) === md && b.born.slice(0, 4) !== String(d.getFullYear())
}

// ---- the plan of the room --------------------------------------------------------------------------------------------
var DESKS = [[6, 2], [8, 2], [6, 5], [8, 5], [10, 5], [12, 5]].map(function (d) { return { c: d[0], r: d[1] } })
var SEATS = DESKS.map(function (d) { return { c: d.c, r: d.r - 1, desk: d } })
var MEET = [[1, 0], [2, 0], [0, 1], [0, 2], [3, 1], [3, 2], [1, 3], [2, 3]]
var GROUP = [[5, 7], [6, 7], [4, 8], [7, 8], [5, 9], [6, 9]]
var FRONT = [[11, 8], [12, 8], [10, 8], [10, 9], [13, 9]]         // across your desk, in the room you face
var YOU = [12.0, 10.5]                                            // where you sit: at your desk, facing the room (space behind you)
var POIS = [[13, 1], [11, 2], [12, 2], [10, 1], [7, 1], [3, 7], [1, 6], [2, 10], [12, 6], [9, 8]]
var DOOR = [0, 9]
var FIXED = [
    { t: "meetTable", c: 1, r: 1, w: 2, d: 2, h: .45 }, { t: "sofa", c: 11, r: 1, w: 2, d: 1, h: .8 },
    { t: "coffee", c: 13, r: 0, w: 1, d: 1, h: 1 }, { t: "armchair", c: 13, r: 2, w: 1, d: 1, h: .7, col: "armchair1" },
    { t: "groupTable", c: 5, r: 8, w: 2, d: 1, h: .45 }, { t: "front", c: 11, r: 9, w: 2, d: 1, h: .6 },
    { t: "counter", c: 0, r: 5, w: 1, d: 2, h: .6 }, { t: "fridge", c: 0, r: 7, w: 1, d: 1, h: 1.75 },
    { t: "shelfL", c: 0, r: 10, w: 1, d: 2, h: 1.7 }, { t: "armchair", c: 2, r: 11, w: 1, d: 1, h: .7, col: "armchair2" },
    { t: "printer", c: 13, r: 7, w: 1, d: 1, h: .75 }, { t: "babyfoot", c: 8, r: 7, w: 2, d: 1, h: .55 },
    { t: "radio", c: 10, r: 3, w: 1, d: 1, h: .5 }, { t: "cooler", c: 13, r: 6, w: 1, d: 1, h: 1.2 }
].concat([[4, 0], [4, 1], [4, 3]].map(function (p) { return { t: "glassC", c: p[0], r: p[1], w: 1, d: 1, h: 1.6 } }))
 .concat([[0, 4], [2, 4], [3, 4]].map(function (p) { return { t: "glassR", c: p[0], r: p[1], w: 1, d: 1, h: 1.6 } }))
var DECOR = [{ t: "plante", c: 10, r: 0 }, { t: "plante", c: 9, r: 0 }, { t: "plante", c: 5, r: 0 }, { t: "plante", c: 2, r: 7 },
             { t: "plante", c: 3, r: 5 }, { t: "plante", c: 4, r: 11 }, { t: "plante", c: 13, r: 8 }, { t: "lampe", c: 3, r: 11 },
             { t: "lampe", c: 13, r: 4 }, { t: "lampe", c: 5, r: 3 }, { t: "pouf", c: 9, r: 3 },
             { t: "sapin", c: 13, r: 3 }]                    // the fir tree: drawn in December only (nobody walks on its tile)
// the room's zones, named on the floor (their texts come from QML)
var ZONES = [["meet", 2.1, 3.55], ["lounge", 12.6, 3.4], ["group", 6, 10.35], ["you", 12.4, 12.05], ["kitchen", 1.35, 7.95],
             ["reading", 2.4, 12]]

var blocked = {}
function key(c, r) { return c + "," + r }
;(function () {
    DESKS.forEach(function (d) { blocked[key(d.c, d.r)] = true })
    FIXED.forEach(function (f) { for (var i = 0; i < f.w; i++) for (var j = 0; j < f.d; j++) blocked[key(f.c + i, f.r + j)] = true })
    DECOR.forEach(function (d) { blocked[key(d.c, d.r)] = true })
    blocked[key(11, 10)] = blocked[key(12, 10)] = true              // your chair
})()

function findPath(from, to) {
    if (from[0] === to[0] && from[1] === to[1]) return []
    var q = [from], prev = {}, found = false
    prev[key(from[0], from[1])] = null
    while (q.length) {
        var cur = q.shift()
        if (cur[0] === to[0] && cur[1] === to[1]) { found = true; break }
        var steps = [[1, 0], [-1, 0], [0, 1], [0, -1]]
        for (var i = 0; i < 4; i++) {
            var n = [cur[0] + steps[i][0], cur[1] + steps[i][1]], k = key(n[0], n[1])
            if (n[0] < 0 || n[1] < 0 || n[0] >= COLS || n[1] >= ROWS || k in prev || blocked[k]) continue
            prev[k] = cur; q.push(n)
        }
    }
    if (!found) return null
    var out = [], c = to
    while (c && !(c[0] === from[0] && c[1] === from[1])) { out.unshift(c); c = prev[key(c[0], c[1])] }
    return out
}

// ---- projection --------------------------------------------------------------------------------------------------------
function iso(c, r, z) { return [(c - r) * TW / 2, (c + r) * TH / 2 - (z || 0) * ZH] }
var minX = -ROWS * TW / 2 - 24, maxX = COLS * TW / 2 + 24, minY = -WALLH * ZH - 40, maxY = (COLS + ROWS) * TH / 2 + 24

// where the room goes in an area of w × h: {scale, ox, oy, pan, pannable} (screen = o + world × scale). Narrow (under
// 640 px), the room keeps a readable size and slides sideways (`pan`: its left edge, null = centred), as in the maquette.
function layout(w, h, pan) {
    var fit = Math.min(w / (maxX - minX), h / (maxY - minY))
    var s = Math.max(.2, w < 640 ? Math.max(fit, Math.min(.6, h / (maxY - minY))) : fit)
    var ww = (maxX - minX) * s, oy = (h - (maxY - minY) * s) / 2 - minY * s
    if (ww <= w) return { scale: s, ox: (w - ww) / 2 - minX * s, oy: oy, pan: 0, pannable: false }
    var lo = w - ww, p = pan === null || pan === undefined ? lo / 2 : Math.max(lo, Math.min(0, pan))
    return { scale: s, ox: p - minX * s, oy: oy, pan: p, pannable: true }
}
function tileAt(wx, wy) {
    var c = Math.floor((wx / (TW / 2) + wy / (TH / 2)) / 2), r = Math.floor((wy / (TH / 2) - wx / (TW / 2)) / 2)
    return c >= 0 && r >= 0 && c < COLS && r < ROWS ? [c, r] : null
}

// ---- drawing helpers (the maquette's) ---------------------------------------------------------------------------------
function hs(a, b, c) {
    var h = Math.imul(a + 11, 73856093) ^ Math.imul(b + 7, 19349663) ^ Math.imul((c || 0) + 3, 83492791)
    h = Math.imul(h ^ (h >>> 13), 1274126177)
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296
}
function mix(hex, t) {
    var n = parseInt(hex.slice(1), 16), r = n >> 16, g = n >> 8 & 255, b = n & 255, m = t < 0 ? 0 : 255, k = Math.abs(t)
    r = Math.round(r + (m - r) * k); g = Math.round(g + (m - g) * k); b = Math.round(b + (m - b) * k)
    return "#" + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)
}
function rgba(hex, a) {
    var n = parseInt(hex.slice(1), 16)
    return "rgba(" + (n >> 16) + "," + (n >> 8 & 255) + "," + (n & 255) + "," + a + ")"
}
function poly(pts, fill, stroke) {
    X.beginPath()
    pts.forEach(function (p, i) { if (i) X.lineTo(p[0], p[1]); else X.moveTo(p[0], p[1]) })
    X.closePath()
    if (fill) { X.fillStyle = fill; X.fill() }
    if (stroke) { X.strokeStyle = stroke; X.lineWidth = 1; X.stroke() }
}
function box(c, r, w, d, h, z0, col, alpha) {
    var z1 = z0 + h
    if (alpha !== undefined) X.globalAlpha = alpha
    poly([iso(c, r + d, z0), iso(c + w, r + d, z0), iso(c + w, r + d, z1), iso(c, r + d, z1)], mix(col, -.07))
    poly([iso(c + w, r, z0), iso(c + w, r + d, z0), iso(c + w, r + d, z1), iso(c + w, r, z1)], mix(col, -.17))
    poly([iso(c, r, z1), iso(c + w, r, z1), iso(c + w, r + d, z1), iso(c, r + d, z1)], col)
    X.globalAlpha = 1
}
function ell(x, y, rx, ry, fill) { X.beginPath(); X.ellipse(x - rx, y - ry, rx * 2, ry * 2); X.fillStyle = fill; X.fill() }
function disc(x, y, r, fill) { X.beginPath(); X.arc(x, y, r, 0, Math.PI * 2); X.fillStyle = fill; X.fill() }
function line(a, b, col, w) { X.strokeStyle = col; X.lineWidth = w || 1; X.beginPath(); X.moveTo(a[0], a[1]); X.lineTo(b[0], b[1]); X.stroke() }
// Qt's Context2D composes transform() the other way round from a browser's: the matrix is set whole instead (CUR: the
// one set last, by setT), so what hangs on a wall lands where the maquette draws it
var CUR = [1, 0, 0, 1, 0, 0]
function setT(a, b, c, d, e, f) { CUR = [a, b, c, d, e, f]; X.setTransform(a, b, c, d, e, f) }
function onWall(m, fn) {
    var A = CUR
    X.save()
    X.setTransform(A[0] * m[0] + A[2] * m[1], A[1] * m[0] + A[3] * m[1], A[0] * m[2] + A[2] * m[3], A[1] * m[2] + A[3] * m[3],
                   A[0] * m[4] + A[2] * m[5] + A[4], A[1] * m[4] + A[3] * m[5] + A[5])
    fn()
    X.restore()
}
function onBack(fn) { onWall([TW / 2, TH / 2, 0, -ZH, 0, 0], fn) }
function onLeft(fn) { onWall([-TW / 2, TH / 2, 0, -ZH, 0, 0], fn) }
function rect2(x0, y0, x1, y1, fill, stroke, lw) {
    X.beginPath(); X.rect(x0, y0, x1 - x0, y1 - y0)
    if (fill) { X.fillStyle = fill; X.fill() }
    if (stroke) { X.strokeStyle = stroke; X.lineWidth = lw || .03; X.stroke() }
}
function lin(pts) { X.beginPath(); pts.forEach(function (p, i) { if (i) X.lineTo(p[0], p[1]); else X.moveTo(p[0], p[1]) }) }

// ---- the static layer: floor, rugs, shadows, walls and what hangs on them (painted once per size or theme) -----------
function drawBase(ctx, w, h, s, ox, oy) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0)
    X.clearRect(0, 0, w, h)
    var bg = X.createLinearGradient(0, 0, 0, h)
    bg.addColorStop(0, T.bg0); bg.addColorStop(1, T.bg1)
    X.fillStyle = bg; X.fillRect(0, 0, w, h)
    setT(s, 0, 0, s, ox, oy)
    drawFloor(); drawRugs(); drawAO(); drawShadows(); windowLight(); drawWalls(); drawWallDecor()
}
function drawFloor() {
    for (var c = 0; c < COLS; c++) for (var r = 0; r < ROWS; r++) {
        if (c < 4 && r < 4) { poly([iso(c, r), iso(c + 1, r), iso(c + 1, r + 1), iso(c, r + 1)], mix(T.meet, (hs(c, r) - .5) * .04)); continue }
        for (var i = 0; i < 3; i++)
            poly([iso(c, r + i / 3), iso(c + 1, r + i / 3), iso(c + 1, r + (i + 1) / 3), iso(c, r + (i + 1) / 3)], mix(T.wood, (hs(c, r, i) - .5) * .12))
    }
    X.strokeStyle = T.seam; X.lineWidth = .8; X.beginPath()
    for (var k = 0; k <= ROWS * 3; k++) { var rr = k / 3, a = iso(rr < 4 ? 4 : 0, rr), b = iso(COLS, rr); X.moveTo(a[0], a[1]); X.lineTo(b[0], b[1]) }
    for (c = 0; c < COLS; c++) for (r = 0; r < ROWS; r++) for (i = 0; i < 3; i++) {
        if (c < 4 && r < 4) continue
        var cc = c + (hs(c, r, i + 5) < .5 ? 0 : .5), p = iso(cc, r + i / 3), q = iso(cc, r + (i + 1) / 3)
        X.moveTo(p[0], p[1]); X.lineTo(q[0], q[1])
    }
    X.stroke()
}
function rug(c0, r0, c1, r1, col, pat) {
    poly([iso(c0, r0), iso(c1, r0), iso(c1, r1), iso(c0, r1)], col)
    var i = .16
    X.strokeStyle = mix(col, -.14); X.lineWidth = 1.6
    lin([iso(c0 + i, r0 + i), iso(c1 - i, r0 + i), iso(c1 - i, r1 - i), iso(c0 + i, r1 - i)]); X.closePath(); X.stroke()
    if (pat) {
        X.lineWidth = 1; X.strokeStyle = mix(col, -.08); X.beginPath()
        for (var c = c0 + .55; c < c1 - .4; c += .45) { var a = iso(c, r0 + .32), b = iso(c, r1 - .32); X.moveTo(a[0], a[1]); X.lineTo(b[0], b[1]) }
        X.stroke()
    }
}
function drawRugs() {
    rug(10.2, .25, 13.85, 3.6, T.rugL, true); rug(5.45, .55, 9.55, 3.15, T.rugD); rug(5.45, 3.55, 13.6, 6.3, T.rugD)
    rug(4.05, 6.75, 7.95, 10.15, T.rugG, true); rug(8.6, 8.45, 13.92, 11.92, T.rugF); rug(1, 9.7, 4.1, 11.92, T.rugN, true)
}
function drawAO() {
    for (var k = 1; k <= 6; k++) {
        var d = k * .1
        X.globalAlpha = NIGHT ? .07 : .04
        poly([iso(0, 0), iso(COLS, 0), iso(COLS, d), iso(d, d), iso(d, ROWS), iso(0, ROWS)], "#000000")
    }
    X.globalAlpha = 1
}
function foots() {
    var out = []
    DESKS.forEach(function (d) { out.push([d.c + .06, d.r + .12, .88, .76, .5]) })
    SEATS.forEach(function (s) { out.push([s.c + .28, s.r + .22, .44, .5, .6]) })
    FIXED.forEach(function (f) { if (f.t.indexOf("glass") !== 0) out.push([f.c + .06, f.r + .06, f.w - .12, f.d - .12, f.h || .6]) })
    DECOR.forEach(function (d) { out.push([d.c + .3, d.r + .3, .4, .4, { plante: .9, lampe: 1.4, pouf: .3 }[d.t] || .5]) })
    return out
}
// soft shadows: Context2D has no blur, so three widening passes, each fainter
function drawShadows() {
    X.fillStyle = T.shade
    foots().forEach(function (f) {
        var c = f[0], r = f[1], w = f[2], d = f[3], s = Math.min(1, f[4] * .5)
        for (var k = 0; k < 3; k++) {
            var g = k * .05
            X.globalAlpha = [.5, .3, .2][k]
            lin([iso(c - g, r - g), iso(c + w + s + g, r - g), iso(c + w + s + g, r + d + s * .25 + g), iso(c - g, r + d + s * .25 + g)])
            X.closePath(); X.fill()
        }
    })
    X.globalAlpha = 1
}
function windowLight() {
    if (!T.sun) return
    var a = iso(11.9, 0), b = iso(11.4, 3.4), g = X.createLinearGradient(a[0], a[1], b[0], b[1])
    g.addColorStop(0, T.sun); g.addColorStop(1, T.sunEnd)
    X.fillStyle = g; lin([iso(10.1, 0), iso(13.7, 0), iso(13.1, 3.4), iso(9.5, 3.4)]); X.closePath(); X.fill()
}
function drawWalls() {
    poly([iso(0, 0), iso(COLS, 0), iso(COLS, 0, WALLH), iso(0, 0, WALLH)], T.wallB)
    poly([iso(0, 0), iso(0, ROWS), iso(0, ROWS, WALLH), iso(0, 0, WALLH)], T.wallL)
    poly([iso(0, 0), iso(COLS, 0), iso(COLS, 0, .85), iso(0, 0, .85)], T.wainB)
    poly([iso(0, 0), iso(0, ROWS), iso(0, ROWS, .85), iso(0, 0, .85)], T.wainL)
    X.strokeStyle = mix(T.wainB, -.1); X.lineWidth = 1; X.beginPath()
    for (var c = .5; c < COLS; c += 1) { var a = iso(c, 0, .18), b = iso(c, 0, .74); X.moveTo(a[0], a[1]); X.lineTo(b[0], b[1]) }
    for (var r = .5; r < ROWS; r += 1) { a = iso(0, r, .18); b = iso(0, r, .74); X.moveTo(a[0], a[1]); X.lineTo(b[0], b[1]) }
    X.stroke()
    poly([iso(0, 0, 0), iso(COLS, 0, 0), iso(COLS, 0, .11), iso(0, 0, .11)], T.base)
    poly([iso(0, 0, 0), iso(0, ROWS, 0), iso(0, ROWS, .11), iso(0, 0, .11)], mix(T.base, -.06))
    X.lineWidth = 3; X.strokeStyle = T.base; lin([iso(0, ROWS, .86), iso(0, 0, .86), iso(COLS, 0, .86)]); X.stroke()
    poly([iso(0, 0, WALLH), iso(COLS, 0, WALLH), iso(COLS, -.2, WALLH), iso(-.2, -.2, WALLH), iso(-.2, ROWS, WALLH), iso(0, ROWS, WALLH)], T.cap)
    poly([iso(COLS, 0, 0), iso(COLS, -.2, 0), iso(COLS, -.2, WALLH), iso(COLS, 0, WALLH)], mix(T.wallB, -.16))
    poly([iso(0, ROWS, 0), iso(-.2, ROWS, 0), iso(-.2, ROWS, WALLH), iso(0, ROWS, WALLH)], mix(T.wallL, -.12))
}
function drawWallDecor() {
    onBack(function () {
        // the window and its curtains: the season outside
        var SS = SEASONS[SEASON], sky = NIGHT ? [T.sky0, T.sky1] : [P[SS.sky[0]], P[SS.sky[1]]]
        var g = X.createLinearGradient(0, 2.25, 0, .8)
        g.addColorStop(0, sky[0]); g.addColorStop(1, sky[1]); rect2(10.1, .8, 13.6, 2.25, g)
        X.beginPath(); X.moveTo(10.1, .8); X.quadraticCurveTo(10.9, 1.3, 11.8, 1.02); X.quadraticCurveTo(12.7, 1.38, 13.6, 1.08)
        X.lineTo(13.6, .8); X.closePath(); X.fillStyle = NIGHT ? mix(P[SS.hills], -.62) : P[SS.hills]; X.fill()
        disc(12.95, 1.86, .17, NIGHT ? P.moon : P.sun)
        var dk = NIGHT ? -.55 : 0
        rect2(10.72, .8, 10.79, 1.3, mix(P.trunk, dk))
        if (SS.tree) {
            X.fillStyle = mix(P[SS.tree], dk); X.beginPath(); X.arc(10.75, 1.45, .3, 0, 7); X.arc(10.56, 1.33, .2, 0, 7); X.arc(10.95, 1.33, .2, 0, 7); X.fill()
            if (SS.bloom && !NIGHT) for (var i = 0; i < 14; i++) { var bx = 10.5 + hs(i, 7) * .5, bz = 1.2 + hs(i, 8) * .5; rect2(bx, bz, bx + .05, bz + .05, P.bloom) }
        } else {
            X.strokeStyle = mix(P.trunk, dk); X.lineWidth = .035; X.beginPath()
            X.moveTo(10.755, 1.25); X.lineTo(10.55, 1.6); X.moveTo(10.755, 1.3); X.lineTo(10.98, 1.66); X.moveTo(10.755, 1.3); X.lineTo(10.76, 1.75); X.stroke()
            X.fillStyle = P.white; X.beginPath(); X.ellipse(10.25, .77, 1, .12); X.fill()
        }
        if (NIGHT) for (i = 0; i < 16; i++) { var sx = 10.2 + hs(i, 1) * 3.3, sz = 1.4 + hs(i, 2) * .8; rect2(sx, sz, sx + .035, sz + .06, P.white) }
        rect2(10.1, .8, 13.6, 2.25, null, T.frame, .07)
        X.strokeStyle = T.frame; X.lineWidth = .05; X.beginPath()
        X.moveTo(11.27, .8); X.lineTo(11.27, 2.25); X.moveTo(12.43, .8); X.lineTo(12.43, 2.25); X.moveTo(10.1, 1.6); X.lineTo(13.6, 1.6); X.stroke()
        rect2(9.98, .72, 13.72, .82, mix(T.cap, -.06), T.frame, .02)
        rect2(9.75, 2.36, 13.95, 2.42, T.frame)
        ;[[9.75, 10.45, 1], [13.25, 13.95, -1]].forEach(function (cu) {
            var a = cu[0], b = cu[1], dir = cu[2]
            X.beginPath(); X.moveTo(a, 2.36); X.lineTo(b, 2.36); X.quadraticCurveTo(dir > 0 ? b - .25 : b + .05, 1.5, dir > 0 ? b - .05 : b, .7)
            X.lineTo(dir > 0 ? a : a + .25, .7); X.quadraticCurveTo(dir > 0 ? a + .1 : a + .15, 1.5, a, 2.36); X.closePath(); X.fillStyle = T.curtain; X.fill()
            X.strokeStyle = mix(T.curtain, -.2); X.lineWidth = .03; X.beginPath()
            for (var k = 1; k < 4; k++) { var x = a + (b - a) * k / 4; X.moveTo(x, 2.34); X.lineTo(x + (dir > 0 ? -.05 : .05) * k, .74) }
            X.stroke()
        })
        garland()
        // the whiteboard and its sticky notes (touched: the week of the routines)
        rect2(5.9, .98, 8.7, 1.98, NIGHT ? P.boardNight : P.white, T.frame, .05)
        ;[[P.klein, 1.78, 6.1, 7.2], [P.vermillon, 1.6, 6.1, 6.9], [P.vertdegris, 1.42, 6.1, 7.4], [P.ochre, 1.24, 6.1, 7.0]].forEach(function (s) {
            X.strokeStyle = s[0]; X.lineWidth = .04; X.beginPath(); X.moveTo(s[2], s[1]); X.lineTo(s[3], s[1]); X.stroke()
        })
        ;[[P.note1, 7.7, 1.55], [P.note2, 8.15, 1.62], [P.note3, 7.85, 1.18], [P.note4, 8.25, 1.2]].forEach(function (n) { rect2(n[1], n[2], n[1] + .32, n[2] + .3, n[0]) })
        rect2(6.6, .92, 8, .98, T.frame)
        // the Ornis prism poster
        rect2(4.55, 1.02, 5.65, 1.98, T.frame); rect2(4.6, 1.07, 5.6, 1.93, NIGHT ? P.nuit : P.white)
        ;[[P.klein, [[4.75, 1.2], [5.1, 1.8], [5.45, 1.2]]], [P.safran, [[4.9, 1.2], [5.1, 1.55], [5.3, 1.2]]],
          [P.vertdegris, [[5.1, 1.8], [5.45, 1.2], [5.5, 1.5]]]].forEach(function (f) {
            lin(f[1]); X.closePath(); X.fillStyle = f[0]; X.globalAlpha = .9; X.fill(); X.globalAlpha = 1
        })
        // the clock
        X.beginPath(); X.arc(9.45, 1.8, .3, 0, 7); X.fillStyle = T.cap; X.fill(); X.strokeStyle = T.frame; X.lineWidth = .06; X.stroke()
        X.lineWidth = .045; X.beginPath(); X.moveTo(9.45, 1.8); X.lineTo(9.45, 2.02); X.moveTo(9.45, 1.8); X.lineTo(9.6, 1.72); X.stroke()
        // the meeting room's art and its screen (off)
        rect2(.25, 1.05, .95, 1.9, T.frame); rect2(.3, 1.1, .9, 1.85, P.safran); rect2(.3, 1.1, .9, 1.4, P.vertdegris)
        rect2(1.05, 1.02, 2.95, 2, T.frame); rect2(1.1, 1.07, 2.9, 1.95, P.screenOff)
    })
    onLeft(function () {
        // the kitchen's wall cabinets
        rect2(5, 1.35, 7.95, 2.08, T.wood, mix(T.wood, -.3), .03)
        X.strokeStyle = mix(T.wood, -.3); X.lineWidth = .03; X.beginPath(); X.moveTo(6, 1.35); X.lineTo(6, 2.08); X.moveTo(7, 1.35); X.lineTo(7, 2.08); X.stroke()
        ;[5.85, 6.15, 6.85, 7.15].forEach(function (x) { rect2(x - .03, 1.45, x + .03, 1.62, T.frame) })
        rect2(5, .98, 6.95, 1.32, mix(T.cap, -.04))
        // the door (a new bot comes in by it)
        rect2(8.5, 0, 9.5, 1.82, T.frame); rect2(8.56, 0, 9.44, 1.76, T.door)
        rect2(8.68, .95, 9.32, 1.6, mix(T.door, -.08)); rect2(8.68, .15, 9.32, .85, mix(T.door, -.08))
        disc(8.72, .9, .05, P.brass)
        // a landscape poster
        rect2(9.95, .98, 11.7, 1.98, T.frame); rect2(10, 1.03, 11.65, 1.93, T.sky1)
        X.beginPath(); X.moveTo(10, 1.03); X.lineTo(10, 1.4); X.quadraticCurveTo(10.6, 1.75, 11.1, 1.35); X.quadraticCurveTo(11.4, 1.15, 11.65, 1.45)
        X.lineTo(11.65, 1.03); X.closePath(); X.fillStyle = P.vertdegris; X.fill()
        disc(10.6, 1.68, .12, P.safran)
        // coat hooks by the door
        rect2(7.98, 1.45, 8.38, 1.5, T.frame); [8.06, 8.3].forEach(function (x) { rect2(x - .02, 1.34, x + .02, 1.47, T.frame) })
        lin([[8.02, 1.35], [8.15, 1.38], [8.13, .95], [7.99, .92]]); X.closePath(); X.fillStyle = P.vermillon; X.fill()
    })
    var d = iso(0, 9, 2.02)
    X.fillStyle = T.ink; X.font = "bold 15px 'Schibsted Grotesk'"; X.textAlign = "center"; X.fillText("+", d[0], d[1])
}

// along the top of the walls: a fir garland in December, pennants (hearts, lanterns) on a feast
var PENNANTS = {
    valentine: ["vermillon", "bloom"], halloween: ["pumpkin", "witch"], newyear: ["gold", "white", "klein"],
    easter: ["bloom", "lavender", "safran", "mint"], music: ["klein", "vermillon", "safran"], mayday: ["white", "vertdegris"],
    candlemas: ["safran", "white"], pancakes: ["safran", "white"], aprilfools: ["lavender", "mint"], epiphany: ["gold", "vermillon"],
    carnival: ["klein", "safran", "vermillon", "vertdegris", "prune", "lavender"], martin: ["safran", "gold"],
    thanksgiving: ["ochre", "pumpkin", "safran"], christmas: ["vermillon", "vertdegris", "gold"], nikolaus: ["vermillon", "white"]
}
function garland() {
    if (XMAS) {
        X.strokeStyle = P.vertdegris; X.lineWidth = .05; X.beginPath()
        for (var c = .2; c < 13.7; c += .7) { X.moveTo(c, 2.5); X.quadraticCurveTo(c + .35, 2.3, c + .7, 2.5) }
        X.stroke()
        ;[P.vermillon, P.safran, P.klein, P.white].forEach(function (col, i) { for (var c2 = .55 + i * .7; c2 < 13.7; c2 += 2.8) rect2(c2 - .05, 2.35, c2 + .05, 2.44, col) })
        return
    }
    if (!EVENT) return
    var pal = (PENNANTS[EVENT] || ["safran"]).map(function (k) { return P[k] })
    X.strokeStyle = T.frame; X.lineWidth = .02; X.beginPath()
    for (var c3 = .2; c3 < 13.7; c3 += 1.4) { X.moveTo(c3, 2.52); X.quadraticCurveTo(c3 + .7, 2.36, c3 + 1.4, 2.52) }
    X.stroke()
    var i = 0
    for (var c4 = .35; c4 < 13.6; c4 += .35, i++) {
        var z = 2.52 - Math.sin(((c4 - .2) % 1.4) / 1.4 * Math.PI) * .11
        X.fillStyle = pal[i % pal.length]; X.beginPath()
        if (EVENT === "valentine") {
            X.arc(c4 - .045, z - .07, .05, 0, Math.PI * 2); X.arc(c4 + .045, z - .07, .05, 0, Math.PI * 2)
            X.moveTo(c4 - .095, z - .08); X.lineTo(c4 + .095, z - .08); X.lineTo(c4, z - .2)
        } else if (EVENT === "martin") {                      // Sankt Martin: lanterns
            X.arc(c4, z - .12, .07, 0, Math.PI * 2)
        } else { X.moveTo(c4 - .12, z); X.lineTo(c4 + .12, z); X.lineTo(c4, z - .24) }
        X.closePath(); X.fill()
    }
}

// what a feast puts on the floor: pumpkins (Halloween, Thanksgiving), eggs to find (Easter); drawn only that day
var FEST = [[13.5, 11.4, "pumpkin"], [3.4, 6.4, "pumpkin"], [9.3, 11.6, "pumpkin"],
            [2.5, 6.5, "egg", "bloom"], [7.5, 10.6, "egg", "lavender"], [10.5, 8.5, "egg", "safran"], [1.5, 9.5, "egg", "mint"],
            [11.5, 6.6, "egg", "vermillon"], [4.5, 6.6, "egg", "lavender"]]
function drawFest(f) {
    var x, y
    if (f[2] === "pumpkin") {
        if (EVENT !== "halloween" && EVENT !== "thanksgiving") return
        var a = iso(f[0], f[1], 0); x = a[0]; y = a[1]
        ell(x, y - 6, 9, 7, P.pumpkin); ell(x - 4, y - 6, 4, 6.5, mix(P.pumpkin, -.08)); X.fillStyle = P.vertdegris; X.fillRect(x - 1, y - 15, 2.5, 4)
        if (EVENT === "halloween") {
            X.fillStyle = P.witch; X.beginPath()
            X.moveTo(x - 5, y - 8); X.lineTo(x - 2, y - 8); X.lineTo(x - 3.5, y - 10.5); X.closePath()
            X.moveTo(x + 2, y - 8); X.lineTo(x + 5, y - 8); X.lineTo(x + 3.5, y - 10.5); X.closePath(); X.fill(); X.fillRect(x - 4, y - 5, 8, 1.6)
        }
    } else {
        if (EVENT !== "easter") return
        var b = iso(f[0], f[1], 0); x = b[0]; y = b[1]
        ell(x, y, 5, 2, T.shade || "rgba(0,0,0,.15)"); X.beginPath(); X.ellipse(x - 4.2, y - 11.8, 8.4, 11.6); X.fillStyle = P[f[3]]; X.fill()
        X.fillStyle = P.white; X.fillRect(x - 4, y - 7, 8, 1.4)
    }
}

// what falls past the window (snow, petals, leaves; bats at Halloween): a small canvas over the window, painted each
// frame while it moves (never in Calme: the room then stays still)
var WINDOW = { x: 320, y: 90, w: 120, h: 108 }
function windowFalls() {
    var fall = { winter: "snow", spring: "petal", autumn: "leaf" }[SEASON] || null
    return fall || EVENT === "halloween" ? (fall || "bats") : ""
}
function drawWindowFx(ctx, s, t) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0)
    X.clearRect(0, 0, 4096, 4096)
    var fall = { winter: "snow", spring: "petal", autumn: "leaf" }[SEASON] || null
    if (!fall && EVENT !== "halloween") return
    setT(s, 0, 0, s, -WINDOW.x * s, -WINDOW.y * s)
    onBack(function () {
        X.save(); X.beginPath(); X.rect(10.1, .8, 3.5, 1.45); X.clip()
        var n = fall === "snow" ? 28 : fall ? 9 : 0, sp = fall === "snow" ? .22 : .14
        var leaves = [P.pumpkin, P.vermillon, P.safran]
        for (var i = 0; i < n; i++) {
            var sx = 10.1 + ((hs(i, 3) * 3.5 + t * .06 * (.4 + hs(i, 4))) % 3.5), sz = 2.25 - ((t * sp * (.6 + hs(i, 5)) + hs(i, 6) * 1.45) % 1.45)
            if (fall === "snow") rect2(sx, sz, sx + .035, sz + .05, P.white)
            else rect2(sx, sz, sx + .06, sz + .04, fall === "petal" ? P.bloom : leaves[i % 3])
        }
        if (EVENT === "halloween") for (var k = 0; k < 3; k++) {
            var bx = 10.2 + ((t * .35 + k * 1.2) % 3.4), bz = 1.75 + Math.sin(t * 2 + k) * .16, w = Math.sin(t * 14 + k) * .05
            X.fillStyle = P.witch; X.beginPath(); X.moveTo(bx - .14, bz + .05 + w); X.lineTo(bx, bz - .02); X.lineTo(bx + .14, bz + .05 + w)
            X.lineTo(bx, bz + .03); X.closePath(); X.fill()
        }
        X.restore()
    })
}

// ---- the furniture: one piece each, painted on its own (QML stacks them with the bots by depth) ------------------------
// {kind, ref, key (depth), c, r, w, d, h (how high it may draw), owner} — the desks' owner is set by sync()
var PIECES = (function () {
    var out = []
    DESKS.forEach(function (d, i) { out.push({ kind: "desk", ref: d, seat: i, key: d.c + d.r + 1, c: d.c, r: d.r, w: 1, d: 1, h: 1.3 }) })
    SEATS.forEach(function (s) { out.push({ kind: "chair", ref: s, key: s.c + s.r + .9, c: s.c, r: s.r, w: 1, d: 1, h: .9 }) })
    FIXED.forEach(function (f) {
        out.push({ kind: "fixed", ref: f, key: f.c + f.w / 2 + f.r + f.d / 2 + (f.t.indexOf("glass") === 0 ? .05 : 0), c: f.c, r: f.r, w: f.w, d: f.d, h: (f.h || .6) + .5 })
    })
    DECOR.forEach(function (d) { out.push({ kind: "decor", ref: d, key: d.c + d.r + 1, c: d.c, r: d.r, w: 1, d: 1, h: d.t === "lampe" ? 1.8 : 1.6 }) })
    FEST.forEach(function (f) {
        out.push({ kind: "fest", ref: f, key: f[0] + f[1] + (f[2] === "egg" ? 1 : 0), c: Math.floor(f[0]), r: Math.floor(f[1]), w: 1, d: 1, h: .6 })
    })
    return out
})()
// the piece's box in world units (where its canvas goes)
function bounds(p) {
    var pad = 16, a = iso(p.c, p.r + p.d), b = iso(p.c + p.w, p.r), top = iso(p.c, p.r, p.h), bot = iso(p.c + p.w, p.r + p.d, 0)
    return { x: a[0] - pad, y: top[1] - pad, w: b[0] - a[0] + 2 * pad, h: bot[1] - top[1] + 2 * pad }
}
function drawPiece(ctx, p, s, bx, by, owner) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0)
    X.clearRect(0, 0, 4096, 4096)
    setT(s, 0, 0, s, -bx * s, -by * s)
    if (p.kind === "desk") drawDesk(p.ref, owner)
    else if (p.kind === "chair") drawChair(p.ref)
    else if (p.kind === "fixed") drawFixed(p.ref)
    else if (p.kind === "fest") drawFest(p.ref)
    else drawDecor(p.ref)
}
// the colour of a desk's screen, from its owner's state (a tool only changes this, never where the bot is)
function screenColor(b) {
    if (!b) return null
    switch (b.mode) {
    case "work": return b.tool === "think" ? P.screenThink : P.screenWork
    case "ask": return P.screenAsk
    case "done": return P.screenDone
    default: return null
    }
}
function legs(c, r, w, d, h, col) { [[c, r], [c + w - .08, r], [c, r + d - .08], [c + w - .08, r + d - .08]].forEach(function (p) { box(p[0], p[1], .08, .08, h, 0, col) }) }
function drawDesk(d, b) {
    box(d.c + .1, d.r + .16, .8, .68, .44, 0, T.white)
    line(iso(d.c + .5, d.r + .84, .06), iso(d.c + .5, d.r + .84, .38), mix(T.white, -.18))
    box(d.c + .04, d.r + .1, .92, .8, .06, .44, T.wood)
    box(d.c + .46, d.r + .24, .08, .08, .12, .5, P.slate)
    box(d.c + .2, d.r + .2, .6, .07, .4, .6, NIGHT ? P.prusseNight : P.slate)
    var col = screenColor(b)
    if (col) {
        line(iso(d.c + .22, d.r + .21, 1.0), iso(d.c + .78, d.r + .21, 1.0), col, 2.5)
        var gp = iso(d.c + .5, d.r, .85), g = X.createRadialGradient(gp[0], gp[1], 0, gp[0], gp[1], 38)
        g.addColorStop(0, rgba(col, NIGHT ? .6 : .27)); g.addColorStop(1, rgba(col, 0))
        X.fillStyle = g; X.fillRect(gp[0] - 38, gp[1] - 38, 76, 76)
    }
    box(d.c + .28, d.r + .46, .42, .15, .02, .5, NIGHT ? P.keyboardNight : P.keyboard)
    if (b) deskKit(d, b)
    if (b) {
        if (!d.mugDown) box(d.c + .74, d.r + .6, .1, .1, .11, .5, P.white)                   // its mug (Miette may push it)
        box(d.c + .52, d.r + .72, .32, .05, .07, .5, b.color)                                // its name plate
        if (b.unread) {                                                                       // a message for it: an envelope
            box(d.c + .3, d.r + .62, .26, .18, .02, .5, P.white)
            var e = iso(d.c + .43, d.r + .71, .53); ell(e[0], e[1], 2.2, 1.5, P.vermillon)
        }
        if (b.mode === "work" && b.source === "routine") {                                    // a routine runs: its alarm clock
            var k = iso(d.c + .62, d.r + .64, .5)
            ell(k[0], k[1] - 5, 5, 5, P.vermillon); ell(k[0], k[1] - 5, 3.4, 3.4, P.white)
            ell(k[0] - 3.5, k[1] - 10, 2, 2, P.vermillon); ell(k[0] + 3.5, k[1] - 10, 2, 2, P.vermillon)
        }
    } else if (hs(d.c, d.r) < .5) box(d.c + .74, d.r + .6, .1, .1, .11, .5, hs(d.r, d.c) < .5 ? P.white : P.safran)
    else { box(d.c + .1, d.r + .55, .22, .28, .03, .5, P.white); box(d.c + .12, d.r + .57, .22, .28, .03, .53, P.paper) }
    if (!b && hs(d.r, d.c, 2) < .55) {
        box(d.c + .78, d.r + .18, .12, .12, .1, .5, P.vermillon)
        var x = iso(d.c + .84, d.r + .24, .72); ell(x[0], x[1], 6.5, 5, P.vertdegris); ell(x[0] + 2, x[1] - 3, 4, 3.5, P.mint)
    }
}
// what stands on a bot's desk comes from the tools it really uses (Bots.kit: its profile, its folder), since nobody's
// bots are known in advance: code, a second screen; agenda, a calendar; web, a globe; mail, a letter tray; files, folders
function deskKit(d, b) {
    var t = b.kit || [], c = d.c, r = d.r
    if (t.indexOf("code") >= 0) {
        box(c + .08, r + .32, .06, .06, .1, .5, P.slate)
        box(c + .05, r + .2, .06, .34, .32, .6, NIGHT ? P.prusseNight : P.slate)
        if (screenColor(b)) line(iso(c + .11, r + .22, .9), iso(c + .11, r + .52, .9), P.mint, 2)
    }
    if (t.indexOf("agenda") >= 0) { box(c + .08, r + .2, .2, .08, .2, .5, P.white); box(c + .08, r + .2, .2, .08, .05, .7, P.vermillon) }
    if (t.indexOf("web") >= 0) {
        box(c + .82, r + .24, .08, .08, .12, .5, P.trunk)
        var g = iso(c + .86, r + .28, .86)
        ell(g[0], g[1], 6, 6, P.screenWork); ell(g[0] - 1.5, g[1] - 1, 2.5, 3, P.mint); ell(g[0] + 2.5, g[1] + 2, 1.8, 1.5, P.mint)
    }
    if (t.indexOf("mail") >= 0) { box(c + .08, r + .56, .28, .3, .06, .5, P.offline); box(c + .11, r + .59, .22, .24, .03, .54, P.white) }
    if (t.indexOf("files") >= 0) {
        var f = t.indexOf("mail") >= 0 ? [c + .62, r + .26] : [c + .1, r + .58]
        ;[P.safran, P.screenWork, P.vertdegris].forEach(function (col, i) { box(f[0], f[1], .2, .26, .03, .5 + i * .035, col) })
    }
}

// what a bot wears, drawn over its face (BotFace's unit square): the accessory chosen in its card or its sheet, or
// headphones while it works long without one. Painted again only when that changes.
var EYE_Y = { triangle: .62, cloud: .52, pill: .46, teardrop: .58 }, TOPS = { triangle: .04, teardrop: .03, cloud: .06, blob: .04, pill: .18 }
// a feast dresses everybody (Christmas, Nikolaus: a red hat; New Year, Karneval: a party hat) or one of them (Halloween:
// a witch's hat; Epiphany: the crown, to the one the day picks); a bot's birthday, its party hat; in winter, a scarf
function festHat(b) {
    if (EVENT === "christmas" || EVENT === "nikolaus") return "santa"
    if (EVENT === "newyear" || EVENT === "carnival") return "party"
    if (EVENT === "halloween" || EVENT === "epiphany") {
        var ids = bots.map(function (x) { return x.id }).sort()
        var one = ids[EVENT === "halloween" ? 0 : (FORCED || new Date()).getFullYear() % Math.max(1, ids.length)]
        if (b.id === one) return EVENT === "halloween" ? "witch" : "crown"
    }
    return ""
}
function hat(b) {
    if (!b) return ""
    var h = festHat(b) || (birthday(b) ? "party" : "") || b.acc
            || (b.mode === "work" && b.workSince !== undefined && now - b.workSince > 8 ? "headphones" : "")
            || (SEASON === "summer" && b.mode === "free" && !NIGHT ? "sun" : "")
    return h + (SEASON === "winter" ? "+scarf" : "")
}
function drawAcc(ctx, size, shape, h) {           // the canvas is 1.4 × the face, the face .2 in from its sides
    X = ctx
    setT(1, 0, 0, 1, 0, 0)
    X.clearRect(0, 0, 4096, 4096)
    if (!h) return
    setT(size, 0, 0, size, size * .2, size * .2)
    var scarf = h.indexOf("+scarf") >= 0
    h = h.split("+")[0]
    var top = TOPS[shape] !== undefined ? TOPS[shape] : .02, ey = EYE_Y[shape] || .47, es = shape === "triangle" ? .13 : .16
    switch (h) {
    case "glasses":
    case "sun":
        X.strokeStyle = P.ink; X.lineWidth = .035
        ;[.5 - es, .5 + es].forEach(function (ex) {
            X.beginPath(); X.arc(ex, ey, .11, 0, Math.PI * 2)
            if (h === "sun") { X.fillStyle = P.ink; X.fill() }
            X.stroke()
        })
        X.beginPath(); X.moveTo(.5 - es + .11, ey); X.lineTo(.5 + es - .11, ey); X.stroke()
        break
    case "cap":
        X.fillStyle = P.vermillon; X.beginPath(); X.arc(.5, top + .2, .26, Math.PI, 0); X.closePath(); X.fill()
        X.fillRect(.5, top + .15, .42, .06)
        break
    case "beanie":
        X.fillStyle = P.vermillon; X.beginPath(); X.arc(.5, top + .24, .3, Math.PI, 0); X.closePath(); X.fill()
        X.fillStyle = P.white; X.fillRect(.2, top + .19, .6, .07); X.beginPath(); X.arc(.5, top - .07, .07, 0, Math.PI * 2); X.fill()
        break
    case "bow":
        var y = Math.min(.9, ey + .27)
        X.fillStyle = P.vermillon; X.beginPath()
        X.moveTo(.5, y); X.lineTo(.36, y - .07); X.lineTo(.36, y + .07); X.closePath()
        X.moveTo(.5, y); X.lineTo(.64, y - .07); X.lineTo(.64, y + .07); X.closePath(); X.fill()
        break
    case "headphones":
        X.strokeStyle = P.nuit; X.lineWidth = .06; X.beginPath(); X.arc(.5, ey, .42, Math.PI * 1.08, Math.PI * 1.92); X.stroke()
        X.fillStyle = P.nuit; X.fillRect(.04, ey - .1, .1, .2); X.fillRect(.86, ey - .1, .1, .2)
        break
    case "crown":
        var cy = top + .03
        X.fillStyle = P.gold; X.beginPath()
        X.moveTo(.3, cy); X.lineTo(.3, cy - .16); X.lineTo(.4, cy - .07); X.lineTo(.5, cy - .2); X.lineTo(.6, cy - .07)
        X.lineTo(.7, cy - .16); X.lineTo(.7, cy); X.closePath(); X.fill()
        break
    case "party":
        var py = top + .04
        X.fillStyle = P.lavender; X.beginPath(); X.moveTo(.36, py); X.lineTo(.64, py); X.lineTo(.53, py - .34); X.closePath(); X.fill()
        X.fillStyle = P.safran; X.fillRect(.4, py - .12, .2, .04); X.beginPath(); X.arc(.53, py - .36, .045, 0, Math.PI * 2); X.fill()
        break
    case "santa":
        var sy = top + .06
        X.fillStyle = P.vermillon; X.beginPath(); X.moveTo(.26, sy); X.lineTo(.74, sy); X.quadraticCurveTo(.72, sy - .3, .9, sy - .2); X.closePath(); X.fill()
        X.fillStyle = P.white; X.fillRect(.24, sy - .03, .52, .08); X.beginPath(); X.arc(.9, sy - .2, .06, 0, Math.PI * 2); X.fill()
        break
    case "witch":
        var wy = top + .06
        X.fillStyle = P.witch; X.fillRect(.14, wy - .03, .72, .05)
        X.beginPath(); X.moveTo(.32, wy); X.lineTo(.68, wy); X.lineTo(.6, wy - .44); X.closePath(); X.fill()
        X.fillStyle = P.safran; X.fillRect(.33, wy - .08, .34, .04)
        break
    }
    if (scarf) {
        var fy = shape === "pill" ? .7 : .76
        X.fillStyle = P.vermillon; X.fillRect(.2, fy, .6, .08)
        X.fillStyle = P.white; for (var k = .26; k < .78; k += .12) X.fillRect(k, fy, .04, .08)
        X.fillStyle = P.vermillon; X.fillRect(.6, fy + .04, .09, .2)
    }
}

function drawChair(s) {
    box(s.c + .45, s.r + .45, .1, .1, .2, 0, P.slate)
    box(s.c + .25, s.r + .3, .5, .46, .1, .2, T.chair)
    box(s.c + .25, s.r + .18, .5, .12, .55, .28, mix(T.chair, -.1))
}
function armchair(c, r, col) {
    box(c + .12, r + .2, .76, .66, .28, 0, col); box(c + .18, r + .3, .64, .5, .08, .28, mix(col, .15)); box(c + .12, r + .1, .76, .18, .72, 0, mix(col, -.12))
    box(c + .08, r + .2, .12, .66, .46, 0, mix(col, -.05)); box(c + .8, r + .2, .12, .66, .46, 0, mix(col, -.05))
}
function drawFixed(f) {
    var W0 = T.white, p
    switch (f.t) {
    case "meetTable":
        legs(1.3, 1.3, 1.4, 1.4, .4, W0); box(1.15, 1.15, 1.7, 1.7, .06, .4, T.wood); box(1.75, 1.85, .42, .3, .02, .46, P.laptop)
        box(1.75, 1.8, .42, .04, .26, .46, P.slate); box(2.35, 1.4, .14, .14, .12, .46, P.white)
        if (SEASON === "spring" || SEASON === "summer") {
            box(1.35, 1.35, .14, .14, .2, .46, P.lavender); p = iso(1.42, 1.42, .72)
            ;[[P.vermillon, -4, -2], [P.safran, 3, -4], [P.bloom, 0, -7], [P.white, -2, -9]].forEach(function (f2) { ell(p[0] + f2[1], p[1] + f2[2], 2.6, 2.6, f2[0]) })
        }
        break
    case "sofa":
        var col = T.fabric
        box(11.05, 1.18, 1.9, .72, .3, 0, col); box(11.12, 1.3, .86, .56, .09, .3, mix(col, .18)); box(12.02, 1.3, .86, .56, .09, .3, mix(col, .18))
        box(11.05, 1.04, 1.9, .24, .8, 0, mix(col, -.12)); box(11.0, 1.18, .16, .72, .52, 0, mix(col, -.05)); box(12.84, 1.18, .16, .72, .52, 0, mix(col, -.05))
        box(11.25, 1.2, .3, .12, .3, .38, P.klein); box(12.45, 1.2, .3, .12, .3, .38, mix(T.white, -.05))
        if (SEASON === "winter" || SEASON === "autumn") {
            box(12.25, 1.28, .56, .6, .03, .39, P.vermillon)
            ;[12.37, 12.55, 12.7].forEach(function (k) { box(k, 1.28, .04, .6, .031, .392, P.safran) })
        }
        break
    case "coffee":
        box(13.08, .1, .84, .8, .52, 0, W0); box(13.04, .06, .92, .88, .05, .52, T.wood); box(13.3, .18, .45, .38, .5, .57, P.slate)
        p = iso(13.75, .45, .95); ell(p[0], p[1], 2.4, 2.4, P.vermillon)
        box(13.45, .66, .14, .14, .12, .57, P.white); box(13.68, .62, .12, .12, .1, .57, P.safran)
        break
    case "armchair": armchair(f.c, f.r, P[f.col]); break
    case "groupTable":
        legs(5.25, 8.25, 1.5, .5, .4, W0); box(5.1, 8.12, 1.8, .76, .06, .4, T.wood); box(5.35, 8.3, .4, .3, .02, .46, P.white)
        box(6.2, 8.35, .36, .26, .02, .46, P.laptop); box(6.2, 8.32, .36, .04, .24, .46, P.slate); box(6.7, 8.62, .1, .1, .11, .46, P.safran)
        treats()
        break
    case "front":
        box(11.08, 9.2, 1.84, .66, .55, 0, W0)
        poly([iso(11.08, 9.86, .18), iso(12.92, 9.86, .18), iso(12.92, 9.86, .32), iso(11.08, 9.86, .32)], NIGHT ? P.lavender : P.klein)
        box(11.02, 9.14, 1.96, .78, .06, .55, T.wood)
        box(11.6, 9.35, .5, .34, .02, .61, P.laptop); box(11.6, 9.3, .5, .05, .32, .61, P.slate); box(12.5, 9.4, .12, .12, .1, .61, P.klein)
        box(11.22, 9.4, .24, .05, .26, .61, T.frame)
        poly([iso(11.25, 9.4, .65), iso(11.43, 9.4, .65), iso(11.43, 9.4, .84), iso(11.25, 9.4, .84)], P.photoSky)
        poly([iso(11.25, 9.4, .65), iso(11.43, 9.4, .65), iso(11.43, 9.4, .72), iso(11.34, 9.4, .76), iso(11.25, 9.4, .7)], P.vertdegris)
        if (EVENT === "mayday") {                         // le 1er mai: a sprig of lily of the valley
            box(12.15, 9.55, .12, .12, .12, .61, P.terracotta)
            var q = iso(12.21, 9.61, .75)
            X.strokeStyle = P.vertdegris; X.lineWidth = 1.2; X.beginPath(); X.moveTo(q[0], q[1]); X.quadraticCurveTo(q[0] + 2, q[1] - 8, q[0] + 6, q[1] - 9); X.stroke()
            for (var k = 0; k < 4; k++) ell(q[0] + 1 + k * 1.6, q[1] - 6 - k * .8, 1.5, 1.7, P.white)
        }
        p = iso(12.56, 9.46, .82); ell(p[0], p[1], 6, 5, P.vertdegris)
        p = iso(11.5, 9.86, .25)                     // « Vous » along the desk's front, slanted as it is
        X.save(); X.translate(p[0], p[1] + 3); X.rotate(Math.atan2(TH, TW))
        X.fillStyle = P.white; X.font = "bold 9px 'Schibsted Grotesk'"; X.textAlign = "center"; X.fillText(L.you_short || "", 0, 0)
        X.restore()
        break
    case "counter":
        box(.06, 5.06, .84, 1.88, .55, 0, W0)
        ;[5.7, 6.35].forEach(function (r) { line(iso(.9, r, .08), iso(.9, r, .48), mix(W0, -.2)) })
        box(0, 5, .94, 2, .06, .55, T.wood)
        poly([iso(.2, 5.25, .62), iso(.7, 5.25, .62), iso(.7, 5.75, .62), iso(.2, 5.75, .62)], P.steel); box(.35, 6.3, .2, .2, .22, .61, P.vermillon)
        p = iso(.55, 6.7, .66); ell(p[0], p[1], 8, 4, P.white); ell(p[0] - 2, p[1] - 3, 3, 3, P.safran); ell(p[0] + 3, p[1] - 3, 3, 3, P.vermillon); ell(p[0], p[1] - 5, 3, 3, P.mint)
        break
    case "fridge":
        box(.06, 7.08, .82, .84, 1.75, 0, T.fridge); line(iso(.88, 7.08, 1.15), iso(.88, 7.92, 1.15), mix(T.fridge, -.25))
        line(iso(.88, 7.2, 1.25), iso(.88, 7.2, 1.6), P.handle, 2); line(iso(.88, 7.2, .6), iso(.88, 7.2, 1.0), P.handle, 2)
        ;[[P.safran, 7.5, 1.45], [P.screenWork, 7.7, 1.3]].forEach(function (m) { poly([iso(.885, m[1], m[2]), iso(.885, m[1] + .14, m[2]), iso(.885, m[1] + .14, m[2] + .14), iso(.885, m[1], m[2] + .14)], m[0]) })
        break
    case "shelfL":
        box(.04, 10.04, .5, 1.92, 1.75, 0, NIGHT ? P.shelfNight : mix(T.wood, -.25))
        var books = [P.klein, P.vermillon, P.vertdegris, P.safran, P.prune, P.keyboard, P.teal]
        ;[.1, .55, 1.0, 1.45].forEach(function (z) {
            box(.04, 10.04, .5, 1.92, .04, z, mix(T.wood, -.1))
            var rr = 10.12, k = 0
            while (rr < 11.85) {
                var w = .07 + hs(k, z * 10 | 0) * .07, hh = .24 + hs(z * 10 | 0, k) * .12, bc = books[Math.floor(hs(k, z * 7 | 0, 2) * books.length)]
                poly([iso(.54, rr, z + .04), iso(.54, rr + w, z + .04), iso(.54, rr + w, z + .04 + hh), iso(.54, rr, z + .04 + hh)], bc)
                rr += w + .015; k++
                if (hs(k, z * 3 | 0, 4) < .12) rr += .18
            }
        })
        break
    case "printer":
        box(13.1, 7.1, .8, .8, .5, 0, W0); box(13.18, 7.2, .62, .56, .22, .5, P.keyboard); box(13.3, 7.28, .4, .4, .02, .72, P.white)
        p = iso(13.8, 7.5, .62); ell(p[0], p[1], 2, 2, P.screenDone)
        break
    case "cooler":
        box(13.25, 6.25, .5, .5, .78, 0, W0); box(13.32, 6.32, .36, .36, .42, .78, P.water, .85)
        p = iso(13.75, 6.5, .5); ell(p[0], p[1], 2.2, 2.2, P.screenWork)
        break
    case "babyfoot":
        legs(8.15, 7.15, 1.7, .7, .4, P.trunk); box(8.1, 7.12, 1.8, .76, .18, .4, P.walnut)
        poly([iso(8.18, 7.2, .58), iso(9.82, 7.2, .58), iso(9.82, 7.8, .58), iso(8.18, 7.8, .58)], P.pitch)
        line(iso(9, 7.2, .585), iso(9, 7.8, .585), P.white, 1)
        ;[[8.45, P.vermillon], [8.8, P.klein], [9.2, P.vermillon], [9.55, P.klein]].forEach(function (rod) {
            line(iso(rod[0], 7.02, .66), iso(rod[0], 7.98, .66), P.steel, 1.6)
            ;[7.32, 7.5, 7.68].forEach(function (r) { var q = iso(rod[0], r, .6); ell(q[0], q[1] - 2, 2, 3, rod[1]) })
        })
        break
    case "radio":
        box(10.2, 3.2, .6, .6, .42, 0, T.wood); box(10.16, 3.16, .68, .68, .05, .42, mix(T.wood, -.1)); box(10.28, 3.35, .44, .25, .25, .47, P.vermillon)
        p = iso(10.5, 3.6, .6); ell(p[0] + 3, p[1], 3.4, 3.4, P.speaker)
        line(iso(10.66, 3.4, .72), iso(10.86, 3.25, 1.15), P.antenna, 1.4)
        break
    case "glassC":
        box(f.c + .46, f.r, .08, 1, 1.55, 0, T.glass, .22); line(iso(f.c + .5, f.r, 1.55), iso(f.c + .5, f.r + 1, 1.55), mix(T.glass, -.3), 1.5)
        break
    case "glassR":
        box(f.c, f.r + .46, 1, .08, 1.55, 0, T.glass, .22); line(iso(f.c, f.r + .5, 1.55), iso(f.c + 1, f.r + .5, 1.55), mix(T.glass, -.3), 1.5)
        break
    }
}
// on the group's table: the Friday treat of the language (croissants, doughnuts, pretzels), a galette des rois,
// a stack of crêpes or pancakes, a pumpkin pie
function treats() {
    var kind = EVENT === "epiphany" && LANG === "fr" ? "galette" : EVENT === "candlemas" || EVENT === "pancakes" ? "crepes"
             : EVENT === "thanksgiving" ? "pie" : EVENT === "carnival" ? "donuts"
             : FRIDAY ? (LANG === "en" ? "donuts" : LANG === "de" ? "pretzels" : "croissants") : ""
    if (!kind) return
    var a = iso(5.55, 8.5, .46), x = a[0], y = a[1]
    ell(x, y, 12, 5.5, P.white)
    if (kind === "galette" || kind === "pie") {
        ell(x, y - 2, 9.5, 4.2, kind === "pie" ? P.pastry : P.galette); ell(x, y - 3.4, 8, 3.4, kind === "pie" ? P.pumpkin : P.galetteTop)
        X.strokeStyle = P.galetteLine; X.lineWidth = .8; X.beginPath(); X.moveTo(x - 5, y - 4); X.lineTo(x + 5, y - 2.5); X.moveTo(x - 3, y - 1.5); X.lineTo(x + 4, y - 5); X.stroke()
    } else if (kind === "crepes") {
        for (var k = 0; k < 4; k++) ell(x, y - 1 - k * 1.7, 8.5, 3.6, k % 2 ? P.galetteTop : P.crepe)
    } else if (kind === "donuts") {
        ;[[-4, -1], [4, -2], [0, 1.5]].forEach(function (o, i) {
            ell(x + o[0], y + o[1] - 2, 4.6, 2.6, P.pastryTop); ell(x + o[0], y + o[1] - 2.6, 3.6, 1.9, [P.bloom, P.witch, P.white][i]); ell(x + o[0], y + o[1] - 2.6, 1.2, .7, P.pastryTop)
        })
    } else if (kind === "pretzels") {
        X.strokeStyle = P.pretzel; X.lineWidth = 1.6
        ;[[-4, -1], [4, -2]].forEach(function (o) {
            X.beginPath(); X.ellipse(x + o[0] - 4, y + o[1] - 4.5, 4, 3); X.stroke(); X.beginPath(); X.ellipse(x + o[0], y + o[1] - 4.5, 4, 3); X.stroke()
        })
    } else for (var j = 0; j < 3; j++) {
        var o = [[-4, -1], [4, -2], [0, 1.5]][j]
        ell(x + o[0], y + o[1] - 2, 5, 2.8, P.pastry); ell(x + o[0], y + o[1] - 3, 3.4, 1.7, P.pastryTop)
    }
}

function drawDecor(d) {
    var c = d.c, r = d.r, v = hs(c, r, 9), p
    switch (d.t) {
    case "plante":
        box(c + .3, r + .3, .4, .4, .36, 0, v < .5 ? P.terracotta : (NIGHT ? P.potNight : P.pot))
        p = iso(c + .5, r + .5, .36)
        var tall = v > .6
        if (tall) { X.strokeStyle = P.trunk; X.lineWidth = 2; X.beginPath(); X.moveTo(p[0], p[1]); X.lineTo(p[0], p[1] - 22); X.stroke() }
        ;[[0, -16 - (tall ? 14 : 0), 11, 13, P.leaf1], [-8, -10, 9, 10, P.vertdegris], [8, -12, 9, 10, P.vertdegris], [-3, -20 - (tall ? 14 : 0), 8, 9, P.leaf2],
          [5, -6, 7, 7, P.mint], [-6, -24 - (tall ? 12 : 0), 5, 6, P.mint]].forEach(function (l) { ell(p[0] + l[0], p[1] + l[1], l[2], l[3], l[4]) })
        break
    case "lampe":
        p = iso(c + .5, r + .5, 0); ell(p[0], p[1], 8, 4, P.antenna); box(c + .47, r + .47, .06, .06, 1.25, 0, P.antenna)
        var a = iso(c + .5, r + .5, 1.62), e = iso(c + .5, r + .5, 1.22)
        lin([[a[0] - 7, a[1]], [a[0] + 7, a[1]], [e[0] + 12, e[1]], [e[0] - 12, e[1]]]); X.closePath()
        X.fillStyle = NIGHT ? P.lampOn : P.lampOff; X.fill(); X.strokeStyle = mix(P.lampOff, -.2); X.lineWidth = 1; X.stroke()
        break
    case "sapin":
        if (!XMAS) break
        box(c + .36, r + .36, .28, .28, .22, 0, P.vermillon)
        p = iso(c + .5, r + .5, .22)
        ;[[0, 20, 22, P.leaf1], [13, 16, 19, P.vertdegris], [25, 11, 16, P.leaf2]].forEach(function (t) {
            X.beginPath(); X.moveTo(p[0] - t[1], p[1] - t[0]); X.lineTo(p[0] + t[1], p[1] - t[0]); X.lineTo(p[0], p[1] - t[0] - t[2] - 6); X.closePath()
            X.fillStyle = t[3]; X.fill()
        })
        var LI = [P.safran, P.vermillon, P.lavender, P.white]
        for (var i = 0; i < 11; i++) ell(p[0] + (hs(i, 1) - .5) * 28 * (1 - i / 14), p[1] - 4 - i * 3.4, 1.8, 1.8, LI[i % 4])
        X.fillStyle = P.gold; X.beginPath()
        for (var k = 0; k < 10; k++) { var an = -Math.PI / 2 + k * Math.PI / 5, rr = k % 2 ? 2.4 : 5.5; X.lineTo(p[0] + Math.cos(an) * rr, p[1] - 50 + Math.sin(an) * rr) }
        X.closePath(); X.fill()
        box(c + .08, r + .66, .26, .26, .2, 0, P.vermillon); box(c + .18, r + .66, .06, .26, .205, 0, P.gold)
        box(c + .64, r + .1, .24, .24, .16, 0, P.klein); box(c + .64, r + .19, .24, .06, .165, 0, P.white)
        break
    case "pouf":
        var col = P.prune, a2 = iso(c + .5, r + .5, 0), b2 = iso(c + .5, r + .5, .32)
        ell(a2[0], a2[1], 15, 7.5, mix(col, -.15)); X.fillStyle = mix(col, -.08); X.fillRect(a2[0] - 15, b2[1], 30, a2[1] - b2[1])
        ell(b2[0], b2[1], 15, 7.5, col); ell(b2[0] - 4, b2[1] - 1, 5, 2.5, mix(col, .2))
        break
    }
}
// at night, the lamps and the window glow (drawn over everything, under the labels)
function drawGlows(ctx, w, h, s, ox, oy) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0); X.clearRect(0, 0, w, h)
    if (!NIGHT) return
    setT(s, 0, 0, s, ox, oy)
    DECOR.forEach(function (d) {
        if (d.t !== "lampe") return
        var p = iso(d.c + .5, d.r + .5, 1.1), g = X.createRadialGradient(p[0], p[1], 0, p[0], p[1], 110)
        g.addColorStop(0, rgba(P.safran, .22)); g.addColorStop(1, rgba(P.safran, 0)); X.fillStyle = g; X.fillRect(p[0] - 110, p[1] - 110, 220, 220)
    })
}

// ---- the bots: their place and their state ----------------------------------------------------------------------------
var bots = []            // {id, title, face, color, seat, c, r, z, path, goal, mode, tool, source, …}
var now = 0
var calm = false
var _seats = {}          // bot id -> seat index (kept while the room lives; a new bot takes the first free one)

function rand(a, b) { return a + Math.random() * (b - a) }
function randi(a, b) { return Math.floor(rand(a, b + 1)) }
function pick(a) { return a[Math.floor(Math.random() * a.length)] }
function by(id) { for (var i = 0; i < bots.length; i++) if (bots[i].id === id) return bots[i]; return null }

// a bot's home: its desk's seat, or for the 7th bot and after, a chair of the meeting room (shared desks)
function home(b) {
    if (b.seat !== null) return [SEATS[b.seat].c, SEATS[b.seat].r]
    var extra = bots.filter(function (x) { return x.seat === null })
    return MEET[extra.indexOf(b) % MEET.length]
}
function tileOf(b) { return [Math.floor(b.c), Math.floor(b.r)] }
function atTile(b, t) { return !b.path.length && Math.floor(b.c) === t[0] && Math.floor(b.r) === t[1] }
function atHome(b) { return atTile(b, home(b)) }
function goTo(b, t) {
    if (b.goal && b.goal[0] === t[0] && b.goal[1] === t[1]) return
    b.goal = [t[0], t[1]]
    if (calm) { b.c = t[0] + .5; b.r = t[1] + .5; b.path = []; return }
    b.path = findPath(tileOf(b), t) || []
}

// the real bots (bots.room) into the room: who is here, their seat, their lasting state
function sync(rows) {
    var ids = {}
    rows.forEach(function (row) { ids[row.id] = true })
    // a bot gone (deleted, hidden): « gone » ends its chat or its game, the partner is left free
    bots = bots.filter(function (b) { if (!ids[b.id]) { delete _seats[b.id]; b.mode = "gone"; return false } return true })
    var taken = {}
    for (var id in _seats) taken[_seats[id]] = true
    rows.slice().sort(function (a, b) { return a.id < b.id ? -1 : 1 }).forEach(function (row) {
        if (row.id in _seats) return
        var seat = null
        for (var i = 0; i < SEATS.length; i++) if (!taken[i]) { seat = i; break }
        _seats[row.id] = seat
        if (seat !== null) taken[seat] = true
    })
    var wall = Date.now() / 1000
    rows.forEach(function (row) {
        var b = by(row.id)
        if (!b) {
            b = { id: row.id, path: [], goal: null, mode: "free", z: .44, ph: Math.random() * 6, rest: rand(4, 12), wCount: 0, wLimit: randi(3, 5),
                  wTimer: rand(1, 5), askSince: 0, doneAt: -99, walking: false, seated: true }
            bots.push(b)
            b.seat = _seats[row.id]
            var h = home(b); b.c = h[0] + .5; b.r = h[1] + .5; b.goal = h
            if (row.doneAt && wall - row.doneAt < DONE_DELAY) { b.mode = "done"; b.doneAt = now - (wall - row.doneAt) }
        }
        b.seat = _seats[row.id]
        b.title = row.title; b.face = row.face || {}; b.color = (row.face && row.face.color) || P.lavender
        if ((row.unread || 0) > (b.unread || 0) && b.synced && !row.paused) sendCourier(b)   // a new message: brought in
        b.synced = true
        b.tool = row.tool || ""; b.source = row.source || ""; b.unread = row.unread || 0
        b.kit = row.kit || []; b.acc = row.accessory || ""; b.born = row.born || ""; b.shape = (row.face && row.face.shape) || "hexagon"
        var want = row.paused ? "offline" : row.asking ? "ask" : row.busy ? "work" : ""
        if (want) {
            if (b.mode !== want) {
                if (want === "ask") b.askSince = now
                if (want === "work") b.workSince = now
                b.rest = 0
                b.mode = want
            }
        } else if (b.mode === "work" || b.mode === "ask") { b.mode = "done"; b.doneAt = now }
        else if (b.mode === "offline") { b.mode = "done"; b.doneAt = now - DONE_DELAY }
    })
    // a group's turn: at the group's table, one chair each
    var g = 0
    bots.forEach(function (b) { b.group = b.mode === "work" && b.source === "group" ? g++ % GROUP.length : null })
}

function decide(b, dt) {
    var h = home(b)
    if (calm) {
        if (b.mode === "done" && now - b.doneAt >= DONE_DELAY) b.mode = "free"
        goTo(b, h); return
    }
    switch (b.mode) {
    case "offline": goTo(b, h); break
    case "ask":
        if (now - b.askSince >= ASK_DELAY) {
            var q = bots.filter(function (x) { return x.mode === "ask" && now - x.askSince >= ASK_DELAY }).sort(function (a, c) { return a.askSince - c.askSince })
            var i = q.indexOf(b)
            goTo(b, i < FRONT.length ? FRONT[i] : h)
        }
        break
    case "work": goTo(b, b.group !== null ? GROUP[b.group] : h); break
    case "done":
        if (now - b.doneAt >= DONE_DELAY) { b.mode = "free"; b.wCount = 0; b.wLimit = randi(3, 5); b.wTimer = rand(.5, 2.5) }
        break
    case "free": wander(b, dt); break
    }
}
// free time, slowly: a few spots (coffee, sofa, window…), then a long rest at its desk
function wander(b, dt) {
    if (b.path.length || b.convo || b.match) return
    if (b.rest > 0) {
        if (atHome(b)) { b.rest -= dt; restLife(b, dt) }
        if (b.rest <= 0) { b.wCount = 0; b.wLimit = randi(3, 5); b.wTimer = rand(1, 4); b.doze = false; b.restT = 0 }
        return
    }
    b.wTimer -= dt
    if (b.wTimer > 0) return
    if (b.wCount >= b.wLimit) { b.rest = rand(22, 40); goTo(b, home(b)); return }
    var taken = {}
    bots.forEach(function (x) { if (x !== b && x.goal) taken[key(x.goal[0], x.goal[1])] = true })
    var free = POIS.filter(function (p) { return !taken[key(p[0], p[1])] }), p = null
    if (free.length && Math.random() < .7) p = pick(free)
    for (var k = 0; !p && k < 20; k++) {
        var c = randi(5, 13), r = randi(6, 11)
        if (!blocked[key(c, r)] && !taken[key(c, r)]) p = [c, r]
    }
    if (p) goTo(b, p)
    b.wCount++
    b.wTimer = rand(5, 12)
}

function update(dt) {
    now += dt
    bots.forEach(function (b) {
        decide(b, dt)
        var was = b.walking
        b.walking = false
        if (b.path.length) {
            var t = b.path[0], tx = t[0] + .5, ty = t[1] + .5, dx = tx - b.c, dy = ty - b.r, d = Math.hypot(dx, dy), st = SPEED * dt
            if (d <= st) { b.c = tx; b.r = ty; b.path.shift() } else { b.c += dx / d * st; b.r += dy / d * st }
            b.walking = true
        }
        b.seated = !b.walking && atHome(b) && b.seat !== null
        b.z += ((b.seated ? .44 : 0) - b.z) * Math.min(1, dt * 10)
        b.ph += dt
        if (was && !b.walking) arrived(b)
        if (b.mode !== "free") { b.doze = false; b.carry = null }
    })
    updLife(dt)
    updYou(dt)
}

// what the bot's chip says (a key of app.t, or "" for none) and how it looks
function chip(b) {
    if (b.say && now < b.say.until && b.mode !== "ask") return { t: b.say.t, i: b.say.i || 0, c: "say" }
    switch (b.mode) {
    case "work":
        if (b.tool) return { t: "atelier_tool_" + b.tool, c: "work" }
        if (b.source === "routine") return { t: "atelier_src_routine", c: "work" }
        if (b.source === "meet") return { t: "atelier_src_meet", c: "work" }
        if (b.source === "group") return { t: "atelier_src_group", c: "work" }
        return { t: "atelier_working", c: "work" }
    case "ask": return now - b.askSince < ASK_DELAY || calm ? { t: "…", c: "ask" } : { t: "atelier_asking", c: "ask" }
    case "done": return now - b.doneAt < DONE_DELAY ? { t: "atelier_done", c: "done" } : null
    case "offline": return { t: "bots_paused", c: "soft" }
    default: return null
    }
}
// where the bot stands on screen (world units; QML adds the layout), its depth, its little bob
function place(b) {
    var p = iso(b.c, b.r, b.z), bob = b.walking ? Math.abs(Math.sin(b.ph * 11)) * 4 : (b.mode === "free" && !calm ? Math.sin(b.ph * 2) : 0)
    var rot = 0
    if (!calm) {
        if (b.hop && now - b.hop < .5) bob += Math.sin((now - b.hop) / .5 * Math.PI) * 10       // a little jump
        if (b.groove && !b.walking) { rot = Math.sin(now * 6 + b.ph) * 5; bob += Math.abs(Math.sin(now * 6 + b.ph)) * 2.5 }
        if (b.gag && b.gag.k === "spin") rot = (now - b.gag.t0) / b.gag.dur * 360
    }
    return { x: p[0], y: p[1] - bob, gx: iso(b.c, b.r, 0)[0], gy: iso(b.c, b.r, 0)[1], key: b.c + b.r + .01, rot: rot }
}
// what is under a point (world units): a bot, a desk (its owner), the door, the person's desk
function botAt(wx, wy, s) {
    var best = null, bd = 1e9
    bots.forEach(function (b) {
        var p = iso(b.c, b.r, b.z), d = Math.hypot(wx - p[0], (wy - (p[1] - 18)) * .9)
        if (d < 22 + 6 / s && d < bd) { bd = d; best = b }
    })
    return best
}
// the tab a bot's desk opens: its messages first, its routine when the alarm clock rings, else its « screen »: what
// it is doing (the browser for the web, the terminal for a command, the changes for a file written)
function deskTab(b) {
    if (!b) return "chat"
    if (b.unread || b.mode === "ask") return "chat"
    if (b.mode === "work" && b.source === "routine") return "routines"
    return screenTab(b)
}
function screenTab(b) {
    if (b && b.mode === "work") {
        if (b.tool === "web") return "browser"
        if (b.tool === "run") return "terminal"
        if (b.tool === "write") return "changes"
    }
    return "chat"
}
function hit(wx, wy, s) {
    var b = botAt(wx, wy, s)
    if (b) return { kind: "bot", id: b.id }
    if (life()) {
        var cp = catPlace()
        if (Math.hypot(wx - cp.x, wy - (cp.y - 10)) < 18) return { kind: "cat" }
    }
    var t = tileAt(wx, wy)
    if (t && t[0] === 13 && t[1] === 0 && life()) return { kind: "fx" }
    // the door is on the left wall: its tiles, or the wall above them
    var dp = iso(0, 9.5, 1)
    if ((t && t[0] === 0 && (t[1] === 8 || t[1] === 9)) || (Math.abs(wx - dp[0]) < 22 && Math.abs(wy - dp[1]) < 34)) return { kind: "door" }
    // the whiteboard hangs on the back wall (onBack: x along it, z up): the week of the routines
    var wc = wx / (TW / 2), wz = (wc * TH / 2 - wy) / ZH
    if (wc >= 5.9 && wc <= 8.7 && wz >= .9 && wz <= 2 && (!t || t[1] <= 1)) return { kind: "board" }   // not a floor point in front of it (the radio)
    // what stands on a tile is drawn above it: the tile under the point, or one a little lower (as the maquette)
    var offs = [0, 16, 32]
    for (var o = 0; o < offs.length; o++) {
        var tt = tileAt(wx, wy + offs[o])
        if (!tt) continue
        if (tt[0] === 10 && tt[1] === 3) return { kind: "radio" }   // the radio
        var f = tileThing(tt)
        if (f) return f
    }
    return null
}
// hit() only says what is under the point (the hover asks it too); touch() does what a click on it does
function touch(h) {
    if (!h) return h
    if (h.kind === "bot") wake(h.id)
    else if (h.kind === "cat") { var cp = catPlace(); hearts(cp.x, cp.y - 22); if (cat.st === "sleep") { cat.st = "sit"; cat.t = 2 } }
    else if (h.kind === "fx") {
        var m = iso(13.5, .4, 1.1)
        for (var i = 0; i < 7; i++) parts.push({ k: "steam", x: m[0] + rand(-5, 5), y: m[1] - rand(0, 8), vx: rand(-6, 6), vy: -18, life: 1.4, max: 1.4 })
    } else if (h.kind === "radio") { radioOn = !radioOn; h.on = radioOn }
    return h
}
function tileThing(t) {
    for (var i = 0; i < DESKS.length; i++) {
        var d = DESKS[i]
        if (d.c === t[0] && (d.r === t[1] || d.r - 1 === t[1])) {
            for (var id in _seats) if (_seats[id] === i) return { kind: "desk", id: id, tab: deskTab(by(id)) }
            return null
        }
    }
    if (t[1] >= 9 && t[0] >= 11 && t[0] <= 12) return { kind: "you" }
    if (t[0] === 0 && t[1] >= 10) return { kind: "shelf" }                    // the shelf: the folders (Fichiers)
    if (t[1] <= 1 && t[0] >= 6 && t[0] <= 8) return { kind: "board" }        // under the whiteboard: the week too
    return null
}
function ownerOf(seat) { for (var id in _seats) if (_seats[id] === seat) return by(id); return null }


// ---- the room's life: free time, chats, naps, a paper plane, the babyfoot, the radio, Miette the cat, the courier --------
// Only drawn: no model is asked anything, nothing costs. All of it stops in Calme (and with « réduire les animations »).
var parts = [], convos = [], couriers = [], match = null, radioOn = true, nextConf = 0, nextFolder = 0
var TALKS = [2, 3, 3, 3, 2, 2, 3, 2]            // the dialogues (app.t.atelier_talk_1…8, lines split by « | »): their lines
var BF = [[7, 7], [10, 7]]                      // the babyfoot's two sides
function life() { return !calm }
function say(b, t, i, dur) { b.say = { t: t, i: i || 0, until: now + (dur || 2.3) } }

// a free bot arrives somewhere: a coffee, a chat with a bot nearby, a game
function arrived(b) {
    if (b.mode !== "free" || !life()) return
    if (b.goal && b.goal[0] === 13 && b.goal[1] === 1) b.carry = { k: "mug", until: now + 25 }
    var near = bots.filter(function (x) {
        return x !== b && x.mode === "free" && !x.walking && !x.convo && !x.match && !x.doze && Math.hypot(x.c - b.c, x.r - b.r) < 2.6
    })
    if (near.length && Math.random() < .55) { startConvo(b, pick(near)); return }
    if (!match && Math.random() < .2) tryMatch(b)
}
function startConvo(a, m) {
    var n = randi(1, TALKS.length)
    var v = { a: a, b: m, talk: "atelier_talk_" + n, lines: TALKS[n - 1], i: 0, next: now + .4 }
    a.convo = m.convo = v; m.path = []; m.goal = tileOf(m)
    convos.push(v)
}
function updConvos() {
    for (var k = convos.length - 1; k >= 0; k--) {
        var v = convos[k], n = v.lines
        if (!life() || v.a.mode !== "free" || v.b.mode !== "free" || (v.i >= n && now > v.next)) {
            v.a.convo = v.b.convo = null; v.a.wTimer = rand(1, 3); v.b.wTimer = rand(2, 4); convos.splice(k, 1); continue
        }
        if (now >= v.next && v.i < n) { say(v.i % 2 ? v.b : v.a, v.talk, v.i); v.i++; v.next = now + 2.5 }
    }
}
// resting at its desk: a spin on the chair, a paper plane to another bot, then a nap
function restLife(b, dt) {
    b.restT = (b.restT || 0) + dt
    if (!life()) { b.doze = false; b.gag = null; return }
    if (b.gag) { if (now - b.gag.t0 > b.gag.dur) b.gag = null; return }
    if (!b.doze && b.restT > 2 && Math.random() < dt * .12) {
        var others = bots.filter(function (x) { return x !== b && x.mode !== "offline" })
        if (Math.random() < .5 || !others.length) { b.gag = { k: "spin", t0: now, dur: 1.2 }; return }
        var o = pick(others), a = iso(b.c, b.r, 1.3), z = iso(o.c, o.r, 1.4)
        parts.push({ k: "plane", x0: a[0], y0: a[1], x1: z[0], y1: z[1], life: 1.5, max: 1.5, to: o })
        b.gag = { k: "plane", t0: now, dur: 1.5 }
        if (!cat.perch && !cat.path.length && Math.random() < .6) catGo(tileOf(o), { st: "sit", dur: 3 })
        return
    }
    if (b.restT > 6 && !b.doze) b.doze = true
}
function wake(id) {                              // touched: it wakes up, with a hop
    var b = by(id)
    if (!b || !life()) return
    if (b.doze) { b.doze = false; b.restT = 0 }
    b.hop = now
}
// the babyfoot: two free bots, a short game, the score above them
function tryMatch(b) {
    var o = bots.filter(function (x) { return x !== b && x.mode === "free" && !x.path.length && !x.convo && !x.match && !(x.rest > 0) })[0]
    if (!o) return false
    match = { p: [b, o], state: "gather", score: [0, 0], until: 0, next: 0, t0: now }
    b.match = o.match = match
    goTo(b, BF[0]); goTo(o, BF[1])
    return true
}
function endMatch() { if (!match) return; match.p.forEach(function (x) { x.match = null; x.wTimer = rand(1, 3) }); match = null }
function updMatch() {
    var m = match
    if (!m) return
    var a = m.p[0], o = m.p[1], quit = m.p.filter(function (x) { return x.mode !== "free" })[0]
    if (quit || !life()) {
        var other = m.p.filter(function (x) { return x !== quit })[0]
        if (quit && other && life()) say(other, "atelier_bf_quit", randi(0, 1), 2.4)
        endMatch(); return
    }
    if (m.state === "gather") {
        if (now - m.t0 > 20) { endMatch(); return }
        if (atTile(a, BF[0]) && atTile(o, BF[1])) { m.state = "play"; m.until = now + 14; m.next = now + 2 }
        return
    }
    if (now >= m.next && now < m.until) {
        var sd = Math.random() < .5 ? 0 : 1
        m.score[sd]++; m.next = now + rand(1.8, 3.2)
        a.say = o.say = { t: m.score[0] + " – " + m.score[1], i: 0, until: now + 1.6 }
        m.p[sd].hop = now
    }
    if (now >= m.until) {
        var w = m.score[0] === m.score[1] ? null : m.score[0] > m.score[1] ? a : o
        if (w) { var l = w === a ? o : a; say(w, "atelier_bf_win", 0, 2.2); w.hop = now; say(l, "atelier_bf_rematch", 0, 2.2) }
        else { say(a, "atelier_bf_draw", 0, 2); say(o, "atelier_bf_draw", 0, 2) }
        endMatch()
    }
}
// a new message: a courier walks it from the door to the bot's desk, and back
function sendCourier(b) {
    if (!life() || b.seat === null) return
    var d = SEATS[b.seat].desk, p = findPath(DOOR, [d.c, d.r + 1])
    if (!p) return
    couriers.push({ c: DOOR[0] + .5, r: DOOR[1] + .5, z: 0, path: p, to: b, phase: "go", ph: 0, walking: true })
}
function updCouriers(dt) {
    for (var i = couriers.length - 1; i >= 0; i--) {
        var cu = couriers[i]
        cu.ph += dt; cu.walking = false
        if (!life()) { couriers.splice(i, 1); continue }
        if (cu.path.length) {
            var t = cu.path[0], tx = t[0] + .5, ty = t[1] + .5, dx = tx - cu.c, dy = ty - cu.r, d = Math.hypot(dx, dy), st = 2.6 * dt
            if (d <= st) { cu.c = tx; cu.r = ty; cu.path.shift() } else { cu.c += dx / d * st; cu.r += dy / d * st }
            cu.walking = true; continue
        }
        if (cu.phase === "go") { cu.phase = "back"; cu.to.hop = now; cu.path = findPath(tileOf(cu), DOOR) || [] }
        else couriers.splice(i, 1)
    }
}
function courierPlace(cu) {
    var p = iso(cu.c, cu.r, 0), bob = cu.walking ? Math.abs(Math.sin(cu.ph * 11)) * 4 : 0
    return { x: p[0], y: p[1] - bob, gx: p[0], gy: p[1], key: cu.c + cu.r + .01, rot: 0 }
}

// Miette, the office cat: she sleeps in the sun, comes to see you, sits on a working bot's desk, naps by a dozing one
var cat = { c: 11.5, r: 3.5, path: [], st: "sleep", t: 12, ph: 0, look: [1, 0], perch: null, pending: null, walking: false }
function catGo(t, pending) { cat.st = "walk"; cat.path = findPath(tileOf(cat), t) || []; cat.pending = pending; cat.t = 0 }
function updCat(dt) {
    if (!life()) return
    cat.ph += dt; cat.walking = false
    if (cat.path.length) {
        var t = cat.path[0], tx = t[0] + .5, ty = t[1] + .5, dx = tx - cat.c, dy = ty - cat.r, d = Math.hypot(dx, dy), st = 1.2 * dt
        if (d <= st) { cat.c = tx; cat.r = ty; cat.path.shift() } else { cat.c += dx / d * st; cat.r += dy / d * st }
        if (d > 0) cat.look = [dx / d, dy / d]
        cat.walking = true; return
    }
    cat.t -= dt
    if (cat.perch && cat.perchBot && (cat.napOn ? !cat.perchBot.doze : cat.perchBot.mode !== "work") && cat.t > 1.5) cat.t = 1.5
    if (cat.t > 0) return
    if (cat.perch) { cat.perch = null; cat.perchBot = null }
    if (cat.pending) {
        var pd = cat.pending
        cat.pending = null; cat.st = pd.st; cat.t = pd.dur || 3
        if (pd.desk) {
            cat.perch = pd.desk; cat.perchBot = pd.bot; cat.napOn = !!pd.nap
            if (!pd.nap && !pd.desk.mugDown && Math.random() < .4) { pd.desk.mugDown = now; say(pd.bot, "atelier_mug", 0, 2.4) }
        }
        return
    }
    var workers = bots.filter(function (b) { return b.mode === "work" && b.group === null && b.seated })
    var dozers = bots.filter(function (b) { return b.doze && b.seated }), r = Math.random(), p = null, dk
    if (r < .15 && dozers.length) { var b1 = pick(dozers); dk = SEATS[b1.seat].desk; p = { t: [dk.c, dk.r + 1], st: "sleep", dur: rand(10, 16), desk: dk, bot: b1, nap: true } }
    else if (r < .3 && workers.length) { var b2 = pick(workers); dk = SEATS[b2.seat].desk; p = { t: [dk.c, dk.r + 1], st: "perch", dur: rand(8, 13), desk: dk, bot: b2 } }
    else if (r < .55) p = { t: [pick([11, 12]), 3], st: "sleep", dur: rand(14, 24) }
    else if (r < .68) p = { t: [10, 11], st: "visit", dur: rand(5, 8) }
    else for (var k = 0; k < 20 && !p; k++) { var c = randi(5, 13), rr = randi(6, 11); if (!blocked[key(c, rr)]) p = { t: [c, rr], st: "sit", dur: rand(3, 6) } }
    if (!p) { cat.t = 2; return }
    catGo(p.t, p)
}
function catPlace() {
    var p = cat.perch ? iso(cat.perch.c + .62, cat.perch.r + .5, .5) : iso(cat.c, cat.r, 0)
    return { x: p[0], y: p[1], key: cat.perch ? cat.perch.c + cat.perch.r + 1.02 : cat.c + cat.r, st: cat.st, walking: cat.walking }
}
// Miette on her own little canvas (QML stacks it by depth): 64 × 48 world units, her feet at (32, 40)
function drawCat(ctx, s) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0); X.clearRect(0, 0, 4096, 4096)
    setT(s * 1.45, 0, 0, s * 1.45, 32 * s, 40 * s)
    var x = 0, y = 0, col = P.pumpkin, ear = mix(P.pumpkin, -.25)
    ell(x, y + 1, 10, 3.5, T.shade)
    if (cat.st === "sleep") {
        ell(x, y - 5, 11, 6.5, col); ell(x + 7, y - 7, 5, 4.5, col)
        ;[-5, -1, 3].forEach(function (k) { X.strokeStyle = ear; X.lineWidth = 1.2; X.beginPath(); X.moveTo(x + k, y - 11); X.lineTo(x + k + 1, y - 6); X.stroke() })
        X.strokeStyle = col; X.lineWidth = 3.5; X.beginPath(); X.arc(x, y - 4, 11, .3, 1.9); X.stroke()
        return
    }
    var dir = (cat.look[0] - cat.look[1]) >= 0 ? 1 : -1, bb = cat.walking ? Math.abs(Math.sin(cat.ph * 12)) * 1.5 : 0
    X.strokeStyle = col; X.lineWidth = 2.5; X.beginPath(); X.moveTo(x - dir * 8, y - 7 - bb)
    X.quadraticCurveTo(x - dir * 17, y - 11 - bb + Math.sin(cat.ph * 3) * 3, x - dir * 13, y - 21 - bb); X.stroke()
    ell(x, y - 6 - bb, 9.5, 5.5, col)
    var hx = x + dir * 8, hy = y - 13 - bb
    ell(hx, hy, 5.5, 5, col)
    ;[-1, 1].forEach(function (sg) { X.beginPath(); X.moveTo(hx + sg * 4.5, hy - 2); X.lineTo(hx + sg * 3.5, hy - 8); X.lineTo(hx + sg * .5, hy - 4); X.closePath(); X.fillStyle = ear; X.fill() })
    ell(hx + dir - 2, hy - .5, 1.1, 1.4, P.ink); ell(hx + dir + 2, hy - .5, 1.1, 1.4, P.ink)
    ;[-4, 0, 4].forEach(function (k) { X.strokeStyle = ear; X.lineWidth = 1.2; X.beginPath(); X.moveTo(x + k - 2, y - 10 - bb); X.lineTo(x + k, y - 5 - bb); X.stroke() })
}

// the particles: confetti, steam, hearts, music notes, a paper plane, folders between a group's bots
function burst(x, y, n) {
    var cols = [P.klein, P.safran, P.vertdegris, P.vermillon, P.prune, P.lavender]
    for (var i = 0; i < n; i++) parts.push({ k: "conf", x: x, y: y, vx: rand(-70, 70), vy: rand(-150, -50), g: 260, life: 1.5, max: 1.5, col: pick(cols), rot: rand(0, 6) })
}
function hearts(x, y) { for (var i = 0; i < 5; i++) parts.push({ k: "heart", x: x + rand(-8, 8), y: y, vx: rand(-10, 10), vy: rand(-40, -25), life: 1.3, max: 1.3 }) }
function updLife(dt) {
    if (!life()) {
        parts = []; couriers = []; endMatch()
        convos.forEach(function (v) { v.a.convo = v.b.convo = null }); convos = []
        bots.forEach(function (b) { b.doze = false; b.gag = null; b.groove = false; b.carry = null })
        return
    }
    updCat(dt); updCouriers(dt); updMatch(); updConvos()
    for (var i = parts.length - 1; i >= 0; i--) {
        var p = parts[i]
        p.life -= dt
        if (p.life <= 0) {
            if (p.k === "plane" && p.to) { var o = p.to; say(o, o.mode === "work" ? "atelier_plane_work" : "atelier_plane_free", randi(0, o.mode === "work" ? 1 : 2), 2); o.hop = now }
            parts.splice(i, 1); continue
        }
        if (p.k !== "plane" && p.k !== "folder") { p.vy += (p.g || 0) * dt; p.x += p.vx * dt; p.y += p.vy * dt }
    }
    if ((radioOn || EVENT === "music") && Math.random() < dt * 1.4) {
        var r = iso(10.5, 3.5, .9)
        parts.push({ k: "note", x: r[0] + rand(-4, 4), y: r[1], vx: rand(-10, 10), vy: -24, life: 1.8, max: 1.8, col: pick([P.klein, P.vermillon, P.vertdegris, P.ochre]) })
    }
    bots.forEach(function (b) {
        b.groove = b.mode === "free" && !b.walking && !b.doze && !b.convo && !b.match && (EVENT === "music" || (radioOn && Math.hypot(b.c - 10.5, b.r - 3.5) < 5))
        if (b.carry && now > b.carry.until) b.carry = null
        if (b.carry && Math.random() < .04) { var m = iso(b.c, b.r, b.z + .7); parts.push({ k: "steam", x: m[0] + 16, y: m[1] - 7, vx: rand(-4, 4), vy: -14, life: 1.1, max: 1.1 }) }
    })
    var g = bots.filter(function (b) { return b.group !== null && b.mode === "work" && !b.path.length })
    if (g.length >= 2 && now >= nextFolder) {
        nextFolder = now + rand(3.5, 6)
        var a = pick(g), z = pick(g.filter(function (x) { return x !== a })), a0 = iso(a.c, a.r, 1.1), z0 = iso(z.c, z.r, 1.1)
        parts.push({ k: "folder", x0: a0[0], y0: a0[1], x1: z0[0], y1: z0[1], life: 1.1, max: 1.1 })
    }
    var party = EVENT === "newyear" || EVENT === "carnival" ? bots : bots.filter(birthday)
    if (party.length && now >= nextConf) { nextConf = now + rand(5, 9); var pb = pick(party), q = iso(pb.c, pb.r, pb.z); burst(q[0], q[1] - 40, 18) }
    DESKS.forEach(function (d) { if (d.mugDown && now - d.mugDown > 40) d.mugDown = null })
}
function busyFx() { return life() && (parts.length > 0 || bots.some(function (b) { return b.doze || b.carry })) }
function heart(x, y, sz, col) {
    X.fillStyle = col; X.beginPath(); X.moveTo(x, y + sz * .9)
    X.bezierCurveTo(x - sz * 1.6, y - sz * .2, x - sz * .6, y - sz * 1.4, x, y - sz * .4)
    X.bezierCurveTo(x + sz * .6, y - sz * 1.4, x + sz * 1.6, y - sz * .2, x, y + sz * .9); X.fill()
}
// over the room (under the labels): the particles, the « z » of a nap, a mug in hand
function drawFx(ctx, w, h, s, ox, oy) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0); X.clearRect(0, 0, w, h)
    if (!life()) return
    setT(s, 0, 0, s, ox, oy)
    bots.forEach(function (b) {
        var p = iso(b.c, b.r, b.z)
        if (b.doze) {
            var k = (now * .6 + b.ph) % 1
            X.globalAlpha = 1 - k; X.fillStyle = T.muted || P.slate; X.font = "600 11px 'Schibsted Grotesk'"; X.textAlign = "left"
            X.fillText("z", p[0] + 12 + k * 5, p[1] - 36 - k * 12); X.globalAlpha = 1
        }
        if (b.carry) {
            var mx = p[0] + 13, my = p[1] - 18
            X.fillStyle = P.white; X.fillRect(mx, my - 4, 7, 8); X.strokeStyle = P.white; X.lineWidth = 1.6
            X.beginPath(); X.arc(mx + 7.5, my, 2.4, -1.4, 1.4); X.stroke(); X.fillStyle = P.walnut; X.fillRect(mx + .5, my - 4, 6, 1.6)
        }
    })
    parts.forEach(function (p) {
        X.globalAlpha = Math.min(1, p.life / p.max * 1.6)
        if (p.k === "conf") { X.save(); X.translate(p.x, p.y); X.rotate(p.rot + p.life * 9); X.fillStyle = p.col; X.fillRect(-3, -1.5, 6, 3); X.restore() }
        else if (p.k === "steam") { var a = p.max - p.life; X.globalAlpha *= NIGHT ? .35 : .75; ell(p.x, p.y, 2.5 + a * 4, 2.5 + a * 4, P.white) }
        else if (p.k === "heart") heart(p.x, p.y, 5, P.vermillon)
        else if (p.k === "plane") {
            var t = 1 - p.life / p.max, x = p.x0 + (p.x1 - p.x0) * t, y = p.y0 + (p.y1 - p.y0) * t - Math.sin(t * Math.PI) * 60
            X.save(); X.translate(x, y); X.rotate(Math.atan2(p.y1 - p.y0 - Math.cos(t * Math.PI) * 190, p.x1 - p.x0))
            X.beginPath(); X.moveTo(9, 0); X.lineTo(-7, -5); X.lineTo(-4, 0); X.lineTo(-7, 5); X.closePath()
            X.fillStyle = P.white; X.fill(); X.strokeStyle = P.offline; X.lineWidth = 1; X.stroke(); X.restore()
        } else if (p.k === "folder") {
            var f = 1 - p.life / p.max, fx = p.x0 + (p.x1 - p.x0) * f, fy = p.y0 + (p.y1 - p.y0) * f - Math.sin(f * Math.PI) * 40
            X.fillStyle = P.ochre; X.fillRect(fx - 7, fy - 7, 6, 3); X.fillStyle = P.safran; X.fillRect(fx - 7, fy - 5, 14, 10); X.fillStyle = P.white; X.fillRect(fx - 4, fy - 3, 8, 1.5)
        } else if (p.k === "note") {
            X.fillStyle = p.col; X.font = "bold 15px 'Schibsted Grotesk'"; X.textAlign = "center"; X.fillText(p.col === P.vermillon ? "♫" : "♪", p.x, p.y)
        }
        X.globalAlpha = 1
    })
}


// ---- you, at your desk: a person who stands for you, with small mimics; a bubble when you write to a bot ----------------
// Drawn only, as the bots' life: nothing is asked of a model, what you wrote is shown a moment, never kept.
var you = { pose: "sit", t: 0, next: rand(5, 10), blink: rand(2, 4), blinkT: 0, look: 0, lookTo: 0, mood: "smile", moodT: 0,
            say: null, seen: {} }
function youSay(id, text) {
    var b = by(id), t = String(text || "").replace(/\s+/g, " ").trim()
    if (!t) return
    if (t.length > 70) t = t.slice(0, 68).replace(/\s+\S*$/, "") + "…"           // a long message: its start only
    you.say = { name: (b && b.title) || "", text: t, until: now + Math.min(7, 3 + t.length / 25) }
    you.pose = "type"; you.t = 0; you.mood = "smile"; you.moodT = 0
    if (b) you.lookTo = b.c - b.r > YOU[0] - YOU[1] ? 1 : -1
}
function youBubble() { return you.say && now < you.say.until ? you.say : null }
function youPlace() {
    var p = iso(YOU[0], YOU[1], 0)
    return { x: p[0], y: p[1], key: YOU[0] + YOU[1] + .05, pose: you.pose }   // in front of your desk (drawn over it)
}
function updYou(dt) {
    if (calm) { you.pose = "sit"; you.look = 0; you.lookTo = 0; you.blinkT = 0; return }
    you.t += dt
    you.blink -= dt
    if (you.blink <= 0) { you.blinkT = .14; you.blink = rand(2.5, 5.5) }
    if (you.blinkT > 0) you.blinkT -= dt
    you.moodT += dt
    you.look += (you.lookTo - you.look) * Math.min(1, dt * 6)
    // a bot comes to your desk: you sit up, look at it, a little wave
    var asking = bots.filter(function (b) { return b.mode === "ask" && !b.walking && FRONT.some(function (f) { return atTile(b, f) }) })[0]
    if (asking) {
        if (you.pose === "feet" || you.pose === "stretch" || you.pose === "sip") { you.pose = "sit"; you.t = 0 }
        if (you.asked !== asking.id) { you.asked = asking.id; you.pose = "wave"; you.t = 0; you.mood = "o"; you.moodT = 0 }
        you.lookTo = asking.c - asking.r > YOU[0] - YOU[1] ? 1 : -1
    } else you.asked = null
    if (you.mood === "o" && you.moodT > 1.2) you.mood = "smile"
    if (you.pose === "wave" && you.t > 1.6) { you.pose = "sit"; you.t = 0 }
    if (you.pose === "type" && you.t > 1.8) { you.pose = "sit"; you.t = 0 }
    if ((you.pose === "sip" && you.t > 3) || (you.pose === "stretch" && you.t > 2.2)) { you.pose = "sit"; you.t = 0 }
    if (you.pose === "feet" && you.t > you.dur) { you.pose = "sit"; you.t = 0; you.next = rand(8, 16) }
    if (you.pose !== "sit" || asking) return
    you.next -= dt
    if (you.next > 0) return
    you.next = rand(6, 14)
    var r = Math.random()
    if (r < .22) { you.pose = "feet"; you.t = 0; you.dur = rand(9, 16); you.mood = "smile" }         // feet up, crossed, on the desk
    else if (r < .42) { you.pose = "sip"; you.t = 0 }
    else if (r < .55) { you.pose = "stretch"; you.t = 0; you.mood = "o"; you.moodT = .6 }
    else if (r < .8) you.lookTo = pick([-1, -.5, 0, .5, 1])
    else { you.mood = pick(["smile", "flat", "smile"]); you.moodT = 0 }
}
// you, in blocks as the room is: at your desk, facing the room (seen from behind, three-quarter: your back, your right side
// with an eye, a cheek, a smile); drawn over the desk, your forearms on the keys, your feet on it now and then.
// 120 × 120 world units, your chair's foot at (60, 104)
function drawYou(ctx, s) {
    X = ctx
    setT(1, 0, 0, 1, 0, 0); X.clearRect(0, 0, 4096, 4096)
    var a = iso(YOU[0], YOU[1], 0)
    setT(s, 0, 0, s, (60 - a[0]) * s, (104 - a[1]) * s)
    var pose = you.pose, t = you.t, feet = pose === "feet"
    var cx = YOU[0], cy = YOU[1] + (feet ? .22 : 0)                     // feet up: the chair rolled back, tilted, you half lying
    // a block leaning back (its top moved toward you by `shift`), and a beam from one point to another (a leg)
    function lean(c, w, r0, d, z0, z1, shift, col) {
        poly([iso(c, r0 + d, z0), iso(c + w, r0 + d, z0), iso(c + w, r0 + d + shift, z1), iso(c, r0 + d + shift, z1)], mix(col, -.07))
        poly([iso(c + w, r0, z0), iso(c + w, r0 + d, z0), iso(c + w, r0 + d + shift, z1), iso(c + w, r0 + shift, z1)], mix(col, -.17))
        poly([iso(c, r0 + shift, z1), iso(c + w, r0 + shift, z1), iso(c + w, r0 + d + shift, z1), iso(c, r0 + d + shift, z1)], col)
    }
    function beam(c, w, rA, zA, rB, zB, h, col) {
        poly([iso(c + w, rA, zA), iso(c + w, rB, zB), iso(c + w, rB, zB + h), iso(c + w, rA, zA + h)], mix(col, -.17))
        poly([iso(c, rA, zA + h), iso(c + w, rA, zA + h), iso(c + w, rB, zB + h), iso(c, rB, zB + h)], col)
        poly([iso(c, rA, zA), iso(c + w, rA, zA), iso(c + w, rA, zA + h), iso(c, rA, zA + h)], mix(col, -.07))
    }
    var shirt = NIGHT ? P.lavender : P.klein, sleeve = mix(shirt, -.12), skin = P.youSkin, hair = P.youHair
    var chair = NIGHT ? P.prusseNight : P.offline
    var bob = pose === "type" ? Math.abs(Math.sin(t * 20)) * .035 : 0
    var lift = pose === "stretch" ? Math.min(1, t * 2) * (t < 1.8 ? 1 : Math.max(0, (2.2 - t) / .4)) : 0
    var sip = pose === "sip" ? Math.min(1, t * 2.5) * (t < 2.4 ? 1 : Math.max(0, (3 - t) / .6)) : 0
    var keyR = 9.5                                                       // the laptop's keys, across the desk
    // the farthest first: the chair's post and seat, your forearms on the keys, your legs on the desk
    box(cx - .03, cy - .03, .06, .06, .38, 0, mix(chair, -.3))
    box(cx - .23, cy - .21, .46, .42, .06, .38, mix(chair, -.12))
    if (!feet && pose !== "stretch") {
        ;[[cx - .2, 0], pose === "wave" || pose === "sip" ? null : [cx + .11, 1]].forEach(function (h) {
            if (!h) return
            var z = .63 + (h[1] ? bob : .035 - bob)
            box(h[0], keyR, .08, cy - .08 - keyR, .07, z, sleeve)
            box(h[0] - .005, keyR - .08, .09, .09, .06, z, skin)
        })
    }
    if (feet) {                                                          // the legs, stretched out to the desk, crossed there
        box(cx - .17, 9.22, .12, .1, .16, .62, P.youShoe); box(cx - .06, 9.3, .12, .1, .16, .73, P.youShoe)
        beam(cx - .17, .12, cy - .12, .44, 9.32, .62, .1, P.youPants)
        beam(cx - .06, .12, cy - .12, .48, 9.4, .73, .1, mix(P.youPants, .06))
    }
    // the arms at your sides: down toward the desk, or up (a stretch, a wave, the mug, your hands behind your head)
    function sideArm(side) {
        var c0 = side < 0 ? cx - .27 : cx + .19
        var up = pose === "stretch" || feet || (side > 0 && (pose === "wave" || pose === "sip"))
        if (!up) { box(c0, cy - .08, .08, .14, .3, .58, sleeve); return }
        if (feet) { lean(c0, .08, cy + .02, .1, .6, 1.08, .3, sleeve); return }               // up along the head, hands behind it
        var top = feet ? 1.2 : pose === "stretch" ? .95 + lift * .5 : pose === "wave" ? 1.22 : .9 + sip * .2
        box(c0, cy - .05, .08, .1, top - .6, .6, sleeve)
        if (pose === "wave" && side > 0) box(c0 + Math.sin(t * 12) * .05, cy - .05, .09, .09, .08, top, skin)
        else if (!feet) box(c0, cy - .05, .09, .09, .08, top, skin)
    }
    sideArm(-1)
    if (feet) lean(cx - .19, .38, cy - .12, .24, .5, .86, .3, shirt)                       // the torso, half lying
    else {
        box(cx - .19, cy - .12, .38, .24, .44, .5, shirt)                                  // the torso (your back)
        line(iso(cx, cy + .12, .9), iso(cx, cy + .12, .55), mix(shirt, -.15), 1)           // the back's seam
    }
    sideArm(1)
    if (pose === "sip") box(cx + .2, cy - .22, .1, .1, .13, .95 + sip * .18, P.white)     // the mug, up to your mouth
    // the head: a block; your face is on the far side (toward the room), your right side shows an eye, a cheek, a smile
    var hr = cy + (feet ? .32 : 0), h0 = feet ? .86 : 1.0, hw = .36, hd = .32, hh = .34, c0 = cx - hw / 2, r0 = hr - hd / 2, cs = c0 + hw
    box(cx - .04, hr - .04, .08, .08, .06, h0 - .06, P.youSkinShade)                          // the neck
    box(c0, r0, hw, hd, hh, h0, skin)
    box(c0 - .01, r0 + hd - .03, hw + .02, .05, hh - .03, h0 + .03, hair)                    // the back of your head
    box(c0 - .01, r0 - .02, hw + .02, hd + .03, .07, h0 + hh, hair)                           // the top
    function sp(r, z) { return iso(cs + .005, r, z) }                                          // a point on your right side
    poly([sp(r0 + hd * .62, h0 + hh), sp(r0 + hd, h0 + hh), sp(r0 + hd, h0 + .08), sp(r0 + hd * .74, h0 + .16)], hair)
    var ear = sp(r0 + hd * .52, h0 + .15); ell(ear[0], ear[1], 1.6, 2.2, P.youSkinShade)
    var lk = you.look * .025, e = sp(r0 + .08 - lk, h0 + .19)
    if (you.blinkT > 0 || feet && Math.sin(t * .9) > .6) line([e[0] - 1.6, e[1] + .8], [e[0] + 1.6, e[1] - .8], P.ink, 1.2)
    else { ell(e[0], e[1], 1.3, 1.8, P.ink); disc(e[0] + .4, e[1] - .6, .45, P.white) }
    var ck = sp(r0 + .14, h0 + .1); ell(ck[0], ck[1], 1.7, 1.1, rgba(P.youCheek, .6))
    var m1 = sp(r0 + .02, h0 + .085), m2 = sp(r0 + .07, h0 + .06)
    X.strokeStyle = P.ink; X.lineWidth = 1.2; X.lineCap = "round"
    if (you.mood === "o") ell(m1[0] + 1, m1[1], 1, 1.4, P.ink)
    else if (you.mood === "flat") line(m1, sp(r0 + .07, h0 + .085), P.ink, 1.2)
    else { X.beginPath(); X.moveTo(m1[0], m1[1]); X.quadraticCurveTo((m1[0] + m2[0]) / 2, m2[1] + 1.2, m2[0] + 1, m2[1] - 1); X.stroke() }
    // the chair's back, in front of your lower back
    if (feet) lean(cx - .24, .48, cy + .2, .08, .42, .9, .34, chair)                       // tilted back
    else box(cx - .24, cy + .2, .48, .08, .38, .42, chair)
    if (feet) {                                                          // hands behind your head: the elbows out
        box(c0 - .1, r0 + hd - .06, .12, .08, .08, h0 + .16, sleeve); box(cs - .02, r0 + hd - .06, .12, .08, .08, h0 + .16, sleeve)
    }
}
