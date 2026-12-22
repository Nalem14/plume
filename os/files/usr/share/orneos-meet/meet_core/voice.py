"""Voice messages (QML: `voice`): record one with the microphone, listen to those of the conversation.

Recorded by QtMultimedia in MP3, else in WAV (mono, 16 kHz: small enough), into the cache; sent like a file with
Talk's `voice-message` type (library.sendVoice). ⚠️ Talk keeps that type for audio/mpeg and audio/wav only: any
other file (AAC, Opus) arrives as a plain attachment in Talk web, Android and iOS. Listening downloads the file
once (cache) and plays it here.

Like the messengers people know: a recording can be paused, and stopped to be heard again before it goes (« review »);
each voice message shows its real waveform (the file decoded once by QAudioDecoder, its peaks kept beside it in the
cache), a click on it moves the playback there, the speed goes 1× → 1.5× → 2× (kept), the next voice message of the
conversation follows on its own, and what plays keeps playing in another conversation (nowPlaying: the mini player).
« Texte »: Ornis transcribes a voice message or a capsule (/ornis/transcribe, Voxtral, counted in the Ornis limit);
the text stays in memory only, never on disk. Without QtMultimedia (a Plume built without it), `available` is false and the
microphone button is not shown: nothing else changes.
"""
import array
import json
import math
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

from PySide6.QtCore import Property, QObject, Qt, QTimer, QUrl, Signal, Slot

import cloud
import system

DIR = system.CACHE / "meet-voice"
BARS = 36
SPEEDS = (1.0, 1.5, 2.0)


