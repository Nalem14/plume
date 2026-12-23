// The call itself, in Chromium's WebRTC (QtWebEngine): our camera and microphone, what we publish to the SFU
// (Janus, behind the signaling server), what we receive from the others, the screen share and the small states
// (muted, speaking, hand raised, reactions). It speaks to Python through QWebChannel ("bridge"):
//   bridge.config            JSON: {settings, token, ncSession, nick, userId, audio, video, people}
//   bridge.event(json)       what happened (state, joined, error, reaction…), for the QML around the call
//   bridge.command(json)     what to do (inCall, audio, video, screen, hand, reaction, leave, devices…)
// Compatible with Talk (web, Android, iOS, desktop): same messages, same flags, same data channel ("status").
'use strict'

const IN_CALL = 1, WITH_AUDIO = 2, WITH_VIDEO = 4
const RETRY_MS = 10000

class Call {
    constructor(bridge, config) {
        this.bridge = bridge
        this.config = config
        this.nick = config.nick || ''
        this.people = config.people || {}             // userId -> display name (from the conversation)
        this.local = null                             // MediaStream (camera + microphone)
        this.screen = null                            // MediaStream (screen share)
        this.audioOn = config.audio !== false
        this.videoOn = config.video !== false
        this.camera = false                           // a camera to turn on (its track is stopped while the video is off)
        this.cameraId = config.camera || ''           // the one to open again
        this.wantBlur = false                         // the blur, for when the camera is on again
        this.backdrop = config.backdrop || ''         // a picture behind us instead of the blur (URL), '' = blurred
        this.hand = false
        this.speaking = false
        this.inCall = false
        this.publisher = null                         // {pc, dc, sid, retry} for "video"
        this.screenPublisher = null                   // same, for "screen"
        this.peers = new Map()                        // `${session}|${roomType}` -> {pc, stream, dc, sid}
        this.users = new Map()                        // session -> {userId, name, inCall, audio, video, speaking, hand, …}
        this.retries = new Map()                      // session -> interval asking again for an offer
        this.view = new Grid(config.stage || document.getElementById('stage'), this)
        this.ink = new Ink(this)                      // the highlighter over a shared screen
        this.voice = new Voice(this)                  // our voice for the notes of the call
        this.host = config.host || document.body      // where « preview » is told (Meet web: its call view)
        // who is already in the room (Meet web: the conversation was open, its signaling already there)
        Object.keys(config.sessions || {}).forEach((s) => {
            const u = config.sessions[s] || {}
            this.users.set(s, { inCall: 0, userId: u.userId || '', name: u.name || '' })
        })
        this.signaling = null
        this.levelTimer = null
        this.ice = config.settings ? this.iceServers(config.settings) : []
    }

    // ---- life ------------------------------------------------------------------------------------------------
    // the camera and microphone first: without the cloud's settings yet, the page is the check before the call
    // (« Prêt à rejoindre ? »): our picture, the level of the microphone; « connect » brings the settings
    async start() {
        this.host.classList.toggle('preview', !this.config.settings)
        this.media = this.openMedia()
        await this.media
        if (this.left) return
        if (this.config.blur && this.config.vision && this.hasVideo()) {
            if (this.liveVideo()) Blur.set(this, 'blur', this.config.vision)
            else this.wantBlur = true
        }
        if (this.config.settings) this.connect()
        else this.render()
    }

    async connect(data) {
        if (this.signaling || this.connecting) return
        this.connecting = true
        await this.media                  // « connect » may come before the camera is open
        if (this.left) return
        if (data) {
            Object.assign(this.config, { settings: data.settings, ncSession: data.ncSession, nick: data.nick || this.nick })
            this.nick = this.config.nick || this.nick
            this.ice = this.iceServers(data.settings)
        }
        this.host.classList.remove('preview')
        const handlers = {
            connected: (resumed) => {
                // the same session again: nothing was lost; a new one: the room is entered again (roomJoined)
                if (resumed) { this.reconnecting = false; this.render() }
                this.emit({ type: 'connected', resumed })
            },
            lost: () => { this.reconnecting = true; this.render(); this.emit({ type: 'reconnecting' }) },
            error: (code, scope) => this.emit({ type: 'error', code, room: scope === 'room' }),
            event: (event) => this.onEvent(event),
            message: (message) => this.onMessage(message),
        }
        if (this.config.signaling) {
            // Meet web: the page's own connection, already in the conversation's room with the conversation's session
            // (Talk keeps one session per room in the browser's session, and leaving the signaling room would end it).
            // The call listens too, the page goes on hearing everything (typing, roomlist); « roomJoined » at once.
            const shared = this.config.signaling, before = shared.on || {}
            this.sharedOn = before
            this.signaling = shared
            shared.on = {}
            ;['connected', 'lost', 'error', 'event', 'message'].forEach((k) => {
                shared.on[k] = (...args) => { handlers[k](...args); if (before[k]) before[k](...args) }
            })
            this.connecting = false
            Promise.resolve().then(() => {
                if (!this.left) this.emit({ type: 'roomJoined', session: shared.sessionId, features: [...shared.features] })
            })
            this.render()
            return
        }
        this.signaling = new Signaling(this.config.settings, handlers)
        this.signaling.connect()
        this.signaling.joinRoom(this.config.token, this.config.ncSession)
        this.render()
    }

    // Python joined the call (POST /call): publish what we have, ask the others for theirs
    enterCall() {
        this.inCall = true
        this.callAt = Date.now()
        this.startHealth()
        this.publish()
        if (this.screen) this.publishScreen()         // back after a cut: our screen was still shared
        this.users.forEach((user, session) => {
            if (user.inCall) this.subscribe(session, user)
        })
        this.render()
    }

    leave() {
        // the last reading of the health watch (the peers are closed just below): told before they go
        if (this.inCall && this.lastSnap && Date.now() - this.callAt > 5000) this.report('end', this.lastSnap)
        clearInterval(this.healthTimer)
        this.inCall = false
        this.voice.set(false)
        this.left = true
        this.ink.clear()
        this.retries.forEach((timer) => clearInterval(timer))
        this.retries.clear()
        this.peers.forEach((peer) => this.closePeer(peer))
        this.peers.clear()
        this.view.clear()
        this.stopPublisher('publisher')
        this.stopPublisher('screenPublisher')
        if (this.screen) this.screen.getTracks().forEach((t) => t.stop())
        if (Blur.active) Blur.stop(this, true)?.stop()
        if (this.local) this.local.getTracks().forEach((t) => t.stop())
        if (this.levelTimer) clearInterval(this.levelTimer)
        if (this.audioContext) this.audioContext.close().catch(() => {})
        if (this.signaling && this.sharedOn) {
            this.signaling.on = this.sharedOn         // Meet web: the page keeps its connection and its room
        } else if (this.signaling) {
            this.signaling.leaveRoom()
            this.signaling.close()
        }
        this.emit({ type: 'left' })
    }

