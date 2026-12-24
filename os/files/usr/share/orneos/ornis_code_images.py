"""The images Ornis Code and the bots open themselves: `read_file` on a picture, `browser_screenshot`.

Vibe 3.0.4 gives the model only the words of a tool's result (OpenAI style: « [Image] » in place of each image), while
the model does read an image there. So:
- the picture is kept on this computer (SEEN, by its content), and the result says `[ornis-image:<id>]` instead: from
  the post_tool hook for read_file (ornis_code_hook.picture), from the browser's tool for a screenshot, from the
  answers of the person's own MCP servers (`words`: ornis_mcp_pipe for a program, ornis_mcp_http for an address);
- Vibe talks to the model through this process (`/llm/<key>/…` of ornis_mcp_http, given to it by Agent), which puts the
  image back in the tool results on their way out, and passes everything else as it is, answers included.
Nothing is kept on our servers. The same thread always gives the same bytes (the provider's cache): an image is made
smaller once, and the oldest leave by whole blocks. Without the relay, Vibe asks the gateway itself, as before.

No Qt here at import: the hook runs in the agent's sandbox.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
from pathlib import Path

SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp")
TYPES = ("image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp", "image/bmp")
MARK = re.compile(r"\[ornis-image:([0-9a-f]{32})\]")
MAX_FILE = 40 * 1024 * 1024
KEEP, BLOCK = 12, 12             # images of tools sent: 12 to 23, the oldest leave 12 at a time (each time costs the cache)
DAYS = 60                        # an image not sent for this long leaves the computer
GONE = "[an earlier image, no longer shown: open it again if you need it]"


def folder() -> Path:
    if os.environ.get("ORNIS_IMAGES"):           # the hook: told by Agent, it need not load the rest of Ornis
        return Path(os.environ["ORNIS_IMAGES"])
    import ornis_code  # noqa: PLC0415
    return ornis_code.ROOT / "seen"


def keep(raw: bytes) -> str:
    """The mark of an image for a tool's result; "" when it could not be kept."""
    if not raw or len(raw) > MAX_FILE:
        return ""
    ident = hashlib.sha256(raw).hexdigest()[:32]
    try:
        base = folder()
        base.mkdir(parents=True, exist_ok=True)
        path = base / ident
        if not path.is_file() and not (base / (ident + ".sent")).is_file():
            part = base / f"{ident}.{os.getpid()}.part"
            part.write_bytes(raw)
            os.replace(part, path)
    except OSError:
        return ""
    return f"[ornis-image:{ident}]"


def words(raw: bytes) -> bytes:
    """One JSON-RPC message of an MCP server, each image of a tool's result replaced by its mark; the same bytes when it
    has none, or when anything is not as expected."""
    if b"image/" not in raw or b"content" not in raw:
        return raw
    try:
        message = json.loads(raw)
        content = message["result"]["content"]
        changed = False
        for n, block in enumerate(content):
            inner = block.get("resource") if block.get("type") == "resource" else block
            data = inner.get("blob") if inner is not block else inner.get("data") if block.get("type") == "image" else None
            if not data or str(inner.get("mimeType") or "").lower() not in TYPES:
                continue
            mark = keep(base64.b64decode(data))
            if mark:
                content[n] = {"type": "text", "text": mark}
                changed = True
        if not changed:
            return raw
        end = raw[len(raw.rstrip(b"\r\n")):]
        return json.dumps(message, ensure_ascii=False).encode() + end
    except Exception:  # noqa: BLE001 - an image less, never an answer less
        return raw


def _part(ident: str) -> dict | None:
    """The image as the model gets it: made smaller the first time, then always the same."""
    base = folder()
    sent = base / (ident + ".sent")
    try:
        url = sent.read_text(encoding="ascii")
        if time.time() - sent.stat().st_mtime > 86400:
            os.utime(sent)                       # still in a thread
    except (OSError, ValueError):
        try:
            import ornis_code  # noqa: PLC0415
            mime, data = ornis_code._fit_image((base / ident).read_bytes())
        except Exception:  # noqa: BLE001 - no image: its mark stays, a turn is never lost for it
            return None
        if not data:
            return None
        url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
        try:
            part = base / f"{ident}.{os.getpid()}.part"
            part.write_text(url, encoding="ascii")
            os.replace(part, sent)
            (base / ident).unlink()              # the large one is not needed any more
        except OSError:
            pass
    return {"type": "image_url", "image_url": {"url": url}}


def fill(raw: bytes) -> bytes:
    """A request for the model with the images of its tool results put back; the same bytes when it has none."""
    if b"[ornis-image:" not in raw:
        return raw
    try:
        body = json.loads(raw)
        marked = [m for m in body.get("messages") or [] if isinstance(m, dict) and m.get("role") == "tool"
                  and isinstance(m.get("content"), str) and MARK.search(m["content"])]
    except (ValueError, AttributeError):
        return raw
    total = sum(len(MARK.findall(m["content"])) for m in marked)
    gone = max(0, total - KEEP) // BLOCK * BLOCK
    number = 0
    for message in marked:
        images = []

        def swap(found):
            nonlocal number
            number += 1
            if number <= gone:
                return GONE
            part = _part(found.group(1))
            if part is None:
                return GONE
            images.append(part)
            return "[the image is below]"
        text = MARK.sub(swap, message["content"])
        message["content"] = [{"type": "text", "text": text}, *images] if images else text
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()


def clean() -> None:
    """At each start of the agent: what no thread has sent for DAYS leaves the computer."""
    try:
        for path in folder().iterdir():
            if time.time() - path.stat().st_mtime > DAYS * 86400:
                path.unlink()
    except OSError:
        pass