def _all_dark(image):
    """A grab the system refused comes back black (macOS without the permission, Wayland): no picture then."""
    if image.isNull():
        return True
    w, h = image.width(), image.height()
    for x, y in ((w // 4, h // 4), (w // 2, h // 2), (3 * w // 4, h // 4), (w // 4, 3 * h // 4), (3 * w // 4, 3 * h // 4), (w // 2, h // 8)):
        c = image.pixelColor(x, y)
        if c.red() + c.green() + c.blue() > 24:
            return False
    return True


def system_screen_access(request=False):
    """macOS asks for « Enregistrement de l'écran » apart from the camera: without it, a capture shows nothing (or
    only the wallpaper) and Chromium lists no screen. CoreGraphics says whether it is granted, and asks once."""
    if sys.platform != "darwin":
        return True
    try:
        import ctypes  # noqa: PLC0415
        cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        if cg.CGPreflightScreenCaptureAccess():
            return True
        if request:
            cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
            return bool(cg.CGRequestScreenCaptureAccess())
        return False
    except Exception:  # noqa: BLE001 - an older macOS (before 10.15): nothing to ask
        return True


class Voice(QObject):
    changed = Signal()
    tick = Signal()
    recorded = Signal(str, str)      # the file of a finished recording, to send, and the conversation it is for
    recordedVideo = Signal(str, str) # async video capsule file, to attach, and its conversation
    videoPrepared = Signal(str, str, str, "QVariantMap")   # key, file:// of the video ("" = failed), of its poster, {w, h, ms}
    failed = Signal(str)
    _fetched = Signal(str, str)     # key, local path ("" = failed)
    _videoFetched = Signal(str, str)
    wavesChanged = Signal()         # a waveform was read (wave(key) has it now)
    textsChanged = Signal()         # a transcription came (transcript(key) has it now)
    _local = Signal(str, str, str)  # purpose, key, local path ("" = failed)
    _transcribed = Signal(str, str, str)   # key, text, problem

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        self._fetched.connect(self._play_file, Qt.ConnectionType.QueuedConnection)
        self._local.connect(self._on_local, Qt.ConnectionType.QueuedConnection)
        self._transcribed.connect(self._on_transcribed, Qt.ConnectionType.QueuedConnection)
        self._paused = False             # the recording, held
        self._paused_at = 0.0
        self._paused_total = 0.0
        self._reviews = {}               # conversation -> (path, seconds): stopped to be heard before it goes, there only
        self._review_after = False
        self._review_seconds = 0
        self._where = ""                 # the conversation of the recording in progress
        self._seen_room = ""
        self._wave_failed = {}           # key -> when its file did not come (asked again a minute later)
        library.roomChanged.connect(self._room_changed)
        library.app.accountChanged.connect(self._account_changed)
        self._of = library.app.account()
        self._waves = {}                 # key -> {"peaks": [0..1] * BARS, "ms": length}
        self._wave_wanted = []           # [(key, path)] still to decode, one at a time
        self._wave_busy = ""
        self._decoder = None
        self._levels = []
        self._wave_rev = 0
        self._text_rev = 0
        self._seek_to = -1.0             # a click on the waveform of what is not playing yet: where to start
        self._now = {}                   # what plays: {key, room, roomName, author}
        self._texts = {}                 # key -> transcription (memory only)
        self._text_busy = set()
        self._text_error = {}
        self._videoFetched.connect(self._on_video_fetched, Qt.ConnectionType.QueuedConnection)
        self._video_fetching = set()
        self._poster_wanted = []         # [(key, path)] posters still to take, one at a time
        self._poster_busy = ""
        self._recording = False
        self._recording_video = False
        self._pending_video = None
        self._started = 0.0
        self._send_after = False
        self._playing = ""          # the key of the message playing
        self._loading = ""
        self._recorder = self._session = self._input = self._camera = self._screen = None
        self._recording_mode = ""
        self._player = self._output = None
        self._path = None
        try:
            from PySide6 import QtMultimedia  # noqa: F401
            self._available = True
        except ImportError:
            self._available = False
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._on_tick)

    def _room_changed(self):
        """Another conversation is open: what was being recorded is kept for the one it was said in (heard and sent from
        there), it never goes to the new one."""
        room = self.library.current
        if room == self._seen_room:
            return
        self._seen_room = room
        if self._recording and room != self._where:
            self.stop_for_review()
        if self._recording_video and room != self._where:
            self.stop_video(True)
        if self._playing == "review":
            self.stop_playing()
        self.changed.emit()

    def _account_changed(self):
        if self.library.app.account() == self._of:
            return                             # its profile only
        self._of = self.library.app.account()
        self.finish(False)
        self.stop_video(False)
        self.stop_playing()
        for path, _seconds in self._reviews.values():
            Path(path).unlink(missing_ok=True)
        self._reviews, self._texts, self._text_error = {}, {}, {}
        self._text_busy = set()
        self._text_rev += 1
        self.textsChanged.emit()
        self.changed.emit()

    @property
    def _review(self):
        return self._reviews.get(self.library.current, ("", 0))[0]

    def _on_tick(self):
        self.tick.emit()
        if self._recording_video and time.time() - self._started >= 120:
            self.stop_video(True)

    @Property(bool, constant=True)
    def available(self):
        return self._available

    @Property(bool, constant=True)
    def videoAvailable(self):
        if not self._available:
            return False
        try:
            from PySide6.QtMultimedia import QMediaDevices
            return len(QMediaDevices.videoInputs()) > 0
        except Exception:
            return False

    @Property(bool, constant=True)
    def screenAvailable(self):
        if not self._available:
            return False
        try:
            from PySide6 import QtMultimedia
            from PySide6.QtGui import QGuiApplication
            return hasattr(QtMultimedia, "QScreenCapture") and QGuiApplication.primaryScreen() is not None
        except Exception:
            return False

    @Property(bool, notify=changed)
    def recordingVideo(self):
        return self._recording_video

    @Property(str, notify=changed)
    def recordingMode(self):
        return self._recording_mode

    @Property(bool, notify=changed)
    def recording(self):
        return self._recording

    @Property(int, notify=tick)
    def elapsed(self):
        if not (self._recording or self._recording_video):
            return 0
        held = self._paused_total + ((time.time() - self._paused_at) if self._paused else 0)
        return int(time.time() - self._started - held)

    @Property(int, notify=wavesChanged)
    def waveRev(self):
        """Grows at each waveform read: QML's bindings on wave(key) read again."""
        return self._wave_rev

    @Property(int, notify=textsChanged)
    def textRev(self):
        return self._text_rev

    @Property(bool, notify=changed)
    def paused(self):
        return self._paused

    @Property(str, notify=changed)
    def review(self):
        """A recording stopped to be heard before it goes: its file URL ("" when none)."""
        return QUrl.fromLocalFile(self._review).toString() if self._review else ""

    @Property(int, notify=changed)
    def reviewSeconds(self):
        return self._reviews.get(self.library.current, ("", 0))[1]

    @Property(float, notify=changed)
    def speed(self):
        try:
            value = float(self.library.app.pref("voice_speed") or 1)
        except (TypeError, ValueError):
            value = 1.0
        return value if value in SPEEDS else 1.0

    @Property(int, notify=tick)
    def duration(self):
        """The length of what plays, in seconds."""
        return int(self._player.duration() / 1000) if self._player and self._player.duration() > 0 else 0

    @Property("QVariantMap", notify=changed)
    def nowPlaying(self):
        return dict(self._now) if self._playing else {}

    @Property(bool, notify=changed)
    def isPaused(self):
        """What plays is paused (the mini player shows ▶)."""
        from PySide6.QtMultimedia import QMediaPlayer
        return bool(self._player and self._playing and self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState)

    @Property(str, notify=changed)
    def playing(self):
        return self._playing

    @Property(str, notify=changed)
    def loading(self):
        return self._loading

    @Property(float, notify=tick)
    def progress(self):
        if not self._player or not self._player.duration():
            return 0.0
        return self._player.position() / self._player.duration()

    @Property(int, notify=tick)
    def position(self):
        return int(self._player.position() / 1000) if self._player else 0

    # ---- recording ---------------------------------------------------------------------------------------
    def _format(self):
        from PySide6.QtMultimedia import QMediaFormat
        for container, codec, ext in ((QMediaFormat.FileFormat.MP3, QMediaFormat.AudioCodec.MP3, "mp3"),
                                      (QMediaFormat.FileFormat.Wave, QMediaFormat.AudioCodec.Wave, "wav")):
            if codec in QMediaFormat(container).supportedAudioCodecs(QMediaFormat.ConversionMode.Encode):
                out = QMediaFormat(container)
                out.setAudioCodec(codec)
                return out, ext
        return None, ""

    @Slot()
    def record(self):
        if not self._available or self._recording or self._recording_video or self._recorder is not None or not self.library.current:
            return
        from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaDevices, QMediaRecorder
        if QMediaDevices.defaultAudioInput().isNull():
            self.failed.emit(self.library.app.t["voice_no_mic"])
            return
        fmt, ext = self._format()
        if fmt is None:
            self.failed.emit(self.library.app.t["voice_failed"])
            return
        self.stop_playing()
        DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H-%M-%S")
        self._path = DIR / f"{self.library.app.t['voice_file']} {stamp}.{ext}"
        self._session = QMediaCaptureSession(self)
        self._input = QAudioInput(self)
        mic = self.library.app.pref("mic")
        for device in QMediaDevices.audioInputs():
            if mic and bytes(device.id()).decode(errors="ignore") == mic:
                self._input.setDevice(device)
        self._session.setAudioInput(self._input)
        self._recorder = QMediaRecorder(self)
        self._session.setRecorder(self._recorder)
        self._recorder.setMediaFormat(fmt)
        if ext == "wav":                   # uncompressed: the voice only (about 2 MB a minute)
            self._recorder.setAudioChannelCount(1)
            self._recorder.setAudioSampleRate(16000)
        else:
            self._recorder.setQuality(QMediaRecorder.Quality.HighQuality)
        self._recorder.setOutputLocation(QUrl.fromLocalFile(str(self._path)))
        self._recorder.recorderStateChanged.connect(self._state)
        self._recorder.errorOccurred.connect(lambda *_: self._fail())
        self._send_after = False                      # only « send » of this recording sends it
        self._review_after = False
        self.discard_review()
        self._paused = False
        self._paused_total = 0.0
        self._where = self.library.current
        self._recording = True
        self._started = time.time()
        self._recorder.record()
        self._timer.start()
        self.changed.emit()

    @Slot(bool)
    def finish(self, send):
        """Stop recording; send it (true) or throw it away."""
        if not self._recording or self._recorder is None:
            return
        self._send_after = send and self.elapsed >= 1
        self._review_after = False
        self._recorder.stop()

    @Slot()
    def stop_for_review(self):
        """Stop recording and keep it, to hear it before sending it (or throwing it away)."""
        if not self._recording or self._recorder is None:
            return
        self._review_seconds = self.elapsed
        self._review_after = self._review_seconds >= 1
        self._send_after = False
        self._recorder.stop()

    @Slot()
    def toggle_pause(self):
        """Hold the recording, then go on (the same file)."""
        if not self._recording or self._recorder is None:
            return
        if self._paused:
            self._paused_total += time.time() - self._paused_at
            self._paused = False
            self._recorder.record()
        else:
            self._paused_at = time.time()
            self._paused = True
            self._recorder.pause()
        self.changed.emit()

    @Slot()
    def send_review(self):
        if self._review:
            path, _seconds = self._reviews.pop(self.library.current)
            if self._playing == "review":
                self.stop_playing()
            self.changed.emit()
            self.recorded.emit(path, self.library.current)

    @Slot()
    def discard_review(self):
        if not self._review:
            return
        if self._playing == "review":
            self.stop_playing()
        try:
            Path(self._review).unlink(missing_ok=True)
        except OSError:
            pass
        self._reviews.pop(self.library.current, None)
        self.changed.emit()

    def _state(self, state):
        from PySide6.QtMultimedia import QMediaRecorder
        if state != QMediaRecorder.RecorderState.StoppedState or self._recorder is None:
            return                       # (a second « stopped » after an error: already put away)
        self._recording = False
        self._paused = False
        self._timer.stop()
        path = self._recorder.actualLocation().toLocalFile() or str(self._path)
        self._recorder.deleteLater()
        self._recorder = None
        for done in (self._session, self._input):
            if done is not None:
                done.deleteLater()
        self._session = self._input = None
        self.changed.emit()
        if self._send_after:
            self.recorded.emit(path, self._where)
        elif self._review_after:
            self._review_after = False
            self._reviews[self._where] = (path, self._review_seconds)
            self.changed.emit()
        else:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass

    def _fail(self):
        if self._recorder is None:
            return
        self._send_after = self._review_after = False
        from PySide6.QtMultimedia import QMediaRecorder
        self._state(QMediaRecorder.RecorderState.StoppedState)       # put away: the next recording starts clean
        self.failed.emit(self.library.app.t["voice_failed"])

    # ---- listening ---------------------------------------------------------------------------------------
    @staticmethod
    def _plain(file):
        return {k: (v.toVariant() if hasattr(v, "toVariant") else v) for k, v in dict(file or {}).items()}

    def _cached(self, file):
        """The file of a message in the cache (downloaded or ours), or None; and where it would go."""
        if file.get("local"):                     # ours, still on its way: the recording itself
            path = Path(QUrl(file["local"]).toLocalFile())
            return (path if path.exists() else None), path
        ext = str(file.get("name") or "").rpartition(".")[2] or "ogg"
        local = DIR / f"{file.get('id')}.{ext}"
        return (local if local.exists() and local.stat().st_size > 0 else None), local

    def _download(self, purpose, key, file):
        """The file in the cache, then _local(purpose, key, path) (in a thread: the cloud is not waited for)."""
        found, local = self._cached(file)
        if found is not None:
            self._local.emit(purpose, key, str(found))
            return
        talk = self.library.talk()
        if talk is None or not file.get("path"):
            self._local.emit(purpose, key, "")
            return

        def work():
            url = f"/remote.php/dav/files/{urllib.parse.quote(talk.user)}/{urllib.parse.quote(file['path'].lstrip('/'))}"
            return str(local) if talk.download(talk.server + url, local) == 200 and local.stat().st_size else ""
        threading.Thread(target=lambda: self._local.emit(purpose, key, work()), daemon=True).start()

    def _on_local(self, purpose, key, path):
        if purpose == "play":
            self._play_file(key, path)
        elif purpose == "wave":
            if path:
                self._decode_next(key, path)
            else:                              # offline: its bars stay flat, asked again later
                self._waves.pop(key, None)
                self._wave_failed[key] = time.time()
        elif purpose == "text":
            self._send_text(key, path)

    def _row_info(self, key):
        """Who sent the message `key` and where (the mini player shows it in another conversation)."""
        model = self.library.model
        row = model.get(model.indexOf(key)) if model is not None and hasattr(model, "indexOf") else {}
        room = self.library.room or {}
        return {"key": key, "room": self.library.current or "", "roomName": str(room.get("name") or ""),
                "author": str((row or {}).get("name") or "")}

    @Slot(str, "QVariantMap")
    def play(self, key, file):
        """Play (or pause) the voice message `key`, its file as the message gives it (id, path, name)."""
        if not self._available:
            return
        if key == self._playing and self._player is not None:
            self.toggle_play()
            return
        file = self._plain(file)
        self._now = self._row_info(key) if key != "review" else {"key": key}
        self._now["file"] = file
        found, _ = self._cached(file)
        if found is not None:
            self._play_file(key, str(found))
            return
        if not file.get("path"):
            return
        self._loading = key
        self.changed.emit()
        self._download("play", key, file)

    @Slot()
    def toggle_play(self):
        """Pause what plays, or go on (the mini player, the button of the message)."""
        if self._player is None or not self._playing:
            return
        from PySide6.QtMultimedia import QMediaPlayer
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
            self._timer.stop()
        else:
            self._player.play()
            self._timer.start()
        self.changed.emit()

    @Slot(str, "QVariantMap", float)
    def seek(self, key, file, fraction):
        """A click on a waveform: playback from there (and it starts when it was not playing)."""
        fraction = max(0.0, min(1.0, float(fraction)))
        if key == self._playing and self._player is not None and self._player.duration() > 0:
            self._player.setPosition(int(self._player.duration() * fraction))
            from PySide6.QtMultimedia import QMediaPlayer
            if self._player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
                self.toggle_play()
            self.tick.emit()
            return
        self._seek_to = fraction
        self.play(key, file)

    @Slot()
    def cycle_speed(self):
        """1× → 1.5× → 2× → 1× (kept for the next ones)."""
        now = self.speed
        value = SPEEDS[(SPEEDS.index(now) + 1) % len(SPEEDS)] if now in SPEEDS else 1.0
        self.library.app.setPref("voice_speed", value)
        if self._player is not None:
            self._player.setPlaybackRate(value)
        self.changed.emit()

    def _play_file(self, key, path):
        if self._loading == key:
            self._loading = ""
        if not path:
            self._seek_to = -1.0
            self.changed.emit()
            self.failed.emit(self.library.app.t["voice_unavailable"])
            return
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._output = QAudioOutput(self)
            self._player.setAudioOutput(self._output)
            self._player.mediaStatusChanged.connect(self._media_status)
        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.setPlaybackRate(self.speed)
        self._player.play()
        self._playing = key
        self._timer.start()
        self.changed.emit()
        if key != "review":
            self._want_wave(key, path)

    def _media_status(self, status):
        from PySide6.QtMultimedia import QMediaPlayer
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia) and self._seek_to >= 0:
            if self._player.duration() > 0:
                self._player.setPosition(int(self._player.duration() * self._seek_to))
                self._seek_to = -1.0
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            ended = self._playing
            self.stop_playing()
            self._play_next(ended)

    def _play_next(self, key):
        """The voice message after this one plays on its own (WhatsApp-like): the next message of the open
        conversation when it is a voice message too, nothing else in between."""
        if not key or key == "review" or self._now.get("room") != self.library.current:
            return
        model = self.library.model
        if model is None:
            return
        i = model.indexOf(key)
        if i < 0:
            return
        for j in range(i + 1, model.rowCount()):
            row = model.get(j)
            if row.get("system") or row.get("deleted"):
                continue
            if row.get("voice") and row.get("files"):
                QTimer.singleShot(350, lambda: self.play(row["key"], row["files"][0]))
            return

    @Slot()
    def stop_playing(self):
        if self._player is not None:
            self._player.stop()
        self._playing = ""
        self._seek_to = -1.0
        self._timer.stop()
        self.changed.emit()

    # ---- waveforms: each voice message's own peaks -------------------------------------------------------
    @Slot(str, "QVariantMap", result="QVariantMap")
    def wave(self, key, file):
        """{peaks: [0..1] * BARS, ms} of a voice message, {} until read (then wavesChanged): the file is fetched
        (it is small, and listening is then at once) and decoded once, its peaks kept in the cache."""
        if key in self._waves:
            return self._waves[key]
        file = self._plain(file)
        if not self._available or not file or time.time() - self._wave_failed.get(key, 0) < 60:
            return {}
        _, local = self._cached(file)
        saved = local.with_name(local.name + ".wave.json")
        try:
            got = json.loads(saved.read_text(encoding="utf-8"))
            if isinstance(got, dict) and len(got.get("peaks") or []) == BARS:
                self._waves[key] = got
                return got
        except (OSError, ValueError):
            pass
        self._waves[key] = {}                    # asked once
        self._download("wave", key, file)
        return {}

    def _want_wave(self, key, path):
        if key not in self._waves:
            self._waves[key] = {}
            self._decode_next(key, path)

    def _decode_next(self, key="", path=""):
        if key and path:
            self._wave_wanted.append((key, path))
        if self._wave_busy or not self._wave_wanted:
            return
        key, path = self._wave_wanted.pop(0)
        from PySide6.QtMultimedia import QAudioDecoder
        self._wave_busy = key
        self._levels = []
        self._decoder = QAudioDecoder(self)
        self._wave_ms = 0
        # its length: said while decoding (it falls back to -1 once finished)
        self._decoder.durationChanged.connect(lambda ms: setattr(self, "_wave_ms", max(self._wave_ms, int(ms))))
        self._decoder.bufferReady.connect(self._on_buffer)
        self._decoder.finished.connect(lambda: self._wave_done(path))
        self._decoder.error.connect(lambda *_: self._wave_done(path, failed=True))
        self._decoder.setSource(QUrl.fromLocalFile(path))
        self._decoder.start()

    def _on_buffer(self):
        from PySide6.QtMultimedia import QAudioFormat
        buf = self._decoder.read()
        if not buf.isValid():
            return
        fmt = buf.format()
        kind = {QAudioFormat.SampleFormat.Int16: ("h", 32768.0), QAudioFormat.SampleFormat.Int32: ("i", 2147483648.0),
                QAudioFormat.SampleFormat.Float: ("f", 1.0)}.get(fmt.sampleFormat())
        if kind is None:
            return
        samples = array.array(kind[0])
        raw = bytes(buf.constData())
        raw = raw[:len(raw) - len(raw) % samples.itemsize]
        samples.frombytes(raw)
        step = max(1, int(fmt.sampleRate() * max(1, fmt.channelCount()) * 0.02))   # 20 ms
        for i in range(0, len(samples), step):
            chunk = samples[i:i + step]
            self._levels.append(max(max(chunk), -min(chunk)) / kind[1])

    def _wave_done(self, path, failed=False):
        key = self._wave_busy
        if not key:
            return
        decoder, self._decoder = self._decoder, None
        if decoder is not None:
            decoder.stop()
            decoder.deleteLater()
        levels, self._levels = self._levels, []
        ms = self._wave_ms if self._wave_ms > 0 else len(levels) * 20      # a level every 20 ms
        self._wave_busy = ""
        if levels and not failed:
            n = len(levels)
            peaks = [max(levels[int(b * n / BARS):max(int(b * n / BARS) + 1, int((b + 1) * n / BARS))] or [0]) for b in range(BARS)]
            top = max(peaks) or 1.0
            # a soft curve: quiet words still show, a shout does not flatten the rest
            peaks = [round(0.12 + 0.88 * math.sqrt(p / top), 3) for p in peaks]
            got = {"peaks": peaks, "ms": int(ms)}
            self._waves[key] = got
            try:
                Path(path + ".wave.json").write_text(json.dumps(got), encoding="utf-8")
            except OSError:
                pass
            self._wave_rev += 1
            self.wavesChanged.emit()
        QTimer.singleShot(0, self._decode_next)

    # ---- « Texte »: what a voice message or a capsule says, by Ornis --------------------------------------
    @Slot(str, result=str)
    def transcript(self, key):
        return self._texts.get(key, "")

    @Slot(str, result=bool)
    def transcribing(self, key):
        return key in self._text_busy

    @Slot(str, result=str)
    def transcriptError(self, key):
        return self._text_error.get(key, "")

    @Slot(str, "QVariantMap")
    def transcribe(self, key, file):
        """Ask Ornis for the text of a voice message or a video capsule (one click: counted in the Ornis limit)."""
        if key in self._texts or key in self._text_busy:
            return
        self._text_busy.add(key)
        self._text_error.pop(key, None)
        self._text_rev += 1
        self.textsChanged.emit()
        self._download("text", key, self._plain(file))

    def _send_text(self, key, path):
        talk = self.library.talk()
        if not path or talk is None:
            self._transcribed.emit(key, "", self.library.app.t["voice_unavailable"])
            return
        mime = {"mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg", "m4a": "audio/mp4", "aac": "audio/aac",
                "mp4": "video/mp4", "webm": "video/webm", "flac": "audio/flac"}.get(path.rpartition(".")[2].lower(), "audio/mpeg")
        t = self.library.app.t

        def work():
            import ornis_chat  # noqa: PLC0415 - the cloud's /ornis/transcribe, as Ornis's dictation
            try:
                data = Path(path).read_bytes()
                text = ornis_chat.Chat(talk.server, talk.user, talk.password).transcribe(data, mime)
                return text, ("" if text else t["voice_text_empty"])
            except ornis_chat.Error as e:
                return "", t["voice_text_quota"] if getattr(e, "code", 0) == 429 else t["voice_text_failed"]
            except Exception:  # noqa: BLE001 - a network failure: said, never more
                return "", t["voice_text_failed"]
        threading.Thread(target=lambda: self._transcribed.emit(key, *work()), daemon=True).start()

    def _on_transcribed(self, key, text, problem):
        self._text_busy.discard(key)
        if text:
            self._texts[key] = text
        else:
            self._text_error[key] = problem
        self._text_rev += 1
        self.textsChanged.emit()

    # ---- async video & screen capsules (up to 2 min) ------------------------------------------------------
    def _cleanup_video(self):
        if self._camera is not None:
            self._camera.stop()
            self._camera.deleteLater()
            self._camera = None
        if self._screen is not None:
            self._screen.setActive(False)
            self._screen.deleteLater()
            self._screen = None
        if self._recorder is not None:
            self._recorder.deleteLater()
            self._recorder = None
        if self._input is not None:
            self._input.deleteLater()
            self._input = None
        if self._session is not None:
            self._session.deleteLater()
            self._session = None

    def _finish_video(self):
        pending = self._pending_video
        if pending is None:
            return
        self._pending_video = None
        send, path = pending
        self._cleanup_video()
        if send and path and path.is_file() and path.stat().st_size > 0:
            self.recordedVideo.emit(str(path), self._where)
        elif path:
            path.unlink(missing_ok=True)

    def _on_recorder_state(self, state):
        from PySide6.QtMultimedia import QMediaRecorder
        if state == QMediaRecorder.RecorderState.StoppedState and self._pending_video is not None:
            self._finish_video()

    def _on_video_error(self, _err, message=""):
        self._recording_video = False
        self._recording_mode = ""
        self._timer.stop()
        self._pending_video = (False, self._path)
        self._path = None
        self.changed.emit()
        self._finish_video()
        self.failed.emit(message or self.library.app.t.get("video_no_cam", "Capture failed"))

    def _start_video_session(self, mode, setup_fn):
        if not self._available or self._recording or self._recording_video:
            return
        from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder
        DIR.mkdir(parents=True, exist_ok=True)
        self._path = DIR / f"capsule-{mode}-{int(time.time() * 1000)}.mp4"
        self._session = QMediaCaptureSession(self)
        setup_fn(self._session)
        if not QMediaDevices.defaultAudioInput().isNull():
            self._input = QAudioInput(QMediaDevices.defaultAudioInput(), self)
            self._session.setAudioInput(self._input)
        self._recorder = QMediaRecorder(self)
        fmt = QMediaFormat(QMediaFormat.FileFormat.MPEG4)
        vcodecs = fmt.supportedVideoCodecs(QMediaFormat.ConversionMode.Encode)
        if QMediaFormat.VideoCodec.H264 in vcodecs:
            fmt.setVideoCodec(QMediaFormat.VideoCodec.H264)
        elif vcodecs:
            fmt.setVideoCodec(vcodecs[0])
        acodecs = fmt.supportedAudioCodecs(QMediaFormat.ConversionMode.Encode)
        if QMediaFormat.AudioCodec.AAC in acodecs:
            fmt.setAudioCodec(QMediaFormat.AudioCodec.AAC)
        elif acodecs:
            fmt.setAudioCodec(acodecs[0])
        self._recorder.setMediaFormat(fmt)
        self._recorder.setOutputLocation(QUrl.fromLocalFile(str(self._path)))
        self._recorder.recorderStateChanged.connect(self._on_recorder_state)
        self._recorder.errorOccurred.connect(self._on_video_error)
        self._session.setRecorder(self._recorder)
        self._where = self.library.current
        self._recording_video = True
        self._recording_mode = mode
        self._started = time.time()
        self._timer.start()
        self.changed.emit()
        if self._camera is not None and not self._camera.isActive():
            def on_cam_active(active):
                if active and self._recording_video and self._recorder is not None and self._recorder.recorderState() == QMediaRecorder.RecorderState.StoppedState:
                    self._started = time.time()
                    self._recorder.record()
            self._camera.activeChanged.connect(on_cam_active)
            self._camera.start()
        else:
            self._recorder.record()

    @Slot()
    def recordVideo(self):
        from PySide6.QtCore import QCameraPermission, QCoreApplication, Qt
        from PySide6.QtMultimedia import QCamera, QMediaDevices
        app = QCoreApplication.instance()
        def start_cam():
            cams = QMediaDevices.videoInputs()
            if not cams:
                self.failed.emit(self.library.app.t["video_no_cam"])
                return
            def setup(session):
                self._camera = QCamera(cams[0], self)
                self._camera.errorOccurred.connect(self._on_video_error)
                session.setCamera(self._camera)
            self._start_video_session("camera", setup)
        if app is not None and hasattr(app, "requestPermission"):
            perm = QCameraPermission()
            if app.checkPermission(perm) != Qt.PermissionStatus.Granted:
                app.requestPermission(perm, self, lambda p: start_cam() if p.status() == Qt.PermissionStatus.Granted else self.failed.emit(self.library.app.t["video_no_cam"]))
                return
        start_cam()

    @Slot(int)
    def recordScreen(self, index=-1):
        """Record the screen chosen (ScreenPicker: always asked and confirmed); -1 = the main one."""
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtMultimedia import QScreenCapture
        screens = QGuiApplication.screens()
        screen = screens[index] if 0 <= index < len(screens) else QGuiApplication.primaryScreen()
        if not hasattr(QScreenCapture, "setScreen") or screen is None:
            return
        if not system_screen_access(request=True):
            self.failed.emit(self.library.app.t["screen_denied"])
            return

        def setup(session):
            self._screen = QScreenCapture(self)
            self._screen.setScreen(screen)
            self._screen.errorOccurred.connect(self._on_video_error)
            session.setScreenCapture(self._screen)
            self._screen.setActive(True)
        self._start_video_session("screen", setup)

    @Slot(bool)
    def stop_video(self, send=True):
        if not self._recording_video:
            return
        from PySide6.QtMultimedia import QMediaRecorder
        self._recording_video = False
        self._recording_mode = ""
        self._timer.stop()
        path = self._path
        self._path = None
        self._pending_video = (bool(send), path)
        self.changed.emit()
        if self._recorder is not None and self._recorder.recorderState() != QMediaRecorder.RecorderState.StoppedState:
            self._recorder.stop()
            QTimer.singleShot(1500, self._finish_video)
        else:
            self._finish_video()

    # ---- videos of the conversation: fetched once (cache), a poster frame and the size read here ------------
    # The cloud makes no preview of a video (no ffmpeg there): the first real frame is taken here, by a silent
    # QMediaPlayer into a QVideoSink, saved beside the file (vid-<id>.jpg + .json {w, h, ms}). A card asks as soon as
    # it is shown (prepareVideo): the poster comes in a moment, and a click plays at once.
    VIDEO_ALONE = 60 * 1024 * 1024      # a video heavier than that is only fetched once asked for (a click)

    @Slot(str, str, str, str, str)
    @Slot(str, str, str, str, str, float, bool)
    def prepareVideo(self, key, file_id, remote_path, name, local, size=0, asked=True):
        """videoPrepared(key, url, poster, info) once the video is here, with its poster; url "" = failed. asked: by a
        click; not (the card is only shown), a heavy one waits for it."""
        if not key:
            return
        if local:
            path = Path(QUrl(local).toLocalFile() if local.startswith("file:") else local)
            self._video_here(key, path)
            return
        ext = Path(name or "video.mp4").suffix or ".mp4"
        path = DIR / f"vid-{file_id}{ext}"
        if path.is_file() and path.stat().st_size > 0:
            self._video_here(key, path)
            return
        if not asked and size > self.VIDEO_ALONE:
            return
        talk = self.library.talk()
        if talk is None or not file_id or not remote_path:
            self.videoPrepared.emit(key, "", "", {})
            return
        if key in self._video_fetching:
            return
        self._video_fetching.add(key)

        def work():
            url = f"/remote.php/dav/files/{urllib.parse.quote(talk.user)}/{urllib.parse.quote(remote_path.lstrip('/'))}"
            return str(path) if talk.download(talk.server + url, path) == 200 and path.stat().st_size else ""
        threading.Thread(target=lambda: self._videoFetched.emit(key, work()), daemon=True).start()

    def _on_video_fetched(self, key, path):
        self._video_fetching.discard(key)
        if not path:
            self.videoPrepared.emit(key, "", "", {})
            return
        self._video_here(key, Path(path))

    def _video_here(self, key, path):
        if not path.is_file():
            self.videoPrepared.emit(key, "", "", {})
            return
        url = QUrl.fromLocalFile(str(path)).toString()
        poster, meta = path.with_suffix(".jpg"), path.with_suffix(".json")
        if poster.is_file() and meta.is_file():
            try:
                info = json.loads(meta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                info = {}
            self.videoPrepared.emit(key, url, QUrl.fromLocalFile(str(poster)).toString(), info)
            return
        self.videoPrepared.emit(key, url, "", {})        # playable now; the poster follows
        if not self._available:
            return
        if (key, path) not in self._poster_wanted and self._poster_busy != key:
            self._poster_wanted.append((key, path))
        if not self._poster_busy:
            self._poster_next()

    def _poster_next(self):
        if self._poster_busy or not self._poster_wanted:
            return
        key, path = self._poster_wanted.pop(0)
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        self._poster_busy = key
        player = QMediaPlayer(self)
        sink = QVideoSink(self)
        player.setVideoSink(sink)          # no audio output: silent
        done = [False]

        def finish(image=None):
            if done[0]:
                return
            done[0] = True
            info = {}
            if image is not None and not image.isNull():
                info = {"w": image.width(), "h": image.height(), "ms": max(0, int(player.duration()))}
                small = image.scaled(960, 960, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) \
                    if max(image.width(), image.height()) > 960 else image
                try:
                    small.save(str(path.with_suffix(".jpg")), "JPG", 82)
                    path.with_suffix(".json").write_text(json.dumps(info), encoding="utf-8")
                except OSError:
                    pass
            player.stop()
            player.deleteLater()
            sink.deleteLater()
            self._poster_busy = ""
            if info:
                self.videoPrepared.emit(key, QUrl.fromLocalFile(str(path)).toString(),
                                        QUrl.fromLocalFile(str(path.with_suffix(".jpg"))).toString(), info)
            QTimer.singleShot(0, self._poster_next)

        def frame(f):
            if done[0] or not f.isValid():
                return
            # not the very first frame: a camera starts dark; half a second in (or what there is of a short clip)
            if player.position() < min(500, max(0, player.duration() // 3)):
                return
            image = f.toImage()
            if not image.isNull():
                finish(image)

        sink.videoFrameChanged.connect(frame)
        player.errorOccurred.connect(lambda *_: finish())
        player.mediaStatusChanged.connect(lambda st: finish() if st in (QMediaPlayer.MediaStatus.InvalidMedia, QMediaPlayer.MediaStatus.EndOfMedia) else None)
        QTimer.singleShot(8000, finish)
        player.setSource(QUrl.fromLocalFile(str(path)))
        player.play()

    # ---- the screen to record (a capsule): chosen and confirmed, never the first one silently ---------------
    @Slot(result="QVariantList")
    def screens(self):
        """The screens of this computer: name, size, a picture of each (when the system lets us take one)."""
        from PySide6.QtGui import QGuiApplication
        out = []
        DIR.mkdir(parents=True, exist_ok=True)
        for i, screen in enumerate(QGuiApplication.screens()):
            g = screen.geometry()
            ratio = screen.devicePixelRatio()
            thumb = ""
            try:
                shot = screen.grabWindow(0)
                if not shot.isNull() and not _all_dark(shot.toImage()):
                    f = DIR / f"screen-{i}.jpg"
                    shot.scaled(480, 300, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation).save(str(f), "JPG", 80)
                    thumb = QUrl.fromLocalFile(str(f)).toString() + f"?t={int(time.time() * 1000)}"
            except Exception:  # noqa: BLE001 - Wayland or a refusal: the screen without its picture
                pass
            out.append({"index": i, "name": screen.name() or "", "model": screen.model() or "",
                        "w": int(g.width() * ratio), "h": int(g.height() * ratio),
                        "primary": screen == QGuiApplication.primaryScreen(), "thumb": thumb})
        return out

    @Slot(result=bool)
    def screenAccess(self):
        """macOS: may this app capture the screen (Réglages › Confidentialité › Enregistrement de l'écran)?
        Asks the system once when not yet (it adds Plume to that list). Elsewhere: always yes."""
        return system_screen_access(request=True)

    @Slot()
    def openScreenSettings(self):
        if sys.platform == "darwin":
            subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"])
