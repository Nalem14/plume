"""The refusals of ornis_bots and ornis_cron (written in English: the agents read them), in the person's language."""
import re

# (what the message starts with or holds, its key in strings.py; %1: what the pattern caught)
KNOWN = [
    (r"^id must be", "err_id"),
    (r"^(?:bot|task) already exists: (.+)", "err_exists"),
    (r"^too many (?:bots|groups)[^(]*\((\d+)", "err_too_many"),
    (r"^Working folder does not exist|^folder is required", "err_folder"),
    (r"^unknown |^no free id", "err_gone"),
    (r"^a group needs a title", "err_group_title"),
    (r"^a group needs at least two", "err_group_two"),
    (r"^message is empty", "err_empty"),
    (r"^prompt is required", "err_prompt"),
    (r"^command is required", "err_command"),
    (r"^too frequent \(minimum every (\d+)", "err_frequent"),
    (r"^too many files", "err_files"),
    (r"^too large|^this bot is too large", "err_large"),
    (r"^this bot comes from a newer", "err_newer"),
    (r"^this file is not an Ornis bot|^unexpected file in|^link in the archive", "err_not_bot"),
    (r"cron field|^invalid step|^out of range|^bad range|^schedule must|^@reboot|^no next run|^no hour in|^every N minutes|^unknown plain", "err_schedule"),
]


def said(err, t) -> str:
    """err for a person: t(key, fallback) gives the words; a message not known here is shown as it is."""
    text = str(err or "").strip()
    for pattern, key in KNOWN:
        m = re.search(pattern, text)
        if m:
            words = t(key, "")
            return words.replace("%1", m.group(1) if m.groups() and m.group(1) else "") if words else text
    return text
