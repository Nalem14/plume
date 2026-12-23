// The shared highlighter: anyone in the call draws over a shared screen, everyone sees it (web, guests, Plume).
// A colour per person, their name by the stroke; a stroke fades once it is let go, and comes back whole when it is
// taken up again at the same place. Nothing is kept: neither in what is shared, nor on the server.
// The points are fractions of the picture itself (not of the tile, whose black bands differ from one window to the
// next), so a stroke stays on what it shows at any size; it does not follow what scrolls under it.
//   {type: 'orneos-ink', screen: session that shares, id: stroke, c: colour, name, start: a new line of this stroke,
//    p: [x, y, x, y…] in 1/10000, end: the pen is up}
'use strict'

const INK_COLORS = ['#FFE93B', '#4DFF88', '#FF6BD6', '#45D9FF', '#FFA13D', '#C08BFF', '#FF6B6B', '#C8FF3D']
const INK_HOLD = 1200            // ms at full strength once let go
const INK_FADE = 2600            // ms to disappear
const INK_LOST = 6000            // a pen we hear nothing from (its owner left, a cut) is up
const INK_SEND = 60              // ms between two messages while drawing
const INK_MAX = 4000             // points of one stroke, and strokes of one call are bounded by their fading

class Ink {
    constructor(call) {
        this.call = call
        this.on = false
        this.strokes = new Map()       // `${session}|${id}` -> {session, screen, c, name, lines: [[{x, y}…]…], down, at}
        this.color = -1                // ours: chosen at the first stroke, one nobody uses yet
        this.used = new Map()          // session -> colour
        this.count = 0
        this.pen = null                // the stroke under our pen: {stroke, tile, out, sentAt, pointer}
        this.move = (e) => this.onMove(e)
        this.up = (e) => this.onUp(e)
    }

    own() { return this.call.signaling ? this.call.signaling.sessionId : '' }

    set(on) {
        this.on = !!on
        if (!this.on) this.lift()
        this.call.view.root.classList.toggle('inking', this.on)
        this.call.render()
    }

    // ---- the tiles -------------------------------------------------------------------------------------------
    // every shared screen has its sheet over the picture; it takes the pointer only while the highlighter is on
    attach(tile, item) {
        let sheet = tile.querySelector('canvas.ink')
        if (!sheet) {
            sheet = document.createElement('canvas')
            sheet.className = 'ink'
            sheet.addEventListener('pointerdown', (e) => this.onDown(e, tile))
            sheet.addEventListener('dblclick', (e) => e.stopPropagation())     // two quick strokes do not pin the tile
            tile.appendChild(sheet)
        }
        tile.inkScreen = item.session
    }

    // where the picture is in the tile: object-fit: contain leaves bands around it
    static box(tile) {
        const video = tile.querySelector('video')
        const w = tile.clientWidth, h = tile.clientHeight
        const vw = video.videoWidth || 16, vh = video.videoHeight || 9
        const k = Math.min(w / vw, h / vh)
        return { x: (w - vw * k) / 2, y: (h - vh * k) / 2, w: vw * k, h: vh * k }
    }

    point(e, tile) {
        const r = tile.getBoundingClientRect(), b = Ink.box(tile)
        const clamp = (v) => Math.max(0, Math.min(1, v))
        return { x: clamp((e.clientX - r.left - b.x) / b.w), y: clamp((e.clientY - r.top - b.y) / b.h) }
    }

    // ---- our pen ---------------------------------------------------------------------------------------------
    onDown(e, tile) {
        if (!this.on || !this.call.inCall || (e.pointerType === 'mouse' && e.button !== 0) || this.pen) return
        e.preventDefault()
        e.stopPropagation()
        const p = this.point(e, tile), box = Ink.box(tile)
        if (this.color < 0) this.color = this.pickColor()
        let stroke = this.resumed(p, tile.inkScreen, box)
        if (!stroke) {
            const id = ++this.count
            stroke = { id, session: this.own(), screen: tile.inkScreen, c: this.color, name: '', lines: [], points: 0 }
            this.strokes.set(stroke.session + '|' + id, stroke)
        }
        stroke.lines.push([p])
        stroke.points++
        stroke.down = true
        stroke.at = performance.now()
        this.pen = { stroke, tile, out: [p], start: true, pointer: e.pointerId, sentAt: 0 }
        // on the window: the tile may be laid out again (someone joins) while the pen is down
        window.addEventListener('pointermove', this.move)
        window.addEventListener('pointerup', this.up)
        window.addEventListener('pointercancel', this.up)
        this.pen.timer = setInterval(() => this.flush(false), INK_SEND)
        this.flush(false)
        this.draw()
    }

