// Our voice for the notes of the call (Meet's NotesController): cut into sentences, each piece handed over as {type:
// 'voice', mime, data (base64), ago, length (ms)} for the window to send with its own session (Meet web, Plume). Only while the notes
// are on and the person agreed, and never with the microphone muted.
// The recorder already runs when a sentence begins (begun again every few seconds of silence): its first syllable is
// there. A sentence ends after a second of silence, two for a few words (« Bonjour. » alone is badly understood: what
// follows goes with it); a long one is cut at a short breath, at twenty seconds at the latest.
'use strict'

const VOICE_LOUD = 0.03, VOICE_IDLE = 3000, VOICE_END = 1000, VOICE_SHORT = 3000, VOICE_WAIT = 2000, VOICE_LONG = 11000, VOICE_BREATH = 300, VOICE_MAX = 20000, VOICE_STEP = 400

class Voice {
    constructor(call) {
        this.call = call
        this.on = false
        this.pending = 0           // pieces being handed over
        this.rec = null            // {recorder, chunks, at, from (first sound), last (last sound)}
    }

    set(on) {
        this.on = !!on
        if (!this.on) this.stop(true)
    }

    // the last words (we leave, the notes end): {type: 'voiceDone'} once every piece is handed over
    last() {
        this.set(false)
        const told = () => { if (this.pending) setTimeout(told, 30); else this.call.emit({ type: 'voiceDone' }) }
        told()
    }

    // every 100 ms, with the level of the microphone (call.js › watchLevel)
    tick(level) {
        const track = this.call.local && this.call.local.getAudioTracks()[0]
        if (!this.on || !this.call.inCall || !this.call.audioOn || !track || track.readyState !== 'live') {
            this.stop(true)
            return
        }
        const now = Date.now()
        // a busy computer measures late: what was not heard is not a silence. A late measure counts for VOICE_STEP at
        // most, and what follows a sentence is kept when its beginning was missed (23/12: « …en ligne | le 15 janvier »)
        const late = this.ticked ? now - this.ticked : 0
        this.ticked = now
        if (this.rec && this.rec.track !== track) this.stop(true)       // another microphone
        if (!this.rec && !this.begin(track, now)) return
        const r = this.rec
        if (level > VOICE_LOUD) {
            if (!r.from) r.from = now
            r.last = now
            r.quiet = 0
        } else if (r.from) r.quiet += Math.min(late, VOICE_STEP)
        else if (late > VOICE_STEP && r.after && now - r.after < 3000) { r.from = Math.max(r.at, now - late); r.last = now; r.quiet = 0 }
        if (!r.from) {
            if (now - r.at > VOICE_IDLE) this.stop(false)               // nothing said: thrown away, begun again
            return
        }
        const quiet = r.quiet, length = now - r.from
        if (quiet > (r.last - r.from > VOICE_SHORT ? VOICE_END : VOICE_WAIT) || (length > VOICE_LONG && quiet > VOICE_BREATH) || length > VOICE_MAX) {
            this.stop(true)
            this.begin(track, now)
        }
    }

    begin(track, now) {
        if (!window.MediaRecorder) return false
        const mime = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4', 'audio/webm'].find((m) => MediaRecorder.isTypeSupported(m)) || ''
        let recorder
        try {
            recorder = new MediaRecorder(new MediaStream([track]), Object.assign({ audioBitsPerSecond: 32000 }, mime ? { mimeType: mime } : {}))
            recorder.start()
        } catch (e) { return false }
        const r = { recorder, track, chunks: [], at: now, from: 0, last: 0, quiet: 0, after: this.ended || 0 }
        recorder.ondataavailable = (e) => { if (e.data && e.data.size) r.chunks.push(e.data) }
        this.rec = r
        return true
    }

    // keep: what was said is handed over; else it is thrown away
    stop(keep) {
        const r = this.rec
        if (!r) return
        this.rec = null
        // a click, a cough: less than a third of a second is not a word, unless it follows one (« …le 15 | janvier »)
        const said = keep && r.from && (r.last - r.from >= 300 || r.from - r.after < 3000)
        if (said) { this.pending++; this.ended = Date.now() }
        r.recorder.onstop = () => {
            if (!said) return
            const blob = new Blob(r.chunks, { type: r.recorder.mimeType || 'audio/webm' })
            const reader = new FileReader()
            reader.onload = () => this.call.emit({
                type: 'voice', mime: blob.type.split(';')[0], data: String(reader.result).split(',')[1] || '', ago: Date.now() - r.from, length: r.last - r.from,
            })
            reader.onloadend = () => { this.pending-- }
            reader.readAsDataURL(blob)
        }
        try { r.recorder.stop() } catch (e) { if (said) this.pending-- }
    }
}

window.Voice = Voice