    emit(data) {
        this.bridge.event(JSON.stringify(data))
    }

    iceServers(settings) {
        const servers = []
        ;(settings.stunservers || []).forEach((s) => servers.push({ urls: s.urls }))
        ;(settings.turnservers || []).forEach((s) => servers.push({ urls: s.urls, username: s.username, credential: s.credential }))
        return servers
    }

    // ---- our camera and microphone ---------------------------------------------------------------------------
    // the device chosen before, found again: by its id, else by its name (an id is not kept from one launch to the next
    // in Plume's web engine, nor when a headset comes back on another port), else '' (the system's own); 15/12: a
    // microphone chosen once, its old id asked for « exact », and the call opened the camera alone, without a sound
    async findDevice(kind, id, label) {
        if (!id && !label) return ''
        let list = []
        try { list = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === kind) } catch (e) { return id || '' }
        if (id && list.some((d) => d.deviceId === id)) return id
        const named = label && list.find((d) => d.label === label)
        if (named) return named.deviceId
        // no names yet (the permission comes with the first opening): the id may still be good
        return list.some((d) => d.label) ? '' : (id || '')
    }

    async openMedia() {
        const base = { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
        const look = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } }
        const micId = await this.findDevice('audioinput', this.config.mic, this.config.micLabel)
        const camId = await this.findDevice('videoinput', this.config.camera, this.config.cameraLabel)
        const audio = micId ? { ...base, deviceId: { exact: micId } } : base
        const video = camId ? { ...look, deviceId: { exact: camId } } : look
        // the chosen devices, then the system's own (one of them gone: never a call without the microphone because of
        // it), then the microphone alone, then the camera alone; without the video, the camera is not opened at all
        const tries = this.videoOn
            ? [{ audio, video }, { audio: base, video: look }, { audio: base, video: false }, { audio: false, video: look }]
            : [{ audio, video: false }, { audio: base, video: false }]
        for (const constraints of tries) {
            try {
                this.local = await navigator.mediaDevices.getUserMedia(constraints)
                if (this.left) {          // hung up while the system asked for the camera: let it go at once
                    this.local.getTracks().forEach((t) => t.stop())
                    return ''
                }
                break
            } catch (e) {
                this.local = null
            }
        }
        if (!this.local) {
            this.local = new MediaStream()
            this.emit({ type: 'error', code: 'no_media' })
        }
        this.camera = this.local.getVideoTracks().length > 0
        if (!this.camera && !this.videoOn) {
            try {
                this.camera = (await navigator.mediaDevices.enumerateDevices()).some((d) => d.kind === 'videoinput')
            } catch (e) {}
        }
        if (!this.local.getVideoTracks().length) this.videoOn = false
        if (!this.local.getAudioTracks().length) this.audioOn = false
        this.applyMute()
        this.watchLevel()
        await this.rejoinChosen()
        this.devices()
    }

    // opened before the names were known (Plume, first opening of a launch): the chosen device by its name, now that
    // the names are there; else told, so that the window says which one is used
    async rejoinChosen() {
        for (const [kind, track, label, cmd] of [['audioinput', this.local.getAudioTracks()[0], this.config.micLabel, 'audio'],
            ['videoinput', this.local.getVideoTracks()[0], this.config.cameraLabel, 'video']]) {
            if (!track || !label || track.label === label) continue
            const id = await this.findDevice(kind, '', label)
            if (id && id !== track.getSettings().deviceId) await this.switchDevice(cmd, id, true)
            else if (!id) this.emit({ type: 'deviceGone', kind: cmd, label, used: track.label })
        }
        if (this.config.speaker || this.config.speakerLabel) this.setOutput(this.config.speaker || '', this.config.speakerLabel)
    }

    hasAudio() {
        return this.local && this.local.getAudioTracks().length > 0
    }

    // a camera we can turn on (it may be stopped: the video is off)
    hasVideo() {
        return this.camera
    }

    liveVideo() {
        return !!(this.local && this.local.getVideoTracks().length > 0)
    }

    videoTransceiver() {
        return this.publisher && this.publisher.pc.getTransceivers().find((t) =>
            !t.stopped && t.receiver && t.receiver.track && t.receiver.track.kind === 'video')
    }

    showSelf() {
        const self = this.view.tiles.get('self')
        if (self && self.querySelector('video')) self.querySelector('video').srcObject = this.local
    }

    // the video off: the camera stopped for real (its light goes out); the publisher keeps its line, empty
    async parkCamera() {
        const blurred = !!Blur.active
        const raw = blurred ? Blur.stop(this, true) : this.local && this.local.getVideoTracks()[0]
        if (!raw) return
        if (blurred) this.wantBlur = true
        this.cameraId = raw.getSettings().deviceId || this.cameraId
        if (!blurred) this.local.removeTrack(raw)
        raw.stop()
        const tr = this.videoTransceiver()
        if (tr) await tr.sender.replaceTrack(null).catch(() => {})
        this.showSelf()
    }

    // the video on again: the camera opened again, into the publisher's line (a new publisher if it had none)
    async unparkCamera() {
        if (this.liveVideo()) return true
        const video = { width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } }
        let stream = null
        for (const constraints of this.cameraId ? [{ video: { ...video, deviceId: { exact: this.cameraId } } }, { video }] : [{ video }]) {
            try {
                stream = await navigator.mediaDevices.getUserMedia(constraints)
                break
            } catch (e) {}
        }
        if (!stream) {
            this.emit({ type: 'error', code: 'device' })
            return false
        }
        const track = stream.getVideoTracks()[0]
        if (this.left || !this.videoOn || this.liveVideo()) {     // off again (or hung up) while it opened
            track.stop()
            return this.liveVideo()
        }
        this.local.addTrack(track)
        track.enabled = true
        const tr = this.videoTransceiver()
        if (tr) await tr.sender.replaceTrack(track).catch(() => {})
        else if (this.publisher) this.publish(true)
        this.showSelf()
        if (this.wantBlur && this.config.vision) {
            this.wantBlur = false
            await Blur.set(this, 'blur', this.config.vision)
        }
        this.devices()
        return true
    }

    flags() {
        let flags = IN_CALL
        if (this.hasAudio()) flags |= WITH_AUDIO
        if (this.hasVideo()) flags |= WITH_VIDEO
        return flags
    }

    applyMute() {
        if (!this.local) return
        this.local.getAudioTracks().forEach((t) => { t.enabled = this.audioOn })
        this.local.getVideoTracks().forEach((t) => { t.enabled = this.videoOn })
    }

    async devices() {
        try {
            const list = await navigator.mediaDevices.enumerateDevices()
            const label = (id) => ((list.find((d) => d.deviceId === id) || {}).label || '')
            const mic = this.trackDevice('audio'), camera = this.trackDevice('video')
            // the device really in use, for the menus to tick it (20/12: none was ticked): the system's own is "default"
            // (or "communications", or nothing for the loudspeaker), which the menus leave out: the device it stands for,
            // by its group; else the one of the same name; else the first
            const real = (kind, id, name) => {
                const same = list.filter((d) => d.kind === kind && d.deviceId !== 'default' && d.deviceId !== 'communications')
                if (id && same.some((d) => d.deviceId === id)) return id
                const sys = list.find((d) => d.kind === kind && d.deviceId === (id || 'default')) || list.find((d) => d.kind === kind && d.deviceId === 'default')
                const twin = (sys && sys.groupId && same.find((d) => d.groupId === sys.groupId)) ||
                    (name && same.find((d) => d.label && (d.label === name || name.endsWith(d.label))))
                return twin ? twin.deviceId : (same[0] ? same[0].deviceId : '')
            }
            const track = (kind) => { const t = this.local && (kind === 'audio' ? this.local.getAudioTracks() : this.local.getVideoTracks())[0]; return t ? t.label : '' }
            this.emit({
                type: 'devices',
                devices: list.map((d) => ({ id: d.deviceId, kind: d.kind, label: d.label })),
                mic, camera, micLabel: label(mic), cameraLabel: label(camera),
                speaker: this.outputId || '', speakerLabel: this.outputId ? label(this.outputId) : '',
                inUse: { mic: real('audioinput', mic, track('audio')), camera: real('videoinput', camera, track('video')),
                         speaker: real('audiooutput', this.outputId || '', '') },
            })
        } catch (e) {}
    }

    trackDevice(kind) {
        const track = this.local && (kind === 'audio' ? this.local.getAudioTracks() : this.local.getVideoTracks())[0]
        if (!track && kind === 'video') return this.cameraId
        return track ? (track.getSettings().deviceId || '') : ''
    }

    // another microphone or camera, in the middle of a call: the new track replaces the old one in the publisher
    async switchDevice(kind, deviceId, quiet) {
        if (kind === 'video' && !this.liveVideo()) {      // the camera is off: the one opened next time
            this.cameraId = deviceId
            this.camera = true
            this.devices()
            return
        }
        // no id: the system's own (the microphone opened again once the system allows it: reopenMic)
        const which = deviceId ? { deviceId: { exact: deviceId } } : {}
        const constraints = kind === 'audio'
            ? { audio: Object.assign({ echoCancellation: true, noiseSuppression: true, autoGainControl: true }, which) }
            : { video: Object.assign({ width: { ideal: 1280 }, height: { ideal: 720 } }, which) }
        let stream
        try {
            stream = await navigator.mediaDevices.getUserMedia(constraints)
        } catch (e) {
            if (!quiet) this.emit({ type: 'error', code: 'device' })
            return
        }
        const track = stream.getTracks()[0]
        if (!this.local) this.local = new MediaStream()      // nothing could be opened before (refused by the system)
        const old = kind === 'audio' ? this.local.getAudioTracks()[0] : this.local.getVideoTracks()[0]
        const blurred = kind === 'video' && Blur.active
        const raw = blurred ? Blur.stop(this, true) : old
        if (raw) {
            if (!blurred) this.local.removeTrack(raw)
            raw.stop()
        }
        this.local.addTrack(track)
        this.applyMute()
        if (this.publisher) {
            const sender = this.publisher.pc.getSenders().find((s) => s.track && s.track.kind === track.kind)
            if (sender) await sender.replaceTrack(track)
            else this.publish(true)
        }
        if (kind === 'audio') this.watchLevel()
        if (blurred) await Blur.set(this, 'blur', this.config.vision)
        this.devices()
        this.render()
    }

    // the loudspeaker: by its id, else by its name (the id of another launch), else the system's own
    async setOutput(deviceId, label) {
        const id = await this.findDevice('audiooutput', deviceId, label)
        this.outputId = id
        ;(this.view.root.parentElement || document).querySelectorAll('video, audio').forEach((el) => {
            if (el.setSinkId) el.setSinkId(id).catch(() => {})
        })
        this.view.sounds.forEach((el) => { if (el.setSinkId) el.setSinkId(id).catch(() => {}) })
        this.devices()
    }

    // speaking: the level of our microphone, told to the others like Talk does (data channel "status")
    watchLevel() {
        if (this.levelTimer) clearInterval(this.levelTimer)
        if (this.audioContext) this.audioContext.close().catch(() => {})   // one at a time (a microphone change)
        this.audioContext = null
        if (!this.hasAudio()) return
        const context = this.audioContext = new AudioContext()
        const analyser = context.createAnalyser()
        analyser.fftSize = 512
        context.createMediaStreamSource(new MediaStream(this.local.getAudioTracks())).connect(analyser)
        const data = new Float32Array(analyser.fftSize)
        let loud = 0, quiet = 0, zero = 0, heard = false
        this.micSilent = false
        this.levelTimer = setInterval(() => {
            analyser.getFloatTimeDomainData(data)
            let sum = 0, peak = 0
            for (let i = 0; i < data.length; i++) {
                sum += data[i] * data[i]
                const a = Math.abs(data[i])
                if (a > peak) peak = a
            }
            const level = Math.sqrt(sum / data.length)
            this.voice.tick(level)
            this.level = level
            // digital silence: not a sample above zero for 4 s while the microphone is on (a real microphone, even in a
            // quiet room, always gives a little noise). Said once it starts, and when it stops.
            const track = this.local && this.local.getAudioTracks()[0]
            if (track && track.enabled && track.readyState === 'live') {
                if (peak === 0) zero++
                else { zero = 0; heard = true }
                // never a sample since it was opened: a system that blocks it (a microphone that worked, then went
                // quiet, is noise suppression in a silent room: nothing said)
                const silent = zero >= 40 && !heard
                if (silent !== this.micSilent) {
                    this.micSilent = silent
                    this.emit({ type: 'micSilent', silent, label: (track.label || '').slice(0, 80), heard })
                }
            } else zero = 0
            // before the call, the meter of « Prêt à rejoindre ? »
            if (!this.signaling && (this.tick = (this.tick || 0) + 1) % 2 === 0) this.emit({ type: 'level', level: Math.min(1, level * 6) })
            if (!this.audioOn) {
                if (level > 0.05) this.emit({ type: 'speakingWhileMuted' })
                return
            }
            if (level > 0.03) { loud++; quiet = 0 } else { quiet++; loud = 0 }
            if (!this.speaking && loud >= 2) this.setSpeaking(true)
            else if (this.speaking && quiet >= 10) this.setSpeaking(false)
        }, 100)
    }

    setSpeaking(on) {
        this.speaking = on
        this.status(on ? 'speaking' : 'stoppedSpeaking')
        this.render()
    }

    // ---- what we send ----------------------------------------------------------------------------------------
    async publish(again) {
        if (!this.inCall || !this.signaling.sessionId) return
        if (this.publisher && !again) return
        this.stopPublisher('publisher')
        if (!this.hasAudio() && !this.hasVideo()) return
        const own = this.signaling.sessionId
        const pc = new RTCPeerConnection({ iceServers: this.ice, bundlePolicy: 'max-bundle' })
        const sid = String(Date.now())
        const dc = pc.createDataChannel('status')
        const pub = { pc, dc, sid, roomType: 'video', session: own }
        this.publisher = pub
        this.local.getAudioTracks().forEach((t) => pc.addTransceiver(t, { direction: 'sendonly', streams: [this.local] }))
        // the camera off: its line all the same, empty, so that turning it on needs no new offer
        const videos = this.local.getVideoTracks()
        ;(videos.length ? videos : this.camera ? ['video'] : []).forEach((t) => pc.addTransceiver(t, {
            direction: 'sendonly', streams: [this.local],
            sendEncodings: this.signaling.hasFeature('simulcast') ? [
                { rid: 'h', active: true, maxBitrate: 900000 },
                { rid: 'l', active: true, maxBitrate: 100000, scaleResolutionDownBy: 4 },
            ] : undefined,
        }))
        dc.onopen = () => this.sendState()
        this.watchIce(pub, own)
        pc.onicecandidate = (e) => {
            if (e.candidate) this.signaling.sendTo(own, this.candidate(own, 'video', sid, e.candidate))
        }
        const offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        this.signaling.sendTo(own, {
            to: own, type: 'offer', roomType: 'video', sid,
            payload: { type: 'offer', sdp: offer.sdp, nick: this.nick },
        })
        // no answer from the SFU: offer again (a new peer each time, an offer cannot be resent)
        pub.retry = setTimeout(() => {
            if (this.publisher === pub && pc.connectionState !== 'connected') this.publish(true)
        }, RETRY_MS)
    }

    stopPublisher(key) {
        const pub = this[key]
        if (!pub) return
        clearTimeout(pub.retry)
        try { pub.pc.close() } catch (e) {}
        this[key] = null
    }

    candidate(to, roomType, sid, c) {
        return {
            to, type: 'candidate', roomType, sid,
            payload: { candidate: { candidate: c.candidate, sdpMLineIndex: c.sdpMLineIndex, sdpMid: c.sdpMid } },
        }
    }

    // a small state for everyone: through the data channel (fast) and through the signaling (sure), like Talk
    status(type, payload) {
        if (this.publisher && this.publisher.dc.readyState === 'open') {
            this.publisher.dc.send(JSON.stringify({ type, payload }))
        }
    }

    toAll(type, payload) {
        if (!this.signaling) return
        this.users.forEach((user, session) => {
            if (user.inCall && session !== this.signaling.sessionId) {
                this.signaling.sendTo(session, { to: session, roomType: 'video', type, payload })
            }
        })
    }

    sendState(to) {
        const send = to
            ? (type, payload) => this.signaling.sendTo(to, { to, roomType: 'video', type, payload })
            : (type, payload) => this.toAll(type, payload)
        this.status(this.audioOn ? 'audioOn' : 'audioOff')
        this.status(this.videoOn ? 'videoOn' : 'videoOff')
        this.status('nickChanged', { name: this.nick, userid: this.config.userId })
        send(this.audioOn ? 'unmute' : 'mute', { name: 'audio' })
        send(this.videoOn ? 'unmute' : 'mute', { name: 'video' })
        send('nickChanged', { name: this.nick })
        if (this.hand) send('raiseHand', { state: true, timestamp: this.handAt })
    }

    setAudio(on) {
        this.audioOn = on && this.hasAudio()
        this.applyMute()
        if (!this.audioOn && this.speaking) this.setSpeaking(false)
        this.status(this.audioOn ? 'audioOn' : 'audioOff')
        this.toAll(this.audioOn ? 'unmute' : 'mute', { name: 'audio' })
        this.render()
    }

    async setVideo(on) {
        this.videoOn = on && this.hasVideo()
        if (this.videoOn) {
            this.render()
            if (!(await this.unparkCamera())) this.videoOn = false
        } else {
            await this.parkCamera()
        }
        this.applyMute()
        this.status(this.videoOn ? 'videoOn' : 'videoOff')
        this.toAll(this.videoOn ? 'unmute' : 'mute', { name: 'video' })
        this.render()
    }

    setHand(on) {
        this.hand = on
        this.handAt = Date.now()
        this.toAll('raiseHand', { state: on, timestamp: this.handAt })
        this.render()
    }

    react(emoji) {
        if (!this.signaling) return
        this.toAll('reaction', { reaction: emoji })
        this.view.reaction(this.signaling.sessionId, emoji)
        this.emit({ type: 'reaction', session: this.signaling.sessionId, reaction: emoji, self: true })
    }

    // ---- screen share ----------------------------------------------------------------------------------------
    async shareScreen(on) {
        if (!this.signaling) return
        if (!on) {
            this.stopScreen()
            return
        }
        if (this.screen || this.pickingScreen) return     // already shared, or the system is asking
        this.pickingScreen = true
        try {
            this.screen = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: { ideal: 15 } }, audio: false })
        } catch (e) {
            this.emit({ type: 'screen', on: false, cancelled: true })
            return
        } finally {
            this.pickingScreen = false
        }
        if (this.left) {
            this.screen.getTracks().forEach((t) => t.stop())
            this.screen = null
            return
        }
        this.screen.getVideoTracks()[0].onended = () => this.stopScreen()
        this.screenTries = 0
        await this.publishScreen()
        this.emit({ type: 'screen', on: true })
        this.render()
    }

    // our screen to the SFU; again (a new peer, the same picture) when its connection fails: the person chose it once,
    // the system is not asked twice. Given up after four failures in a row.
    async publishScreen() {
        this.stopPublisher('screenPublisher')
        if (!this.screen || !this.inCall) return
        const own = this.signaling.sessionId
        const pc = new RTCPeerConnection({ iceServers: this.ice, bundlePolicy: 'max-bundle' })
        const sid = String(Date.now())
        const pub = { pc, sid, roomType: 'screen', session: own }
        this.screenPublisher = pub
        this.screen.getVideoTracks().forEach((t) => pc.addTransceiver(t, { direction: 'sendonly', streams: [this.screen] }))
        pc.onicecandidate = (e) => {
            if (e.candidate) this.signaling.sendTo(own, this.candidate(own, 'screen', sid, e.candidate))
        }
        this.watchIce(pub, own)
        const offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        if (this.screenPublisher !== pub) return
        this.signaling.sendTo(own, {
            to: own, type: 'offer', roomType: 'screen', sid,
            payload: { type: 'offer', sdp: offer.sdp, nick: this.nick },
        })
        pub.retry = setTimeout(() => {
            if (this.screenPublisher === pub && pc.connectionState !== 'connected') this.screenAgain()
        }, RETRY_MS)
    }

    screenAgain() {
        if (++this.screenTries <= 4) { this.publishScreen(); return }
        this.stopScreen()
        this.emit({ type: 'error', code: 'screen_failed' })
    }

    // the others cannot know a screen is shared: we ask the SFU to send them its offer (Talk does the same)
    offerScreenTo(session) {
        if (this.screenPublisher && session !== this.signaling.sessionId) this.signaling.sendOffer(session, 'screen')
    }

    stopScreen() {
        if (!this.screen) return
        this.screen.getTracks().forEach((t) => t.stop())
        this.screen = null
        this.toAll('unshareScreen', {})
        this.stopPublisher('screenPublisher')
        this.ink.forgetScreen(this.signaling.sessionId)
        this.emit({ type: 'screen', on: false })
        this.render()
    }

    // ---- what we receive -------------------------------------------------------------------------------------
    subscribe(session, user) {
        if (!this.inCall || session === this.signaling.sessionId) return
        if (!(user.inCall & (WITH_AUDIO | WITH_VIDEO))) return
        if (this.peers.has(session + '|video') || this.retries.has(session)) return
        this.signaling.requestOffer(session, 'video')
        this.retries.set(session, setInterval(() => {
            if (this.peers.has(session + '|video')) {
                clearInterval(this.retries.get(session))
                this.retries.delete(session)
            } else {
                this.signaling.requestOffer(session, 'video')
            }
        }, RETRY_MS))
    }

    async onOffer(message) {
        const from = message.from
        const roomType = message.roomType || 'video'
        const key = from + '|' + roomType
        if (roomType === 'screen' && this.users.has(from)) this.users.get(from).screenOver = false
        const old = this.peers.get(key)
        if (old) {
            if (old.sid === message.sid && old.pc.signalingState !== 'closed') {
                // a renegotiation of the same peer (the publisher added or removed a track)
                await old.pc.setRemoteDescription(message.payload)
                const answer = await old.pc.createAnswer()
                await old.pc.setLocalDescription(answer)
                this.answer(from, roomType, message.sid, answer)
                return
            }
            this.closePeer(old)
        }
        const pc = new RTCPeerConnection({ iceServers: this.ice, bundlePolicy: 'max-bundle' })
        const peer = { pc, sid: message.sid, session: from, roomType, stream: new MediaStream(), dc: null }
        this.peers.set(key, peer)
        if (this.retries.has(from) && roomType === 'video') {
            clearInterval(this.retries.get(from))
            this.retries.delete(from)
        }
        pc.ontrack = (e) => {
            peer.stream.addTrack(e.track)
            e.track.onunmute = () => this.render()
            this.render()
        }
        pc.ondatachannel = (e) => {
            peer.dc = e.channel
            e.channel.onmessage = (m) => {
                try {
                    const data = JSON.parse(m.data)
                    this.onStatus(from, data.type, data.payload)
                } catch (err) {}
            }
        }
        pc.onicecandidate = (e) => {
            if (e.candidate) this.signaling.sendTo(from, this.candidate(from, roomType, message.sid, e.candidate))
        }
        this.watchIce(peer, from)
        await pc.setRemoteDescription(message.payload)
        const answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        this.answer(from, roomType, message.sid, answer)
        this.render()
    }

    answer(to, roomType, sid, answer) {
        this.signaling.sendTo(to, {
            to, type: 'answer', roomType, sid,
            payload: { type: 'answer', sdp: answer.sdp, nick: this.nick },
        })
    }

    // a peer that fails is made again: we offer again (ours) or ask for a new offer (theirs)
    watchIce(peer, session) {
        // DTLS ends after ICE: "published" (connectionState) needs its own event
        peer.pc.onconnectionstatechange = () => this.render()
        peer.pc.oniceconnectionstatechange = () => {
            const state = peer.pc.iceConnectionState
            peer.state = state
            if (peer === this.screenPublisher && (state === 'connected' || state === 'completed')) this.screenTries = 0
            if (state === 'failed') {
                if (peer === this.publisher) this.publish(true)
                else if (peer === this.screenPublisher) this.screenAgain()
                else if (peer.pc.signalingState === 'closed') return
                else {
                    this.closePeer(peer)
                    this.peers.delete(peer.session + '|' + peer.roomType)
                    const user = this.users.get(session)
                    if (user && peer.roomType === 'video') this.subscribe(session, user)
                    if (user && peer.roomType === 'screen') this.askScreen(session)
                }
            }
            this.render()
        }
    }

    // their screen stopped reaching us while it is still shared: asked again, a few times
    askScreen(session, tries = 4) {
        const user = this.users.get(session)
        if (!this.inCall || !user || !user.inCall || user.screenOver || this.peers.has(session + '|screen') || !tries) return
        this.signaling.requestOffer(session, 'screen')
        setTimeout(() => this.askScreen(session, tries - 1), RETRY_MS)
    }

    closePeer(peer) {
        try { peer.pc.close() } catch (e) {}
        peer.stream.getTracks().forEach((t) => t.stop())
    }

    onMessage(message) {
        const from = message.from
        const own = this.signaling.sessionId
        switch (message.type) {
        case 'offer':
            this.onOffer(message)
            break
        case 'answer': {
            const pub = message.roomType === 'screen' ? this.screenPublisher : this.publisher
            if (pub && from === own && (!message.sid || message.sid === pub.sid)) {
                clearTimeout(pub.retry)
                pub.pc.setRemoteDescription(message.payload).catch(() => {})
                // the SFU has our screen: everyone already in the call gets its offer
                if (pub === this.screenPublisher) this.users.forEach((user, session) => { if (user.inCall) this.offerScreenTo(session) })
            }
            break
        }
        case 'candidate': {
            const target = from === own
                ? (message.roomType === 'screen' ? this.screenPublisher : this.publisher)
                : this.peers.get(from + '|' + (message.roomType || 'video'))
            const c = message.payload && message.payload.candidate
            if (target && c) target.pc.addIceCandidate(c).catch(() => {})
            break
        }
        case 'orneos-ink': this.ink.receive(from, message); break
        // the notes of the call: turned on or off (asked of the cloud again), words just written down
        case 'orneos-notes':
        case 'orneos-caption': this.emit({ type: 'note', session: from, name: this.nameOf(from), data: message }); break
        case 'unshareScreen': {
            if (this.users.has(from)) this.users.get(from).screenOver = true
            this.ink.forgetScreen(from)
            const peer = this.peers.get(from + '|screen')
            if (peer) {
                this.closePeer(peer)
                this.peers.delete(from + '|screen')
                this.render()
            }
            break
        }
        case 'mute':
        case 'unmute': {
            const on = message.type === 'unmute'
            const name = message.payload && message.payload.name
            if (name === 'audio') this.patch(from, { audio: on, speaking: on ? undefined : false })
            if (name === 'video') this.patch(from, { video: on })
            break
        }
        case 'nickChanged':
            this.patch(from, { name: (message.payload && message.payload.name) || '' })
            break
        case 'raiseHand':
            this.patch(from, { hand: !!(message.payload && message.payload.state) })
            if (message.payload && message.payload.state) this.emit({ type: 'hand', session: from, name: this.nameOf(from) })
            break
        case 'reaction':
            if (message.payload && message.payload.reaction) {
                this.view.reaction(from, message.payload.reaction)
                this.emit({ type: 'reaction', session: from, name: this.nameOf(from), reaction: message.payload.reaction })
            }
            break
        case 'control':
            // a moderator muted us ("forceMute"), like Talk
            if (message.payload && message.payload.action === 'forceMute' && message.payload.peerId === own) {
                this.setAudio(false)
                this.emit({ type: 'forcedMute' })
            }
            break
        }
    }

    onStatus(from, type, payload) {
        switch (type) {
        case 'audioOn': this.patch(from, { audio: true }); break
        case 'audioOff': this.patch(from, { audio: false, speaking: false }); break
        case 'videoOn': this.patch(from, { video: true }); break
        case 'videoOff': this.patch(from, { video: false }); break
        case 'speaking': this.patch(from, { speaking: true }); break
        case 'stoppedSpeaking': this.patch(from, { speaking: false }); break
        case 'nickChanged': {
            const name = typeof payload === 'string' ? payload : (payload && payload.name) || ''
            this.patch(from, { name })
            break
        }
        }
    }

    // ---- who is there ----------------------------------------------------------------------------------------
    onEvent(event) {
        if (event.target === 'self' && event.type === 'joined') {
            this.reconnecting = false
            if (this.inCall) {
                // back after a cut long enough for a new session: what we sent and received went with the old
                // one. Python joins the call again (POST /call), then « inCall » publishes and subscribes anew.
                this.inCall = false
                this.retries.forEach((timer) => clearInterval(timer))
                this.retries.clear()
                this.peers.forEach((peer) => this.closePeer(peer))
                this.peers.clear()
                this.stopPublisher('publisher')
                this.stopPublisher('screenPublisher')     // the screen itself goes on: sent again by enterCall()
                this.screenTries = 0
                this.render()
                this.emit({ type: 'rejoined', session: this.signaling.sessionId })
                return
            }
            this.emit({ type: 'roomJoined', session: this.signaling.sessionId, features: [...this.signaling.features] })
            return
        }
        if (event.target === 'room') {
            if (event.type === 'join') {
                ;(event.join || []).forEach((j) => {
                    const user = this.users.get(j.sessionid) || { inCall: 0 }
                    user.userId = j.userid || user.userId || ''
                    const name = (j.user && (j.user.displayname || j.user.displayName)) || this.people[user.userId]
                    if (name && !user.name) user.name = name
                    this.users.set(j.sessionid, user)
                })
                this.render()
            } else if (event.type === 'leave') {
                ;(event.leave || []).forEach((session) => this.gone(session))
                this.render()
            } else if (event.type === 'message' && event.message && event.message.data) {
                this.emit({ type: 'roomMessage', data: event.message.data })
            } else if (event.type === 'switchto') {
                this.emit({ type: 'switchto', token: event.switchto && event.switchto.roomid })
            }
            return
        }
        if (event.target === 'participants') {
            if (event.type === 'update' && event.update) {
                if (event.update.all && event.update.incall === 0) {
                    // the call was ended for everyone
                    this.emit({ type: 'ended' })
                    return
                }
                ;(event.update.users || []).forEach((u) => this.updateUser(u))
                this.render()
            }
            return
        }
        if (event.target === 'roomlist') {
            this.emit({ type: 'roomlist', event })
        }
    }

    updateUser(u) {
        const session = u.sessionId || u.sessionid
        if (!session) return
        // an internal client of the HPB (Talk's recording server filming the call): no tile, not counted, as in Talk
        if (u.internal) {
            if (this.users.has(session)) this.users.delete(session)
            return
        }
        const own = this.signaling.sessionId
        const user = this.users.get(session) || {}
        const wasIn = user.inCall || 0
        user.inCall = u.inCall || 0
        user.userId = u.userId || u.userid || user.userId || ''
        user.actorType = u.actorType || user.actorType
        user.actorId = u.actorId || user.actorId
        user.nextcloudSessionId = u.nextcloudSessionId || user.nextcloudSessionId
        user.participantType = u.participantType || user.participantType
        if (!user.name) user.name = (u.displayName || u.displayname) || this.people[user.userId] || ''
        if (user.audio === undefined) user.audio = !!(user.inCall & WITH_AUDIO)
        if (user.video === undefined) user.video = !!(user.inCall & WITH_VIDEO)
        this.users.set(session, user)
        if (session === own) return
        if (user.inCall && !wasIn) {
            this.emit({ type: 'joinedCall', session, name: this.nameOf(session) })
            this.subscribe(session, user)
            this.offerScreenTo(session)
            if (this.inCall) this.sendState(session)
        } else if (user.inCall && (user.inCall & (WITH_AUDIO | WITH_VIDEO)) !== (wasIn & (WITH_AUDIO | WITH_VIDEO))) {
            this.subscribe(session, user)
        } else if (!user.inCall && wasIn) {
            this.emit({ type: 'leftCall', session, name: this.nameOf(session) })
            this.dropPeers(session)
        }
    }

    gone(session) {
        this.dropPeers(session)
        this.users.delete(session)
    }

    dropPeers(session) {
        this.ink.forget(session)
        ;['video', 'screen'].forEach((roomType) => {
            const peer = this.peers.get(session + '|' + roomType)
            if (peer) {
                this.closePeer(peer)
                this.peers.delete(session + '|' + roomType)
            }
        })
        if (this.retries.has(session)) {
            clearInterval(this.retries.get(session))
            this.retries.delete(session)
        }
    }

    patch(session, values) {
        const user = this.users.get(session) || { inCall: 0 }
        Object.keys(values).forEach((k) => { if (values[k] !== undefined) user[k] = values[k] })
        this.users.set(session, user)
        this.render()
    }

    nameOf(session) {
        const user = this.users.get(session)
        return (user && (user.name || this.people[user.userId])) || ''
    }

    // the picture behind us, asked early so the first blurred frames are few
    picturePreload() {
        if (this.backdrop) Blur.picture(this.backdrop)
    }

    // ---- what QML and the grid see ---------------------------------------------------------------------------
    // batched in a microtask, not requestAnimationFrame: that one stops while the window is hidden or minimised
    render() {
        if (this.renderQueued) return
        this.renderQueued = true
        Promise.resolve().then(() => {
            this.renderQueued = false
            if (this.ink.on && !this.sharedScreens()) this.ink.set(false)     // nothing left to draw on
            this.view.update()
            this.emit({ type: 'state', state: this.snapshot() })
        })
    }

    sharedScreens() {
        return !!this.screen || [...this.peers.values()].some((p) => p.roomType === 'screen')
    }

    snapshot() {
        const own = this.signaling ? this.signaling.sessionId : ''
        const people = []
        this.users.forEach((user, session) => {
            if (session === own || !user.inCall) return
            const peer = this.peers.get(session + '|video')
            people.push({
                session, userId: user.userId || '', name: user.name || this.people[user.userId] || '',
                audio: !!user.audio, video: !!user.video, speaking: !!user.speaking, hand: !!user.hand,
                screen: this.peers.has(session + '|screen'),
                connection: peer ? (peer.state || 'new') : ((user.inCall & (WITH_AUDIO | WITH_VIDEO)) ? 'waiting' : 'none'),
                actorType: user.actorType || '', actorId: user.actorId || '',
            })
        })
        return {
            session: own, inCall: this.inCall, audio: this.audioOn, video: this.videoOn,
            hasAudio: this.hasAudio(), hasVideo: this.hasVideo(), speaking: this.speaking, hand: this.hand,
            screen: !!this.screen, ink: this.ink.on, canInk: this.inCall && this.sharedScreens(), published: !!(this.publisher && this.publisher.pc.connectionState === 'connected'),
            preview: !this.signaling, blur: !!Blur.active || this.wantBlur, backdrop: this.backdrop, reconnecting: !!this.reconnecting,
            people,
        }
    }

    // ---- what Python asks ------------------------------------------------------------------------------------
    command(data) {
        switch (data.cmd) {
        case 'inCall': this.enterCall(); break
        case 'audio': this.setAudio(!!data.on); break
        case 'video': this.setVideo(!!data.on); break
        case 'screen': this.shareScreen(!!data.on); break
        case 'ink': this.ink.set(!!data.on && this.sharedScreens()); break
        case 'notes': data.last ? this.voice.last() : this.voice.set(!!data.on); break
        case 'tell': if (this.signaling && data.data) this.signaling.sendToRoom(data.data); break
        case 'hand': this.setHand(!!data.on); break
        case 'reaction': this.react(data.reaction); break
        case 'leave': this.leave(); break
        case 'devices': this.devices(); break
        case 'mic': this.switchDevice('audio', data.id); break
        // the system has just allowed the microphone (Plume asked macOS): opened again, the one chosen or the system's
        case 'reopenMic': {
            const t = this.local && this.local.getAudioTracks()[0]
            this.switchDevice('audio', (t && t.getSettings().deviceId) || '', true)
            break
        }
        case 'camera': this.switchDevice('video', data.id); break
        case 'speaker': this.setOutput(data.id, data.label); break
        case 'layout': this.view.setLayout(data.layout); break
        case 'pin': this.view.pin(data.session || ''); break
        case 'people': Object.assign(this.people, data.people || {}); this.render(); break
        case 'theme': document.documentElement.dataset.theme = data.theme; break
        case 'muteOther':
            // moderators: mute someone, like Talk's "forceMute"
            this.signaling.control(data.session, { action: 'forceMute', peerId: data.session })
            break
        case 'blur':
            // on: blurred, or a picture behind us (image: its URL; Talk's backgrounds or one of ours)
            if (data.vision) this.config.vision = data.vision
            if (data.image !== undefined) this.backdrop = data.image || ''
            if (!this.liveVideo()) { this.wantBlur = !!data.on; this.render(); break }     // when the camera is on
            if (data.on) this.picturePreload()
            Blur.set(this, data.on ? 'blur' : '', this.config.vision)
            this.render()
            break
        case 'connect': this.connect(data); break
        case 'rejoin':
            // the conversation's session was gone (a long cut): the new one Python got, the room again
            if (data.ncSession) this.config.ncSession = data.ncSession
            if (this.signaling) this.signaling.joinRoom(this.config.token, this.config.ncSession)
            break
        case 'stats': this.stats(); break
        }
    }

    // the quality of the call: bytes and packets lost for what we receive and send, the round trip to the SFU
    // ---- the health of the call -------------------------------------------------------------------------------
    // Every few seconds: does our sound leave (the publisher connected, its audio bytes growing), does each other one's
    // arrive (their peer connected, its audio bytes growing; a muted microphone still sends its silence)? A sound that
    // does not flow is told ("health": the window says it, instead of a call where one side talks to nobody), and a
    // technical report goes to the cloud once ("report": states, kinds of path, bytes; never a word of the call), so
    // that a failure seen elsewhere can be understood (15/12: two calls where one side heard nothing)
    startHealth() {
        clearInterval(this.healthTimer)
        this.flow = new Map()                  // key -> {bytes, at (last growth), since (first seen)}
        this.health = { send: true, receive: [] }
        this.reported = false
        this.healthTimer = setInterval(() => this.checkHealth().catch(() => {}), 4000)
    }

    async pathOf(pc, kind) {
        const st = await pc.getStats()
        let bytes = 0, pair = '', rtt = 0, packetsLost = 0, energy = 0, level = 0
        st.forEach((r) => {
            if (r.type === (kind === 'out' ? 'outbound-rtp' : 'inbound-rtp') && r.kind === 'audio') {
                bytes += (kind === 'out' ? r.bytesSent : r.bytesReceived) || 0
                packetsLost += r.packetsLost || 0
                if (kind === 'in') { energy += r.totalAudioEnergy || 0; level = Math.max(level, r.audioLevel || 0) }
            }
            // what our microphone gives, before it is encoded (0: nothing at all)
            if (kind === 'out' && r.type === 'media-source' && r.kind === 'audio') {
                energy += r.totalAudioEnergy || 0; level = Math.max(level, r.audioLevel || 0)
            }
            if (r.type === 'candidate-pair' && r.nominated && r.state === 'succeeded') {
                const l = st.get(r.localCandidateId), rem = st.get(r.remoteCandidateId)
                pair = (l ? l.candidateType + '/' + (l.relayProtocol || l.protocol) : '?') + '>' + (rem ? rem.candidateType : '?')
                rtt = Math.round((r.currentRoundTripTime || 0) * 1000)
            }
        })
        return { bytes, energy: Math.round(energy * 1e6) / 1e6, level: Math.round(level * 1000) / 1000, pair, rtt,
                 lost: packetsLost, ice: pc.iceConnectionState, conn: pc.connectionState }
    }

    async healthReading() {
        const pub = this.publisher ? await this.pathOf(this.publisher.pc, 'out') : null
        const peers = []
        for (const [key, peer] of this.peers) {
            if (!key.endsWith('|video')) continue
            const u = this.users.get(peer.session) || {}
            peers.push(Object.assign({ session: peer.session.slice(0, 8), user: u.userId || 'guest', audio: !!u.audio }, await this.pathOf(peer.pc, 'in')))
        }
        const track = this.local && this.local.getAudioTracks()[0]
        const waiting = []
        this.users.forEach((u, session) => {
            if (u.inCall && session !== (this.signaling && this.signaling.sessionId) && !this.peers.has(session + '|video')) waiting.push(u.userId || 'guest')
        })
        return {
            seconds: Math.round((Date.now() - (this.callAt || Date.now())) / 1000),
            mic: track ? { on: this.audioOn, live: track.readyState === 'live', muted: track.muted, silent: !!this.micSilent,
                           label: (track.label || '').slice(0, 60) } : null,
            speaker: (this.outputId || 'default').slice(0, 12),
            // the sound of the others: playing, not muted, where to (the sound arrives but is not heard)
            play: [...this.view.sounds.values()].slice(0, 6).map((v) => ({
                paused: v.paused, muted: v.muted, volume: v.volume, audio: !!(v.srcObject && v.srcObject.getAudioTracks().length),
                sink: (v.sinkId || 'default').slice(0, 12) })),
            camera: this.liveVideo(), ice: this.ice.map((s) => [].concat(s.urls).join(' ')).join(', ').slice(0, 300),
            pub, peers, waiting, ua: navigator.userAgent.slice(0, 160),
        }
    }

    async checkHealth() {
        if (!this.inCall || this.left) return
        const snap = this.lastSnap = await this.healthReading()
        const now = Date.now()
        const grows = (key, bytes) => {
            const f = this.flow.get(key)
            if (!f) { this.flow.set(key, { bytes, at: now, since: now }); return true }
            if (bytes > f.bytes) { f.bytes = bytes; f.at = now; return true }
            return now - f.at < 10000 && f.bytes > 0
        }
        // ours: a microphone, and a publisher connected whose audio grows, after a grace of 15 s
        let send = true
        if (this.hasAudio() && now - this.callAt > 15000) {
            send = !!(snap.pub && snap.pub.conn === 'connected' && grows('pub', snap.pub.bytes))
        }
        // theirs: each one in the call with a sound to send, 15 s after we first saw them
        const receive = []
        this.users.forEach((u, session) => {
            if (!u.inCall || session === this.signaling.sessionId || !(u.inCall & WITH_AUDIO)) return
            const key = 'in|' + session
            if (!this.flow.has('seen|' + session)) this.flow.set('seen|' + session, { at: now })
            if (now - this.flow.get('seen|' + session).at < 15000) return
            const peer = this.peers.get(session + '|video')
            const p = peer && snap.peers.find((x) => x.session === session.slice(0, 8))
            if (!p || p.conn !== 'connected' || !grows(key, p.bytes)) receive.push(this.nameOf(session) || u.userId || '')
        })
        const silent = !!this.micSilent && this.audioOn
        const changed = send !== this.health.send || silent !== !!this.health.silent || receive.join('\n') !== this.health.receive.join('\n')
        this.health = { send, receive, silent }
        if (changed) this.emit({ type: 'health', send, receive, silent })
        if ((!send || receive.length || silent) && !this.reported) {
            this.reported = true
            this.report('health', snap)
        }
    }

    async report(reason, snap) {
        try {
            const data = snap || await this.healthReading()       // given: no wait (leave() closes the peers right after)
            this.emit({ type: 'report', reason, report: Object.assign({ reason, token: this.config.token, health: this.health }, data) })
        } catch (e) {}
    }

    async stats() {
        const out = { inbound: { audio: 0, video: 0 }, lost: 0, received: 0, outbound: { audio: 0, video: 0 }, rtt: 0 }
        const read = async (pc, inbound) => {
            const report = await pc.getStats()
            report.forEach((s) => {
                if (inbound && s.type === 'inbound-rtp') {
                    out.inbound[s.kind] += s.bytesReceived || 0
                    out.lost += s.packetsLost || 0
                    out.received += s.packetsReceived || 0
                } else if (!inbound && s.type === 'outbound-rtp') {
                    out.outbound[s.kind] += s.bytesSent || 0
                } else if (!inbound && s.type === 'candidate-pair' && s.nominated && s.currentRoundTripTime) {
                    out.rtt = Math.round(s.currentRoundTripTime * 1000)
                }
            })
        }
        try {
            for (const peer of this.peers.values()) await read(peer.pc, true)
            if (this.publisher) await read(this.publisher.pc, false)
        } catch (e) {}
        // ours: the size of what the camera gives, and the frames the blur drew
        const own = this.local && this.local.getVideoTracks()[0]
        out.self = own ? own.getSettings() : null
        out.blurFrames = Blur.active ? Blur.active.frames : -1
        out.blurCost = Blur.active ? Math.round(Blur.active.cost || 0) : 0
        this.emit({ type: 'stats', stats: out })
    }
}

window.Call = Call

// the page starts when QWebChannel gives the bridge
window.addEventListener('load', () => {
    if (!window.qt || !window.QWebChannel) return
    new QWebChannel(qt.webChannelTransport, (channel) => {
        const bridge = channel.objects.bridge
        const config = JSON.parse(bridge.config)
        document.documentElement.dataset.theme = config.theme || 'light'
        if (config.labels) Grid.labels = config.labels
        const call = new Call(bridge, config)
        window.call = call
        bridge.command.connect((json) => call.command(JSON.parse(json)))
        // after the connection above: the channel handles messages in order, so no command is lost
        bridge.event(JSON.stringify({ type: 'loaded' }))
        call.start()
    })
})