    onMove(e) {
        const pen = this.pen
        if (!pen || e.pointerId !== pen.pointer) return
        const line = pen.stroke.lines[pen.stroke.lines.length - 1]
        const steps = e.getCoalescedEvents ? e.getCoalescedEvents() : []
        ;(steps.length ? steps : [e]).forEach((s) => {
            const p = this.point(s, pen.tile), last = line[line.length - 1]
            if (Math.abs(p.x - last.x) + Math.abs(p.y - last.y) < 0.0015 || pen.stroke.points >= INK_MAX) return
            line.push(p)
            pen.out.push(p)
            pen.stroke.points++
        })
        pen.stroke.at = performance.now()
    }

    onUp(e) {
        if (this.pen && e.pointerId === this.pen.pointer) this.lift()
    }

    lift() {
        const pen = this.pen
        if (!pen) return
        window.removeEventListener('pointermove', this.move)
        window.removeEventListener('pointerup', this.up)
        window.removeEventListener('pointercancel', this.up)
        clearInterval(pen.timer)
        pen.stroke.down = false
        pen.stroke.at = performance.now()
        this.flush(true)
        this.pen = null
        this.draw()
    }

    flush(end) {
        const pen = this.pen
        if (!pen) return
        const now = performance.now()
        // a pen held still says it is still down, every two seconds
        if (!pen.out.length && !end && now - pen.sentAt < 2000) return
        const p = []
        pen.out.forEach((q) => p.push(Math.round(q.x * 10000), Math.round(q.y * 10000)))
        const s = pen.stroke
        const msg = { type: 'orneos-ink', screen: s.screen, id: s.id, c: s.c, name: this.call.nick, p }
        if (pen.start) msg.start = true
        if (end) msg.end = true
        pen.out = []
        pen.start = false
        pen.sentAt = now
        s.at = now                     // held still: still down for us too
        // to the room, once, not to each one: a stroke is many messages
        if (this.call.signaling && this.call.signaling.connected) this.call.signaling.sendToRoom(msg)
    }

    // the pen comes back on one of our strokes that is fading: the same stroke goes on, whole again
    resumed(p, screen, box) {
        const near = Math.max(18, box.w * 0.025)
        let found = null
        this.strokes.forEach((s) => {
            if (s.session !== this.own() || s.screen !== screen || s.points >= INK_MAX) return
            if (s.lines.some((l) => l.some((q) => Math.hypot((q.x - p.x) * box.w, (q.y - p.y) * box.h) <= near))) found = s
        })
        return found
    }

    pickColor() {
        const taken = new Set(this.used.values())
        const own = this.own()
        let first = 0
        for (let i = 0; i < own.length; i++) first = (first * 31 + own.charCodeAt(i)) % INK_COLORS.length
        for (let i = 0; i < INK_COLORS.length; i++) {
            const c = (first + i) % INK_COLORS.length
            if (!taken.has(c)) return c
        }
        return first
    }

    // ---- the others' -----------------------------------------------------------------------------------------
    receive(from, m) {
        const user = this.call.users.get(from)
        if (!user || !user.inCall || !Array.isArray(m.p) || m.p.length > 2 * INK_MAX) return
        const id = Number(m.id), c = Number(m.c)
        if (!Number.isInteger(id) || !Number.isInteger(c) || !INK_COLORS[c]) return
        const key = from + '|' + id
        let s = this.strokes.get(key)
        if (!s) {
            if (!m.p.length) return
            this.prune(performance.now())      // a hidden window draws no frame: what has faded goes here
            s = { id, session: from, screen: String(m.screen || ''), c, lines: [], points: 0 }
            this.strokes.set(key, s)
        }
        this.used.set(from, c)
        s.name = this.call.nameOf(from) || String(m.name || '').slice(0, 60) || Grid.text('guest')
        if (m.start || !s.lines.length) s.lines.push([])
        const line = s.lines[s.lines.length - 1]
        for (let i = 0; i + 1 < m.p.length && s.points < INK_MAX; i += 2) {
            const x = Number(m.p[i]) / 10000, y = Number(m.p[i + 1]) / 10000
            if (!(x >= 0 && x <= 1 && y >= 0 && y <= 1)) continue
            line.push({ x, y })
            s.points++
        }
        s.down = !m.end
        s.at = performance.now()
        this.draw()
    }

