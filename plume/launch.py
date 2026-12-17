"""The executable of packaged Plume (PyInstaller): it runs orneos-plume/plume.py from the bundle.

PyInstaller brings Python, Qt and the libraries; the apps themselves are copied as they are on Orneos OS (the
tree of /usr/share: orneos/, orneos-plume/, orneos-notes/…, see stage.py), so they find their QML and each other
the same way everywhere. Nothing is written next to them: on macOS that would break the app's signature.
"""
import faulthandler
import os
import runpy
import ssl
import sys

sys.dont_write_bytecode = True
SHARE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(SHARE, "orneos-plume", "plume.py")


def certificates():
    """HTTPS needs the authorities. Windows gives its own store; the OpenSSL bundled for macOS (and Linux, when the
    path it was built with is missing) finds none, and every request fails: certifi's then, unless one is set."""
    if sys.platform == "win32" or os.environ.get("SSL_CERT_FILE"):
        return
    paths = ssl.get_default_verify_paths()
    if paths.cafile or (paths.capath and os.listdir(paths.capath)):
        return
    try:
        import certifi  # noqa: PLC0415
        os.environ["SSL_CERT_FILE"] = certifi.where()
    except ImportError:
        pass


def log_file():
    """Started from the Finder or the Start menu, Plume has no terminal: what it would print (Python, Qt, and a
    crash's trace) goes to a file instead, emptied past 1 MB."""
    if sys.platform == "darwin":
        path = os.path.expanduser("~/Library/Logs/Plume.log")
    elif sys.platform == "win32":
        path = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Orneos", "State", "plume.log")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
        path = os.path.join(base, "orneos", "plume.log")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        big = os.path.exists(path) and os.path.getsize(path) > 1 << 20
        out = open(path, "w" if big else "a", buffering=1, encoding="utf-8", errors="replace")  # noqa: SIM115
    except OSError:
        return
    try:
        os.dup2(out.fileno(), 2)             # Qt's messages, written by C++
    except OSError:
        pass
    sys.stdout = sys.stderr = out
    faulthandler.enable(out)


def incomplete():
    """Files are missing (an update cut short): say what to do and open the download page, not a Python trace."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False) or any(a.startswith("--") for a in sys.argv[1:]):
        return
    import ctypes  # noqa: PLC0415
    language = {0x0C: "fr", 0x07: "de"}.get(ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF, "en")
    text, page = {
        "fr": ("L’installation de Plume est incomplète. Réinstallez Plume par-dessus : vos comptes et vos réglages "
               "sont conservés.\n\nLa page de téléchargement va s’ouvrir.", "telecharger"),
        "de": ("Die Installation von Plume ist unvollständig. Installieren Sie Plume einfach erneut: Ihre Konten und "
               "Einstellungen bleiben erhalten.\n\nDie Download-Seite wird geöffnet.", "herunterladen"),
        "en": ("Plume’s installation is incomplete. Install Plume again over it: your accounts and settings are "
               "kept.\n\nThe download page will open.", "download"),
    }[language]
    ctypes.windll.user32.MessageBoxW(None, text, "Plume", 0x30)
    os.startfile(f"https://orneos.eu/{language}/{page}")
    sys.exit(1)


sys.path.insert(0, os.path.join(SHARE, "orneos"))
# `plume deck boards`, `plume help`…: the Orneos cloud from a terminal (ornis_cloud_cli), not the window. The .deb
# links /usr/bin/plume here; on Orneos OS /usr/bin/plume runs the same script.
CLI_WORDS = {"help", "files", "notes", "tasks", "deck", "kanban", "calendar", "contacts", "tables", "cloud"}
if len(sys.argv) > 1 and (sys.argv[1] in CLI_WORDS or sys.argv[1].split("_", 1)[0] in CLI_WORDS - {"help"}):
    sys.argv.insert(1, "--ornis-helper=cloud-cli")
try:
    from ornis_local import dispatch_helper
except ModuleNotFoundError:
    incomplete()
    raise
dispatch_helper()
certificates()
if getattr(sys, "frozen", False) and not any(a.startswith("--self-test=") for a in sys.argv[1:]):
    log_file()
sys.argv[0] = ENTRY
runpy.run_path(ENTRY, run_name="__main__")
