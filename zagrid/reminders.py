"""Timers and reminders ("remind me in 25 minutes to stretch"). Saved to
reminders.json so they survive a restart. A background thread speaks each
one when it's due, even when the panel is closed."""
import difflib
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

FILE = Path(__file__).parent.parent / "reminders.json"
CHECK_EVERY = 5  # seconds
_lock = threading.Lock()  # the tool and the checker both touch the file


def _load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # no file yet
        return []


def _save(items):
    FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def reminder_tool(action, message, in_minutes, at):
    """The reminder tool: set, list or cancel. Returns a result for Claude."""
    with _lock:
        items = _load()
        if action == "list":
            return "\n".join(f"{r['at']}: {r['message']}" for r in items) \
                or "No reminders."
        if action == "cancel":
            match = difflib.get_close_matches(
                message, [r["message"] for r in items], n=1, cutoff=0.3)
            if not match:
                return "No matching reminder."
            _save([r for r in items if r["message"] != match[0]])
            return f"Cancelled: {match[0]}"
        if at:
            when = datetime.fromisoformat(at)
            if when.tzinfo:  # "+05:30" etc. -> this PC's local time
                when = when.astimezone().replace(tzinfo=None)
        else:
            when = datetime.now() + timedelta(minutes=in_minutes)
        if when <= datetime.now():
            return "Not set: that time has already passed."
        items.append({"at": when.isoformat(timespec="seconds"),
                      "message": message})
        _save(sorted(items, key=lambda r: r["at"]))
        return f"Set for {when:%A %H:%M}."


def start(on_due, busy):
    """on_due(message, missed) speaks a reminder. busy() is True while a
    conversation is going on: then reminders wait until it's over.
    missed = it was due a while ago (e.g. Zagrid wasn't running)."""
    def check():
        while True:
            time.sleep(CHECK_EVERY)
            if busy():
                continue
            now = datetime.now()
            with _lock:
                items = _load()
                due = [r for r in items
                       if datetime.fromisoformat(r["at"]) <= now]
                if due:
                    _save([r for r in items if r not in due])
            for r in due:
                late = now - datetime.fromisoformat(r["at"])
                on_due(r["message"], late > timedelta(minutes=2))
    threading.Thread(target=check, daemon=True).start()
