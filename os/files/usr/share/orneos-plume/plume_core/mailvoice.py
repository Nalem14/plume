"""The voice in Courrier, as in Orneos Mail in the browser (inbox-voice.js): records until « Terminer », cut at the
silences so that the words appear while one speaks. Each piece goes to Ornis's dictation (the cloud, Voxtral) and is
never written to the disk; a piece that failed stays in memory until it is written (« Réessayer ») or thrown away, and
the words already there are never lost.

Without QtMultimedia, `available` is false and no microphone is shown.
"""
import array
import io
import threading
import time
import wave

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

MAX_SECONDS = 5 * 60            # a mail, not a meeting
HEARD = 0.05                    # louder than this: someone speaks
QUIET_MS = 650                  # a silence that ends a sentence
PIECE_MS, LONGEST_MS = 5000, 45000


def mono16(data, channels, sample):
    """The samples of a microphone (bytes) as 16-bit mono; sample: "i16", "i32", "f32" or "u8" """
    if sample == "i16":
        found = array.array("h", data[:len(data) // 2 * 2])
        return found if channels == 1 else array.array("h", found[::channels])
    if sample == "f32":
        found = array.array("f", data[:len(data) // 4 * 4])[::channels]
        return array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in found))
    if sample == "i32":
        return array.array("h", (v >> 16 for v in array.array("i", data[:len(data) // 4 * 4])[::channels]))
    return array.array("h", ((v - 128) << 8 for v in data[::channels]))


def wav(samples, rate):
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())
    return out.getvalue()


class Voice(QObject):
    changed = Signal()
    tick = Signal()
    levelChanged = Signal()
    done = Signal(str)                  # all that was said
    failed = Signal(str, "QVariant")    # kind (mic, nomic, silence, long, quota, busy, offline, session, failed), until
    _wrote = Signal(int, int, str, object)

    def __init__(self, transcribe, parent=None):
        """transcribe(data, mime) → str, in a thread; raises something with .kind and .until"""
        super().__init__(parent)
        self._transcribe = transcribe
        try:
            from PySide6 import QtMultimedia  # noqa: F401, PLC0415
            self._available = True
        except ImportError:
            self._available = False
        self._source = self._stream = None
        self._state = ""                # "", recording, writing
        self._names = []                # said perhaps (the people written to): heard better
        self._turn = 0                  # one recording; what comes back from an older one is dropped
        self._wrote.connect(self._on_wrote)
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._on_tick)
        self._reset()

    def _reset(self):
        self._parts, self._sounds, self._waiting = [], [], 0
        self._piece, self._heard, self._quiet, self._any = array.array("h"), False, 0.0, False
        self._level, self._started, self._why = 0.0, 0.0, None
        self._rate, self._channels, self._sample = 16000, 1, "i16"

    @Property(bool, constant=True)
    def available(self):
        return self._available

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def words(self):
        return " ".join(" ".join(p for p in self._parts if p).split())

    @Property(int, notify=tick)
    def elapsed(self):
        return int(time.monotonic() - self._started) if self._state == "recording" else 0

    @Property(float, notify=levelChanged)
    def level(self):
        return self._level

    @Property("QVariantList", notify=changed)
    def names(self):
        return self._names

    @names.setter
    def names(self, value):
        value = value.toVariant() if hasattr(value, "toVariant") else value
        self._names = [str(n) for n in value or [] if n]

    def _set(self, state):
        self._state = state
        self.changed.emit()

    # ---- recording ------------------------------------------------------------------------------------------
    @Slot()
    def start(self):
        self.cancel()
        self._reset()
        self._turn += 1
        if not self._available or not self._open():
            self.failed.emit("nomic", None)
            return
        self._started = time.monotonic()
        self._timer.start()
        self._set("recording")

    def _open(self):
        """The microphone, in 16 kHz mono when it can, else as it is (the cloud reads any rate)"""
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices  # noqa: PLC0415
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return False
        kinds = {QAudioFormat.SampleFormat.Int16: "i16", QAudioFormat.SampleFormat.Int32: "i32",
                 QAudioFormat.SampleFormat.Float: "f32", QAudioFormat.SampleFormat.UInt8: "u8"}
        fmt = QAudioFormat()
        fmt.setSampleRate(16000)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        if not device.isFormatSupported(fmt):
            fmt = device.preferredFormat()
        if fmt.sampleFormat() not in kinds or not fmt.sampleRate():
            return False
        self._rate, self._channels, self._sample = fmt.sampleRate(), max(1, fmt.channelCount()), kinds[fmt.sampleFormat()]
        self._source = QAudioSource(device, fmt, self)
        self._source.setBufferSize(max(2560, fmt.bytesForDuration(200000)))
        self._stream = self._source.start()
        if self._stream is None:
            self._shut()
            return False
        self._stream.readyRead.connect(self._read)
        return True

    def _shut(self):
        source, self._source, self._stream = self._source, None, None
        self._timer.stop()
        if source is not None:
            source.stop()
            source.deleteLater()
        self._level = 0.0
        self.levelChanged.emit()

    def _read(self):
        if self._stream is not None and self._state == "recording":
            self.feed(bytes(self._stream.readAll().data()))

    def feed(self, data):
        """What the microphone just gave"""
        samples = mono16(data, self._channels, self._sample)
        if not samples:
            return
        loud = max(max(samples), -min(samples)) / 32768
        self._any = self._any or loud > 0
        ms = len(samples) * 1000 / self._rate
        self._piece.extend(samples)
        if loud > HEARD:
            self._heard, self._quiet = True, 0.0
        else:
            self._quiet += ms
        self._level = min(1.0, loud * 1.8)
        self.levelChanged.emit()
        length = len(self._piece) * 1000 / self._rate
        if self._heard and self._quiet > QUIET_MS and length > PIECE_MS or length > LONGEST_MS:
            self._cut()

    def _cut(self):
        """This piece is written while the next one is recorded; one without a word said is not sent"""
        piece, heard = self._piece, self._heard
        self._piece, self._heard, self._quiet = array.array("h"), False, 0.0
        if heard:
            self._parts.append("")
            self._sounds.append(wav(piece, self._rate))
            self._write(len(self._parts) - 1)

    def _on_tick(self):
        if self._state == "recording" and time.monotonic() - self._started >= MAX_SECONDS:
            self.stop()
        self.tick.emit()

    # ---- writing ----------------------------------------------------------------------------------------------
    def _write(self, index):
        self._waiting += 1
        turn, sound = self._turn, self._sounds[index]

        def work():
            said, why = "", None
            try:
                said = self._transcribe(sound, "audio/wav")
            except Exception as error:  # noqa: BLE001
                why = error
            try:
                self._wrote.emit(turn, index, said or "", why)
            except RuntimeError:                # Plume closed meanwhile
                pass
        threading.Thread(target=work, daemon=True, name="plume-mail-voice").start()

    def _on_wrote(self, turn, index, said, why):
        if turn != self._turn:
            return
        self._waiting -= 1
        if why is None:
            self._parts[index], self._sounds[index] = said.strip(), None
        else:
            self._why = why
        self.changed.emit()
        self._settle()

    def _settle(self):
        if self._state != "writing" or self._waiting:
            return
        words, why, self._why = self.words, self._why, None
        if why is None:
            self._sounds = []
        self._set("")
        if why is not None:
            self.failed.emit(getattr(why, "kind", "failed"), getattr(why, "until", None))
        elif words:
            self.done.emit(words)
        else:
            # digital silence, not one sound: the system keeps the microphone from Plume without saying so
            self.failed.emit("silence" if self._any else "mic", None)

    @Slot()
    def stop(self):
        """« Terminer »: the last words are written, then done(text)"""
        if self._state != "recording":
            return
        self._shut()
        self._cut()
        self._set("writing")
        self._settle()

    @Slot()
    def retry(self):
        """The pieces that were not written, from the same sound (else a new recording)"""
        left = [i for i, sound in enumerate(self._sounds) if sound is not None]
        if self._state or not left:
            if not self._state:
                self.start()
            return
        self._set("writing")
        for index in left:
            self._write(index)

    @Slot()
    def cancel(self):
        """Nothing kept, nothing said"""
        self._turn += 1
        if self._source is not None:
            self._shut()
        self._waiting = 0
        self._sounds = []
        if self._state:
            self._set("")
