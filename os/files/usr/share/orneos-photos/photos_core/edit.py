"""An edit as the window makes it (quarter turns, mirror, a crop drawn on the turned photo, light, contrast,
saturation, warmth, black and white or sepia) turned into the list Memories applies on the server, in order (its own
editor since version 11, drawn by vips; before, another format: tools/photos-memories-check.php watches for the next
change).

The server first turns the photo upright from its EXIF, then does each edit on the result of the one before: the
colours, the mirror, the turn, then the crop, which is therefore the one drawn. The figures are those that give the
colours of the window's preview (Editor.qml, a MultiEffect), whose formulas are not the server's.
"""
KEEP = ("jpg", "jpeg", "png", "webp", "avif")
WHOLE = (("x", 0), ("y", 0), ("w", 1), ("h", 1))


def _number(edit, key):
    return max(-1.0, min(1.0, float(edit.get(key) or 0)))


def _cropped(crop):
    return any(abs(float(crop.get(k, d)) - d) > 1e-3 for k, d in WHOLE)


def crop_drawn(crop):
    """The crop inside the photo (0..1), never past its edges (the server refuses it)."""
    x, y, w, h = (float(crop.get(k, d)) for k, d in WHOLE)
    x, y = max(0.0, min(0.999, x)), max(0.0, min(0.999, y))
    # rounded down, so that x + width never goes past 1
    fit = lambda size, start: int(max(0.001, min(1 - start, size)) * 1e5) / 1e5  # noqa: E731
    x, y = round(x, 5), round(y, 5)
    return {"edit": "crop", "x": x, "y": y, "width": fit(w, x), "height": fit(h, y)}


def is_identity(edit):
    return int(edit.get("rotate") or 0) % 360 == 0 and not edit.get("flipH") \
        and not edit.get("flipV") and not edit.get("filter") \
        and all(abs(_number(edit, k)) < 1e-3 for k in ("brightness", "contrast", "saturation", "warmth")) \
        and not _cropped(edit.get("crop") or {})


def edits(edit):
    """The server's list from the window's edit: {rotate, flipH, flipV, crop {x,y,w,h}, brightness, contrast,
    saturation, warmth (-1..1), filter ("" | "bw" | "sepia")}."""
    out = []
    look = str(edit.get("filter") or "")
    b, c = _number(edit, "brightness") * 0.3, _number(edit, "contrast") * 0.45
    if abs(b) > 1e-3 or abs(c) > 1e-3:
        # the preview: (v - 0.5) (1 + c) + 0.5 + b; the server adds the light first, and divides by 1 - contrast
        out.append({"edit": "brightnessContrast", "brightness": round(b / (1 + c), 4),
                    "contrast": round(1 - 1 / (1 + c) if c > 0 else c, 4)})
    s = _number(edit, "saturation") * 0.8
    if abs(s) > 1e-3 and not look:                  # a look has its own colours
        out.append({"edit": "hueSaturation", "hue": 0, "saturation": round(1.001 - 1 / (1 + s) if s > 0 else s, 4)})
    w = _number(edit, "warmth")
    if abs(w) > 1e-3 and not look:
        out.append({"edit": "warmth", "amount": round(w * 0.45, 4)})
    if look in ("bw", "sepia"):
        out.append({"edit": "grayscale"} if look == "bw" else {"edit": "sepia", "amount": 1})
    if edit.get("flipH"):
        out.append({"edit": "flip", "direction": "horizontal"})
    if edit.get("flipV"):
        out.append({"edit": "flip", "direction": "vertical"})
    turn = int(edit.get("rotate") or 0) % 360
    if turn:
        out.append({"edit": "rotate", "angle": turn if turn <= 180 else turn - 360})
    crop = edit.get("crop") or {}
    if _cropped(crop):
        out.append(crop_drawn(crop))
    return out


def target(basename, copy, suffix):
    """(name, extension) the edit is saved under: over the photo, or as « Nom (modifiée).jpg ». Formats the
    server cannot write back (HEIC, TIFF…) always give a JPEG copy."""
    stem, dot, ext = basename.rpartition(".")
    if not dot:
        stem, ext = basename, ""
    ext = ext.lower()
    if ext not in KEEP:
        return f"{stem} {suffix}.jpg", "jpeg"
    if copy:
        return f"{stem} {suffix}.{basename.rpartition('.')[2]}", "jpeg" if ext == "jpg" else ext
    return basename, "jpeg" if ext == "jpg" else ext
