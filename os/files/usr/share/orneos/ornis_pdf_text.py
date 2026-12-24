"""The words of the first pages of a PDF: read from the standard input, written to the standard output (UTF-8).

A program of its own, started for one document (Courrier compares the bank details of an invoice with the usual ones):
what a stranger's file does to the reader of PDFs (a crash, a page that never ends) stays outside Plume. Packaged Plume:
`Plume --ornis-helper=pdf-text`; elsewhere `python3 ornis_pdf_text.py`. Raw file descriptors: a windowed program
(Windows) has no sys.stdin nor sys.stdout, but the pipes are there. A scan has no words: nothing is written."""
from __future__ import annotations

import os
import subprocess
import sys

PAGES = 4
LONGEST = 200_000
SECONDS = 15
MEMORY = 1536 << 20


def main() -> int:
    os.environ["QT_QPA_PLATFORM"] = "minimal"
    try:
        import resource  # noqa: PLC0415 - Linux and macOS
        resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if sys.platform == "linux":
            resource.setrlimit(resource.RLIMIT_DATA, (MEMORY, MEMORY))
    except (ImportError, ValueError, OSError):
        pass
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415
        for fd in (0, 1):
            msvcrt.setmode(fd, os.O_BINARY)
    data = b""
    while chunk := os.read(0, 1 << 16):
        data += chunk
    from PySide6.QtCore import QBuffer, QByteArray, QCoreApplication, QIODevice  # noqa: PLC0415
    from PySide6.QtPdf import QPdfDocument  # noqa: PLC0415
    app = QCoreApplication.instance() or QCoreApplication(["pdf-text"])
    held = QByteArray(data)
    source = QBuffer(held)
    source.open(QIODevice.ReadOnly)
    pdf = QPdfDocument(app)
    pdf.load(source)
    out = "\n".join(pdf.getAllText(page).text() for page in range(min(PAGES, pdf.pageCount())))[:LONGEST]
    left = out.encode("utf-8", "replace")
    while left:
        left = left[os.write(1, left):]
    os._exit(0)         # nothing to tidy up: the reader of PDFs is not asked anything more


def words(data: bytes) -> str:
    """The same from Plume, in a thread; "" when it has no words, or cannot be read"""
    import system  # noqa: PLC0415
    command = [sys.executable, "--ornis-helper=pdf-text"] if system.FROZEN else [sys.executable, os.path.abspath(__file__)]
    try:
        done = subprocess.run(command, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=SECONDS + 5, check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


if __name__ == "__main__":
    raise SystemExit(main())
