"""May the call use the microphone? Asked to the system before a call, where Teams asks it too.

A system that refuses the microphone to Plume still lets the page of the call (QtWebEngine) open it, and gives it
digital silence, without an error: the others hear nothing and nothing says why (15/12, Windows and macOS).

- Windows: « Accès au microphone » (for the whole computer, or for the account) and « Autoriser les applications de
  bureau à accéder à votre microphone » (Plume is one: Teams is not, it has its own switch). Read in the registry
  (CapabilityAccessManager › ConsentStore › microphone), nothing is changed.
- macOS: asked through plume-media (plume/macos/media.swift, beside Plume): the system's dialog names Plume. Each
  update of Plume has a new signature (ad hoc), which macOS may ask about again.
- Linux: nothing to ask (the portal, when there is one, is asked by QtWebEngine itself).

check() → "ok", "windows-off" (the computer or the account), "windows-desktop" (desktop apps), "mac-denied",
"mac-ask" (not decided yet: request() asks), or "" (not known). settings_url() opens the right page.
"""
import os
import subprocess
import sys

import system

_HELPER_TIMEOUT = 610


def _windows():
    try:
        import winreg  # noqa: PLC0415
    except ImportError:
        return ""
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

    def value(root, path):
        try:
            with winreg.OpenKey(root, path) as key:
                return str(winreg.QueryValueEx(key, "Value")[0])
        except OSError:
            return ""
    if value(winreg.HKEY_LOCAL_MACHINE, base) == "Deny" or value(winreg.HKEY_CURRENT_USER, base) == "Deny":
        return "windows-off"
    if value(winreg.HKEY_CURRENT_USER, base + r"\NonPackaged") == "Deny":
        return "windows-desktop"
    return "ok"


def _helper():
    path = os.path.join(os.path.dirname(os.path.realpath(sys.executable)), "plume-media")
    return path if os.access(path, os.X_OK) else ""


def _mac(action, media="audio"):
    helper = _helper()
    if not helper:
        return ""
    try:
        out = subprocess.run([helper, action, media], capture_output=True, text=True,
                             timeout=_HELPER_TIMEOUT if action == "request" else 10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return {"authorized": "ok", "denied": "mac-denied", "restricted": "mac-denied", "notDetermined": "mac-ask"}.get(out, "")


def check():
    if system.WINDOWS:
        return _windows()
    if system.MACOS:
        return _mac("status")
    return "ok"


def request(camera=False):
    """macOS: the system's dialog when not decided yet (it waits for the person: call it from a thread). Elsewhere:
    check(). The camera is asked after the microphone when the call has video."""
    if not system.MACOS:
        return check()
    answer = _mac("request", "audio")
    if camera:
        _mac("request", "video")
    return answer


def settings_url(state):
    if state.startswith("windows"):
        return "ms-settings:privacy-microphone"
    if state.startswith("mac"):
        return "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"
    return ""
