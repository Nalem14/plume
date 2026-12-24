"""A stdio MCP server of the person, for Ornis Code, with the images of its results kept for the model.

Vibe starts this in place of the server (ornis_code.mcp_servers): `… -- <command> <args>`. The server runs as before,
in the same sandbox and folder, and reads Vibe's messages itself (the same stdin); only what it writes passes here,
line by line, where an image becomes its mark (ornis_code_images.words). Everything else goes out byte for byte.
Packaged Plume: `Plume --ornis-helper=mcp-pipe -- <command> <args>`. Raw file descriptors: a windowed program (Windows)
has no sys.stdin nor sys.stdout, but the pipes Vibe gives are there."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path


def _write(data: bytes) -> None:
    while data:
        data = data[os.write(1, data):]


def _environment() -> dict:
    """The server's own environment: packaged Plume (PyInstaller) points the libraries at its own, a node or a python
    of the computer would load them."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        for key in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH"):
            before = env.pop(key + "_ORIG", None)
            env.pop(key, None)
            if before:
                env[key] = before
    return env


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv
    if not argv:
        return 2
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.append(here)
    import ornis_code_images as images  # noqa: PLC0415
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:      # which(): « npx » is npx.cmd on Windows
        server = subprocess.Popen([shutil.which(argv[0]) or argv[0], *argv[1:]], stdout=subprocess.PIPE, env=_environment(),
                                  creationflags=flags)
    except OSError as error:
        os.write(2, f"{argv[0]}: {error}\n".encode("utf-8", "replace"))
        return 127

    def stop(*_a):
        server.terminate()
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    try:
        for line in server.stdout:
            _write(images.words(line))
    except OSError:                              # Vibe left
        stop()
    try:
        return server.wait(timeout=5)
    except subprocess.TimeoutExpired:
        server.kill()
        return 1


if __name__ == "__main__":
    sys.exit(main())
