"""Import from another password manager: the CSV export of Chrome, Edge, Brave, Firefox, Safari / Apple
Passwords, Bitwarden, 1Password, KeePassXC, Proton Pass, Dashlane, NordPass, LastPass, or any CSV whose header
names its columns. Read here, nothing is sent until the person confirms (then entries go through the same
queue as the ones typed by hand: an import works offline too).
"""
import csv
import io
import json
import re

# column → the names other apps give it (lower-case)
COLUMNS = {
    "label": ("name", "title", "nom", "titel", "account", "item name", "login_name"),
    "url": ("url", "login_uri", "website", "web site", "uri", "urls", "adresse", "site", "login url", "origin"),
    "username": ("username", "login_username", "user", "login", "email", "username2", "e-mail", "identifiant", "benutzername",
                 "user name", "username/email"),
    "password": ("password", "login_password", "mot de passe", "passwort", "pass"),
    "notes": ("notes", "note", "comments", "extra", "commentaire", "notizen"),
    "otp": ("totp", "login_totp", "otpauth", "otp", "otpsecret", "otp secret", "one-time password", "2fa"),
    "favorite": ("favorite", "favourite", "fav", "favori"),
    "folder": ("folder", "group", "grouping", "vault", "category", "dossier"),
    "tags": ("tags", "labels", "étiquettes", "schlagwörter"),
    "fields": ("fields",),
}
FORMATS = (
    ("bitwarden", {"login_uri", "login_password"}),
    ("firefox", {"httprealm", "formactionorigin"}),
    ("keepassxc", {"group", "title", "totp"}),
    ("onepassword", {"title", "otpauth"}),
    ("apple", {"title", "url", "otpauth"}),
    ("proton", {"vault", "createtime"}),
    ("dashlane", {"otpsecret"}),
    ("lastpass", {"grouping", "extra"}),
    ("chrome", {"name", "url", "username", "password"}),
)


def _decode(raw: bytes):
    # UTF-16 only when it says so: any file of an even length "reads" as UTF-16, as nonsense
    wide = raw[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in raw[:200]
    for encoding in ("utf-16", "utf-16-le") if wide else ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding).lstrip("\ufeff")
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _delimiter(text):
    """The one of the header line. (Guessed from the contents, a password full of signs decided of it.)"""
    head = text.lstrip().split("\n", 1)[0]
    return max(",;\t", key=head.count)


def _addresses(text):
    """The first address of a list (Bitwarden: "https://a.fr,https://b.fr"); a comma inside one stays."""
    return re.split(r",\s*(?=[a-z][a-z0-9+.-]*://)", text, maxsplit=1, flags=re.I)[0].strip()


def _steps(folder, kind):
    """"Travail/Clients" → its folders, from the top. The root KeePassXC names, and LastPass' backslashes."""
    steps = [p.strip() for p in folder.replace("\\", "/").split("/") if p.strip()]
    if kind == "keepassxc" and steps and steps[0].lower() in ("root", "racine", "wurzel", "passwords"):
        steps = steps[1:]
    return steps[:8]


def _fields(text):
    """The other fields of an entry, in this app's own export (JSON)."""
    try:
        data = json.loads(text) if text.startswith("[") else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, list):                  # Bitwarden: one "name: value" per line
        pairs = [line.partition(": ") for line in text.splitlines() if line.strip()]
        return [{"label": name.strip() if colon else "", "type": "text", "value": (value if colon else name).strip()} for name, colon, value in pairs]
    return [{"label": str(f.get("label") or ""), "type": str(f.get("type") or "text"), "value": str(f.get("value") or "")}
            for f in data if isinstance(f, dict)]


def read(path):
    """{format, rows: [{label, url, username, password, notes, otp, favorite, folder, tags, fields}], skipped} or {error}."""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(32 * 1024 * 1024)
    except OSError:
        return {"error": "unreadable"}
    text = _decode(raw)
    csv.field_size_limit(32 * 1024 * 1024)          # a long note is not an error
    lines = csv.reader(io.StringIO(text.lstrip()), delimiter=_delimiter(text))
    try:
        header = [h.strip().lower() for h in next(lines)]
        reader = list(lines)
    except StopIteration:
        return {"error": "empty"}
    except csv.Error:
        return {"error": "unreadable"}
    # several columns may hold one thing (Proton Pass: email and username): the first that is filled, in our order
    where = {}
    for key, names in COLUMNS.items():
        found = [header.index(n) for n in names if n in header]
        if found:
            where[key] = found
    if "password" not in where:
        return {"error": "columns"}
    found = set(header)
    name = next((n for n, needed in FORMATS if needed <= found), "csv")
    own = {"note", "totp", "folder", "tags", "favorite", "fields"} <= found       # what exportCsv writes
    rows, skipped = [], 0
    for line in reader:
        if not any(cell.strip() for cell in line):
            continue

        def get(key, raw=False):
            cells = [line[i] for i in where.get(key, ()) if i < len(line)]
            value = next((c for c in cells if c.strip()), "")
            return value if raw else value.strip()
        password = get("password", raw=True)            # a space at its end is part of it
        if name == "bitwarden" and "type" in header and line[header.index("type")].strip() not in ("login", ""):
            skipped += 1                            # cards, notes, identities: not passwords
            continue
        if not password and not get("otp") and not (own and (get("label") or get("username"))):
            skipped += 1
            continue
        url = _addresses(get("url"))
        if name == "firefox" and url.startswith("chrome://"):
            skipped += 1
            continue
        rows.append({"label": get("label"), "url": url, "username": get("username"), "password": password,
                     "notes": get("notes"), "otp": get("otp"), "folder": [s.replace("∕", "/") if own else s for s in _steps(get("folder"), name)],
                     "tags": [t.strip() for t in get("tags").replace(";", ",").split(",") if t.strip()], "fields": _fields(get("fields")),
                     "favorite": get("favorite").lower() in ("1", "true", "yes", "oui", "x")})
    return {"format": name, "rows": rows, "skipped": skipped}
