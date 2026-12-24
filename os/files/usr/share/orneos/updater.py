"""Plume updates itself (Windows, macOS, AppImage; a newer .deb or .rpm is offered to the system's installer).

At start, every 6 hours, when the window comes back after 2 hours, or from « Rechercher les mises à jour » in the
settings (checkNow: what it finds is told, « à jour » included), Plume asks orneos.eu for the release of its channel (stable or unstable): version,
file, size, SHA-256 and an Ed25519 signature of "plume|<package>|<version>|<sha256>". The file is downloaded in the
background and kept only if both match: the binaries are not signed by Apple or Microsoft, this signature (key in
private/clients/plume-ed25519.key, public half below) is what says the file comes from Orneos. It then goes in, whichever
comes first:
- « Restart to update » (a pill at the top right of the window: Plume's windows go, a small window with the logo turning
  says it is being installed, Plume starts again);
- Plume closed to the tray for QUIET seconds with nothing under way (`away`, given by plume.py): unseen, back in the tray;
- Plume quits (never while Windows shuts down);
- Plume starts (install_at_launch): what was downloaded is kept with its signature (pending.json), and goes in before
  the window opens, so nobody is asked again the next morning.
One update, not two: a version that waits does not stop the checks, a newer one takes its place, and the site is asked
once more right before installing (_freshen). If the newest would take too long to come, the one waiting goes in. A
release taken back by the site is dropped. An automatic install that fails is tried TRIES times, then only the pill offers it.
How it goes in:
- Windows: the Inno Setup installer per user (no administrator), Plume started again on /RELAUNCH; its progress
  window shows (/SILENT) when asked for, nothing when Plume quits with an update waiting (/VERYSILENT);
- macOS: Plume.app taken out of the DMG, swapped in by a small script once Plume has quit, started again;
- AppImage: the file replaced in place (rename), started again;
- .deb, .rpm: handed to the system's software installer (it asks for the administrator password itself).
A version is never replaced by an older one: going back means publishing a newer one.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from base64 import b64decode
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

import system

FEED = os.environ.get("PLUME_UPDATE_FEED") or "https://orneos.eu/updates/plume"
# the public half of private/clients/plume-ed25519.key (PLUME_UPDATE_KEY: the tests' own)
PUBLIC_KEY = os.environ.get("PLUME_UPDATE_KEY") or "wlSRVr3CTRogYQRRUVFedQRKOFyvAd/OqvxR8hx0n9Q="
EVERY = 6 * 3600 * 1000
STALE = 2 * 3600                 # back in front after this long without a check: one more
FRESH = 30                       # asked less than this long ago: not asked again before installing
ANSWER = 5                       # before installing, the site has this long to answer (a computer just started has no network)
PATIENCE = 25                    # …and the newest is waited for if it needs less than this,
LIMIT = 45                       # …never longer than this in all
QUIET = 10 * 60                  # in the tray, nothing under way for this long: the update goes in
TRIES = 2                        # automatic installs of the same version
NOTE = "pending.json"            # in FOLDER: the update waiting, its signature, its tries
SPLASH = "updateSplash"          # the objectName of the window shown while the update goes in (it stays)
FOLDER = system.CACHE / "updates"


def package():
    """How this Plume was installed: windows, mac, appimage, deb, rpm, or "" (from the sources, Orneos OS's own)."""
    marker = system.SHARE / "orneos" / "package"          # written by the .deb and the .rpm
    try:
        written = marker.read_text(encoding="utf-8").strip()
    except OSError:
        written = ""
    if written in ("deb", "rpm"):
        return written
    if not system.FROZEN:
        return ""
    if system.WINDOWS:
        return "windows"
    if system.MACOS:
        return "mac"
    return "appimage" if os.environ.get("APPIMAGE") else ""


def newer(candidate, current):
    def parts(version):
        return [int(p) for p in str(version).split("-")[0].split(".") if p.isdigit()]
    return parts(candidate) > parts(current)


def verify(message: bytes, signature: str) -> bool:
    """The Ed25519 signature of the release, with the public key Plume carries."""
    try:
        from cryptography.exceptions import InvalidSignature  # noqa: PLC0415 - in Plume's packages
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey  # noqa: PLC0415
        key = Ed25519PublicKey.from_public_bytes(b64decode(PUBLIC_KEY))
        key.verify(b64decode(signature), message)
        return True
    except (ImportError, ValueError, InvalidSignature):
        return False
    except Exception:  # noqa: BLE001 - a malformed key or signature is a refusal, never a crash
        return False


def signed_text(kind, version, sha256):
    return f"plume|{kind}|{version}|{sha256}".encode()


def sound(path, sha256):
    """The file on the disk is still the one that was signed."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as kept:
            while chunk := kept.read(1 << 20):
                digest.update(chunk)
    except OSError:
        return False
    return digest.hexdigest() == str(sha256).lower()


def discard(path):
    """Gone, or later: Windows holds an installer that is still running."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def session_ending():
    """Windows is shutting down or the user is signing out (SM_SHUTTINGDOWN)."""
    try:
        import ctypes  # noqa: PLC0415
        return bool(ctypes.windll.user32.GetSystemMetrics(0x2000))
    except (AttributeError, OSError):
        return False


class Updater(QObject):
    """For QML: state "" | "downloading" | "ready" | "installing" | "restarting" | "error", the version waiting, and installNow().
    status: what a check asked for found ("" | "checking" | "uptodate" | "failed"), progress: the download (0..1)."""
    changed = Signal()
    progressChanged = Signal()
    _update = Signal(str, str)
    _installed = Signal(bool)
    _told = Signal(str)
    _moved = Signal(float)
    _freshened = Signal(object)

    def __init__(self, version, channel="stable"):
        super().__init__()
        self._current = version
        self._channel = channel
        self._kind = package()
        self._state, self._version, self._file = "", "", None
        self._status, self._progress, self._last, self._hidden = "", 0.0, 0.0, []
        self._busy = threading.Lock()            # one check or download at a time
        self._files = threading.Lock()           # the file waiting: replaced, or being installed
        self._asking, self._hurry, self._fetching = False, 0.0, False
        self._job = None                         # the install under way: {shown, background, idle, auto, gone}
        self._seen = True                        # it shows (the splash), or happens unseen
        self._quiet_since = 0.0
        self.away = None                         # () → bool: nobody looks at Plume and nothing runs in it (plume.py)
        self._pending = self._kept() if self._kind else {}
        self._update.connect(self._arrived)
        self._freshened.connect(self._go_in)
        self._installed.connect(self._after_install)
        self._told.connect(self._set_status)
        self._moved.connect(self._set_progress)
        self._timer = QTimer(self)
        self._timer.setInterval(EVERY)
        self._timer.timeout.connect(self.check)
        if self._kind:
            self._timer.start()
            QTimer.singleShot(20_000, self.check)       # not while Plume opens
        self._watch = QTimer(self)
        self._watch.setInterval(60_000)
        self._watch.timeout.connect(self.look)
        if self.replaces:
            self._watch.start()

    # ---- what was downloaded, kept from one start to the next -------------------------------------------------
    def _kept(self):
        """The update downloaded before Plume stopped ({} once it is in), the rest of the folder swept."""
        kept = system.read_json(FOLDER / NOTE, {})
        if not isinstance(kept, dict) or kept.get("package") != self._kind or not newer(kept.get("version") or "", self._current):
            kept = {}
        name = Path(str(kept.get("file") or "")).name
        if not (name and (FOLDER / name).is_file() and verify(
                signed_text(self._kind, kept["version"], kept.get("sha256") or ""), str(kept.get("signature") or ""))):
            kept.pop("file", None)               # its version and its tries stay
        try:
            for path in list(FOLDER.iterdir()):
                if path.name not in ((NOTE, name) if kept.get("file") else (NOTE,) if kept else ()):
                    discard(path)
        except OSError:
            pass
        return kept

    def _note(self, **fields):
        self._pending = {**self._pending, **fields}
        try:
            FOLDER.mkdir(parents=True, exist_ok=True)
            system.private_write(FOLDER / NOTE, json.dumps(self._pending))
        except OSError:
            pass

    def _restore(self):
        """The update of an earlier start, offered again without downloading it twice."""
        if self._file is None and self._pending.get("file"):
            path = FOLDER / Path(self._pending["file"]).name
            if sound(path, self._pending.get("sha256")):
                self._file = path
                self._update.emit("ready", self._pending["version"])
            else:
                discard(path)
                self._pending.pop("file", None)

    def _arrived(self, state, version):
        """From a check: what it found never hides an install under way."""
        self._apply(self._state if self._state in ("installing", "restarting") else state, version)

    def _apply(self, state, version):
        self._state, self._version = state, version
        self.changed.emit()

    @Property(bool, constant=True)
    def enabled(self):
        return bool(self._kind)

    @Property(bool, constant=True)
    def replaces(self):
        """True when Plume puts the update in itself (restart); a .deb or .rpm goes to the system's installer."""
        return self._kind in ("windows", "mac", "appimage")

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(bool, notify=changed)
    def seen(self):
        """The install under way shows its window (asked for, or at a start with the window)."""
        return self._seen

    @Property(bool, notify=progressChanged)
    def fetching(self):
        """Installing, a newer version is still coming down (progress)."""
        return self._fetching

    @Property(str, notify=changed)
    def status(self):
        return self._status

    @Property(float, notify=progressChanged)
    def progress(self):
        return self._progress

    def _set_status(self, status):
        if status != self._status:
            self._status = status
            self.changed.emit()

    def _set_progress(self, value):
        self._progress = value
        self.progressChanged.emit()

    @Property(str, notify=changed)
    def version(self):
        return self._version

    @Property(str, constant=True)
    def current(self):
        return self._current

    @Property(str, notify=changed)
    def channel(self):
        return self._channel

    @Slot(str)
    def setChannel(self, channel):
        if channel in ("stable", "unstable") and channel != self._channel:
            self._channel = channel
            self.changed.emit()
            self.check()

    @Slot()
    def check(self):
        self._start(False)

    @Slot()
    def checkNow(self):
        """« Rechercher les mises à jour »: the same check, and what it finds is told (« Plume est à jour »)."""
        if self._state == "ready":
            return
        self._set_status("checking")
        if not self._start(True) and self._state != "downloading":
            self._set_status("")

    @Slot()
    def checkIfStale(self):
        """The window back in front: a check when the last one is old (a computer asleep for the night)."""
        if self._last and time.monotonic() - self._last > STALE:
            self._start(False)

    def _start(self, told):
        if not self._kind or self._state in ("installing", "restarting") or self._job or not self._busy.acquire(blocking=False):
            return False
        threading.Thread(target=self._run, args=(told,), daemon=True).start()
        return True

    def _run(self, told):
        try:
            self._restore()
            self._check_and_fetch(told)
        finally:
            self._last = time.monotonic()
            self._busy.release()

    def _ask(self):
        """The release of the channel ({}: nothing newer), None when the site does not answer."""
        query = urllib.parse.urlencode({"package": self._kind, "arch": platform.machine().lower(),
                                        "version": self._current, "channel": self._channel})
        self._asking = True
        try:
            req = urllib.request.Request(f"{FEED}?{query}", headers={"User-Agent": f"Plume/{self._current}"})
            with urllib.request.urlopen(req, timeout=ANSWER if self._hurry else 20) as res:
                release = json.loads(res.read() or b"{}")
            return release if isinstance(release, dict) else {}
        except (urllib.error.URLError, OSError, ValueError):
            return None
        finally:
            self._asking = False

    def _check_and_fetch(self, told=False, job=None):
        say = self._told.emit if told else (lambda status: None)
        release = self._ask()
        if job is not None and job["gone"]:
            return None                                  # it answered too late: the one waiting is going in
        if release is None:
            return say("failed")
        version = str(release.get("version") or "")
        if not version or not newer(version, self._current):
            self._withdraw()
            return say("uptodate")
        sha256, signature, url = str(release.get("sha256") or ""), str(release.get("signature") or ""), str(release.get("url") or "")
        if not verify(signed_text(self._kind, version, sha256), signature) or not url.startswith("https://"):
            return say("failed")
        say("")
        if self._file is not None and self._version_waiting() == version and self._pending.get("sha256", sha256) == sha256:
            return None
        fetched = self._fetch(version, sha256, url, int(release.get("size") or 0))
        if fetched is None:
            if self._file is None:
                self._update.emit("error", version)
            return None
        with self._files:
            tries = self._pending.get("tries", 0) if self._pending.get("version") == version else 0
            self._file = fetched
            self._pending = {}
            self._note(package=self._kind, version=version, file=fetched.name, sha256=sha256, signature=signature, tries=tries)
            for old in list(FOLDER.iterdir()):           # earlier downloads
                if old != fetched and old.name != NOTE:
                    discard(old)
        self._update.emit("ready", version)
        return None

    def _version_waiting(self):
        return str(self._pending.get("version") or self._version)

    def _withdraw(self):
        """The site offers nothing any more: a release taken back never goes in."""
        with self._files:
            if self._file is None:
                return
            discard(self._file)
            self._file, self._pending = None, {}
            discard(FOLDER / NOTE)
        self._update.emit("", "")

    def _fetch(self, version, sha256, url, size):
        """The file, checked, or None. With an update already waiting it comes unseen: the pill stays."""
        self._moved.emit(0.0)
        if self._file is None:
            self._update.emit("downloading", version)
        name = Path(urllib.parse.urlparse(url).path).name
        target = FOLDER / name
        part = target.with_name(name + ".part")
        digest = hashlib.sha256()
        begun = time.monotonic()
        try:
            FOLDER.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"Plume/{self._current}"}),
                                        timeout=ANSWER if self._hurry else 60) as res, open(part, "wb") as out:
                total, done, shown = size or int(res.headers.get("Content-Length") or 0), 0, 0.0
                while chunk := res.read(1 << 17):
                    digest.update(chunk)
                    out.write(chunk)
                    done += len(chunk)
                    self._fetching = bool(self._hurry)
                    if total and done / total - shown >= 0.01:
                        shown = done / total
                        self._moved.emit(min(1.0, shown))
                    if self._too_long(begun, done, total):
                        raise OSError("too long to wait for")
            if digest.hexdigest() != sha256.lower():
                raise OSError("not the signed file")
            os.replace(part, target)
            return target
        except (urllib.error.URLError, OSError, ValueError):
            discard(part)
            return None
        finally:
            self._fetching = False

    def _too_long(self, begun, done, total):
        """Someone waits for the install: the newest only if it is nearly there, else the one already here."""
        if not self._hurry or self._file is None:
            return False
        now = time.monotonic()
        waited = now - self._hurry
        if waited > LIMIT:
            return True
        return waited > 3 and total > 0 and (total - done) > PATIENCE * done / max(now - begun, 0.001)

    # ---- installing ---------------------------------------------------------------------------------------
    @Slot()
    def installNow(self):
        """« Restart to update »: install the newest, start Plume again, quit. On macOS the new Plume.app is copied
        out of the DMG first (seconds): in the background, the window says so instead of freezing."""
        if self._state != "ready":
            return
        if self.replaces:
            # at once: the small window of the update shows (its binding), Plume's windows go
            self._seen = True
            self._apply("installing", self._version)
            QTimer.singleShot(120, self._hide_windows)
        self._begin()

    def due(self):
        """An update downloaded earlier can go in by itself: not one just started (its installer still runs), nor one
        that keeps failing."""
        return bool(self.replaces and self._pending.get("file") and self._pending.get("tries", 0) < TRIES
                    and abs(time.time() - self._pending.get("started", 0)) > 120)

    def install_at_launch(self, background):
        """Before Plume's window: the update that was waiting. True when it is on its way (then _after_install quits,
        or the state leaves « installing »: it did not go in, Plume opens as it is)."""
        if not self.due():
            return False
        self._seen = not background
        self._apply("installing", self._pending["version"])
        self._begin(background=background, auto=True)
        return True

    def look(self):
        """Every minute: Plume in the tray, nothing under way for a while, an update waiting: it goes in unseen."""
        if self._state != "ready" or self._job or not self.due() or self.away is None or not self.away():
            self._quiet_since = 0.0
            return
        now = time.monotonic()
        self._quiet_since = self._quiet_since or now
        if now - self._quiet_since >= QUIET:
            self._quiet_since = 0.0
            self._begin(background=True, auto=True, idle=True)

    def _begin(self, background=False, auto=False, idle=False):
        wanted = {"background": background, "auto": auto, "idle": idle}
        if self._job is not None:                    # asked for while an unseen one was getting ready: that one, shown
            self._job.update(wanted)
            return
        job = self._job = {**wanted, "gone": False}
        self._hurry = time.monotonic()
        threading.Thread(target=self._freshen, args=(job,), daemon=True).start()
        QTimer.singleShot(ANSWER * 1000, lambda: self._asking and self._go_in(job))

    def _freshen(self, job):
        """Published again since the download: the newest goes in, not the one before it."""
        got = self._busy.acquire(timeout=LIMIT + 5)      # a check already under way brings it
        try:
            if got:
                self._restore()
                if not self._last or time.monotonic() - self._last > FRESH:
                    self._check_and_fetch(job=job)
                    self._last = time.monotonic()
        finally:
            if got:
                self._busy.release()
            self._freshened.emit(job)

    def _go_in(self, job):
        if job is not self._job or job["gone"]:
            return
        job["gone"] = True
        self._hurry = 0.0
        if self._file is None or (job["idle"] and not (self.away and self.away())):
            self._job = None                         # taken back by the site, or someone is there again
            if self._state == "installing":
                self._after_install(False)
            return
        self._note(started=int(time.time()), tries=self._pending.get("tries", 0) + (1 if job["auto"] else 0))
        if not self.replaces:
            self._job = None
            self._install(relaunch=True)             # the system's installer takes it (Qt: main thread)
            return
        if job["idle"]:
            self._seen = False
        self._apply("installing", self._version_waiting())

        def work():
            ok = False
            try:
                with self._files:
                    ok = self._install(relaunch=True, shown=self._seen, background=job["background"])
            except OSError:
                pass
            finally:
                self._installed.emit(bool(ok))
        threading.Thread(target=work, daemon=True).start()

    def _hide_windows(self):
        from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
        if not isinstance(QGuiApplication.instance(), QGuiApplication):
            return
        self._hidden = [w for w in QGuiApplication.allWindows() if w.isVisible() and w.objectName() != SPLASH]
        for window in self._hidden:
            window.hide()

    def _after_install(self, ok):
        self._job = None
        if ok:
            from PySide6.QtCore import QCoreApplication  # noqa: PLC0415
            # a moment for the new one to be on its way (the splash says « Redémarrage… »), then out
            self._apply("restarting", self._version)
            QTimer.singleShot(400, QCoreApplication.quit)
        else:
            for window in self._hidden:              # it did not go in: Plume as it was, the pill again
                window.show()
            self._hidden = []
            self._apply("ready" if self._file else "", self._version)
            self._told.emit("failed" if self._file else "uptodate")

    def install_on_quit(self):
        """Plume quits with an update waiting: it goes in now, without starting Plume again. The windows go
        first: the copy out of the DMG (macOS) takes a few seconds. Never while Windows shuts down: the installer
        would be killed halfway; the update is offered again at the next start."""
        if system.WINDOWS and session_ending():
            return
        if self._state == "ready" and self._kind in ("windows", "mac", "appimage"):
            from PySide6.QtGui import QGuiApplication  # noqa: PLC0415
            for window in QGuiApplication.allWindows():
                window.hide()
            self._note(started=int(time.time()))
            try:
                self._install(relaunch=False)
            except OSError:                      # the next start tries again
                pass

    def _install(self, relaunch, shown=False, background=False):
        """background: Plume starts again in the tray, without its window."""
        path = self._file
        if path is None or not path.exists():
            return False
        if self._kind == "windows":
            # asked for: Inno Setup's progress window takes over from ours (the files only go in once Plume is gone)
            args = [str(path), "/SILENT" if shown else "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"]
            if relaunch:
                args.append("/RELAUNCH")
                if background:
                    args.append("/BACKGROUND")
            return system.spawn(args)
        if self._kind == "mac":
            return self._install_mac(path, relaunch, background)
        if self._kind == "appimage":
            current = Path(os.environ["APPIMAGE"])
            fresh = current.with_name(current.name + ".new")
            shutil.copyfile(path, fresh)
            fresh.chmod(0o755)
            os.replace(fresh, current)               # the running one keeps its open file
            if not relaunch:
                return True
            # once this one is gone: it still holds the socket, the new one would hand over to it and leave
            return system.spawn(["/bin/sh", "-c", 'n=0; while kill -0 "$0" 2>/dev/null && [ $n -lt 100 ]; do sleep 0.3; n=$((n+1)); done; exec "$@"',
                                 str(os.getpid()), str(current), *(["--background"] if background else [])])
        if self._kind in ("deb", "rpm"):
            system.open_url(str(path))               # the system's software installer
            return False
        return False

    def _install_mac(self, dmg, relaunch, background=False):
        bundle = Path(sys.executable).resolve()
        while bundle.suffix != ".app" and bundle != bundle.parent:
            bundle = bundle.parent
        if bundle.suffix != ".app" or not os.access(bundle.parent, os.W_OK):   # opened from the DMG, another account's
            return False
        staging = Path(tempfile.mkdtemp(prefix="plume-update-"))
        mount = staging / "dmg"
        try:
            subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(dmg)],
                           check=True, capture_output=True, timeout=120)
            app = next(mount.glob("*.app"))
            subprocess.run(["ditto", str(app), str(staging / app.name)], check=True, capture_output=True, timeout=300)
        except (OSError, subprocess.SubprocessError, StopIteration):
            return False
        finally:
            subprocess.run(["hdiutil", "detach", str(mount), "-quiet"], capture_output=True, timeout=60)
        script = staging / "swap.sh"
        script.write_text(
            "#!/bin/sh\n"
            f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done\n"
            f'rm -rf "{bundle}.old" && mv "{bundle}" "{bundle}.old" && mv "{staging / app.name}" "{bundle}" '
            f'&& rm -rf "{bundle}.old"\n'
            f'[ -d "{bundle}" ] || mv "{bundle}.old" "{bundle}"\n'       # never left without a Plume
            + ((f'open -g "{bundle}" --args --background\n' if background else f'open "{bundle}"\n') if relaunch else "")
            + f'rm -rf "{staging}"\n')
        script.chmod(0o700)
        return system.spawn(["/bin/sh", str(script)])     # the new Plume sweeps the DMG away (_kept)
