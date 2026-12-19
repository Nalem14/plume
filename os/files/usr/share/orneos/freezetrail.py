"""What the window was doing when it stopped answering. Plume 1.35.0 froze on a Mac at the opening of a Meet
conversation (18/12): the window's thread laid out a list without end, making rows again and again (2.3 GB), and
neither Python's stacks (faulthandler) nor Qt said which list or why, nor could a bench make it again.

The window notes its steps here: counts (cheap, all the time) and the last steps with their details (a list's
height, a row made, the model reset…). A thread of its own looks every second at when the window last answered
(beat(), from its QTimer); once it has not answered for 10 s, and again at 40 s, it writes to the log what was
counted since then and the last steps. Nothing of a message is ever noted: indexes, sizes, counts and kinds only.
"""
import collections
import threading
import time

STEPS = 160
_steps = collections.deque(maxlen=STEPS)
_counts = collections.Counter()
_beat = {"at": time.monotonic(), "counts": {}}
_watching = []


def note(tag, detail=""):
    """A step and its detail (never a message's text)."""
    _steps.append((time.monotonic(), tag, str(detail)[:160]))


def tally(tag):
    """Counted only: what happens many times (a row made)."""
    _counts[tag] += 1


def beat():
    """The window answers (its thread, every second)."""
    _beat["at"] = time.monotonic()
    _beat["counts"] = dict(_counts)


def write(out, late):
    since = _beat["counts"]
    now = dict(_counts)
    diff = sorted(((k, v - since.get(k, 0)) for k, v in now.items() if v - since.get(k, 0)), key=lambda kv: -kv[1])
    end = time.monotonic()
    lines = [f"freeze trail: the window has not answered for {late:.0f} s",
             "  counted since it last answered: " + (", ".join(f"{k} {v}" for k, v in diff) or "nothing")]
    lines += [f"  {t - end:+9.2f} s  {tag}  {detail}" for t, tag, detail in list(_steps)]
    out.write("\n".join(lines) + "\n")
    out.flush()


def watch(out, after=10, again=40):
    """Starts the thread that writes the trail of a freeze to `out` (once at `after` s, once more at `again`)."""
    if _watching:
        return
    _watching.append(True)

    def run():
        done = set()
        while True:
            time.sleep(1)
            at = _beat["at"]
            late = time.monotonic() - at
            for mark in (after, again):
                if late >= mark and (at, mark) not in done:
                    done.add((at, mark))
                    try:
                        write(out, late)
                    except Exception:  # noqa: BLE001 - a trail never breaks the app
                        pass
    threading.Thread(target=run, name="freeze-trail", daemon=True).start()
