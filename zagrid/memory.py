"""What Zagrid remembers between conversations:
  memory.md   facts about Rohit, one "- " line each (Claude adds/removes them)
  state.json  when he last talked to Zagrid, and the last greeting
Both are git-ignored: they're personal."""
import difflib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
MEMORY_FILE = ROOT / "memory.md"
STATE_FILE = ROOT / "state.json"
MAX_FACTS = 40  # keep it short: it's sent with every request
HEADER = "# What Zagrid knows about Rohit\n\n"

# Anything that looks like a secret is never written down.
SECRET = re.compile(r"password|passcode|api[ _-]?key|token|secret|\bpin\b|"
                    r"\botp\b|\bcvv\b|sk-\w|\b\d(?:[ -]?\d){11,18}\b", re.I)


def facts():
    if not MEMORY_FILE.exists():
        return []
    lines = MEMORY_FILE.read_text(encoding="utf-8").splitlines()
    return [line[2:].strip() for line in lines if line.startswith("- ")]


def memory_text():
    """The facts as text for the system prompt."""
    return "\n".join(f"- {f}" for f in facts()) or "(nothing yet)"


def remember(action, fact):
    """The remember tool: action "add" or "remove". Returns a short result
    for Claude."""
    fact = " ".join(fact.split()).rstrip(".")
    items = facts()
    if action == "add":
        if SECRET.search(fact):
            return "Not saved: that looks like a secret, never store those."
        if any(_similar(fact, f) > 0.85 for f in items):
            return "Already known, nothing changed."
        if len(items) >= MAX_FACTS:
            return f"Not saved: memory is full ({MAX_FACTS} facts). " \
                   "Remove an outdated one first."
        _write(items + [fact])
        return "Saved."
    best = max(items, key=lambda f: _similar(fact, f), default=None)
    if best is None or _similar(fact, best) < 0.4:
        return "Nothing matching found."
    items.remove(best)
    _write(items)
    return f"Removed: {best}"


def _similar(a, b):
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _write(items):
    MEMORY_FILE.write_text(HEADER + "".join(f"- {f}\n" for f in items),
                           encoding="utf-8")


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # first run, or a broken file
        return {}


def save_state(**changes):
    state = load_state()
    state.update(changes)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def time_since(iso_time):
    """"3 minutes ago", "2 days ago"; "never" if there's no last time."""
    if not iso_time:
        return "never (first conversation)"
    seconds = (datetime.now() - datetime.fromisoformat(iso_time)).total_seconds()
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size:
            n = int(seconds // size)
            return f"{n} {unit}{'s' if n > 1 else ''} ago"
    return "under a minute ago"