    forget(session) {
        this.used.delete(session)
        this.strokes.forEach((s, key) => { if (s.session === session) this.strokes.delete(key) })
        this.forgetScreen(session)
    }

    forgetScreen(session) {
        if (this.pen && this.pen.stroke.screen === session) this.lift()
        this.strokes.forEach((s, key) => { if (s.screen === session) this.strokes.delete(key) })
        this.draw()
    }

    clear() {
        this.lift()
        this.strokes.clear()
        this.on = false
        this.call.view.root.classList.remove('inking')
        cancelAnimationFrame(this.frame)
        this.frame = 0
    }

    // ---- drawing ---------------------------------------------------------------------------------------------
    // 1 while drawn and just after, then down to 0
    static strength(s, now) {
        const idle = now - s.at
        if (s.down) return idle < INK_LOST ? 1 : Ink.fade(idle - INK_LOST)
        return Ink.fade(idle - INK_HOLD)
    }
    static fade(ms) { return ms <= 0 ? 1 : Math.max(0, 1 - ms / INK_FADE) }

    prune(now) {
        this.strokes.forEach((s, key) => { if (Ink.strength(s, now) <= 0) this.strokes.delete(key) })
    }

    draw() {
        if (this.frame) return
        this.frame = requestAnimationFrame(() => {
            this.frame = 0
            const now = performance.now()
            this.prune(now)
            this.call.view.tiles.forEach((tile) => { if (tile.inkScreen !== undefined) this.paint(tile, now) })
            if (this.strokes.size) this.draw()
        })
    }

    paint(tile, now) {
        const sheet = tile.querySelector('canvas.ink')
        if (!sheet || !tile.isConnected) return
        const ratio = window.devicePixelRatio || 1
        const w = Math.round(tile.clientWidth * ratio), h = Math.round(tile.clientHeight * ratio)
        if (sheet.width !== w || sheet.height !== h) { sheet.width = w; sheet.height = h }
        const g = sheet.getContext('2d')
        g.setTransform(1, 0, 0, 1, 0, 0)
        g.clearRect(0, 0, w, h)
        g.setTransform(ratio, 0, 0, ratio, 0, 0)
        const b = Ink.box(tile)
        const at = (p) => [b.x + p.x * b.w, b.y + p.y * b.h]
        const size = Math.max(4, Math.min(22, b.w * 0.011))
        this.strokes.forEach((s) => {
            if (s.screen !== tile.inkScreen) return
            const alpha = Ink.strength(s, now)
            g.lineCap = g.lineJoin = 'round'
            g.lineWidth = size
            g.strokeStyle = INK_COLORS[s.c]
            g.globalAlpha = 0.68 * alpha
            g.beginPath()                       // all its lines at once: where they cross is no darker
            s.lines.forEach((line) => {
                if (!line.length) return
                const [x, y] = at(line[0])
                g.moveTo(x, y)
                if (line.length === 1) { g.lineTo(x + 0.01, y); return }
                for (let i = 1; i < line.length - 1; i++) {
                    const [px, py] = at(line[i]), [nx, ny] = at(line[i + 1])
                    g.quadraticCurveTo(px, py, (px + nx) / 2, (py + ny) / 2)
                }
                g.lineTo(...at(line[line.length - 1]))
            })
            g.stroke()
            const last = s.lines[s.lines.length - 1]
            if (s.name && last && last.length && b.w > 260) this.label(g, s, at(last[last.length - 1]), size, alpha, b)
        })
        g.globalAlpha = 1
    }

    label(g, s, [x, y], size, alpha, b) {
        g.font = '600 12px "Schibsted Grotesk", system-ui, sans-serif'
        const name = s.name.length > 24 ? s.name.slice(0, 23) + '…' : s.name
        const w = g.measureText(name).width + 14
        const left = Math.max(b.x + 2, Math.min(x + size, b.x + b.w - w - 2))
        const top = Math.max(b.y + 2, Math.min(y + size, b.y + b.h - 24))
        g.globalAlpha = alpha
        g.fillStyle = INK_COLORS[s.c]
        g.beginPath()
        if (g.roundRect) g.roundRect(left, top, w, 21, 7)
        else g.rect(left, top, w, 21)
        g.fill()
        g.fillStyle = '#0A1424'
        g.textBaseline = 'middle'
        g.fillText(name, left + 7, top + 11)
    }
}

window.Ink = Ink
