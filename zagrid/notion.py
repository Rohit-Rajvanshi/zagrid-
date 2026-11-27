"""The Notion "Tasks" database (Planner -> Tasks): add tasks, list them,
mark them done."""
import difflib
import os
from datetime import date, timedelta

from dotenv import load_dotenv
from notion_client import Client

load_dotenv()

# The Tasks database's "data source" ID (Notion's name for the table inside
# a database). Not a secret, but it lives in .env next to the token.
DATA_SOURCE_ID = os.environ.get("NOTION_TASKS_DATA_SOURCE_ID", "")

# Claude says "High"; the Notion option is actually named "🔴 High".
PRIORITIES = {"High": "🔴 High", "Medium": "🟡 Medium", "Low": "🟢 Low"}


def add_task(task, due="", area="", priority="", notes=""):
    """Create one row in Tasks. Empty strings mean "leave blank".
    Returns the new page's URL."""
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        raise RuntimeError("NOTION_TOKEN is not set in .env")

    # Each Notion column type has its own JSON shape.
    properties = {
        "Task": {"title": [{"text": {"content": task}}]},
        "Status": {"status": {"name": "To do"}},
    }
    if due:  # "2026-11-28" or "2026-11-28T15:00:00+05:30"
        properties["Due"] = {"date": {"start": due}}
    if area:
        properties["Area"] = {"select": {"name": area}}
    if priority:
        properties["Priority"] = {"select": {"name": PRIORITIES[priority]}}
    if notes:  # Notion caps a text block at 2000 characters
        properties["Notes"] = {"rich_text": [{"text": {"content": notes[:2000]}}]}

    page = Client(auth=token).pages.create(
        parent={"type": "data_source_id", "data_source_id": DATA_SOURCE_ID},
        properties=properties,
    )
    return page["url"]


# ---- reading and completing tasks -------------------------------------
DONE = "Done"  # Status options in Tasks: "To do", "Doing", "Done"


def _client():
    token = os.environ.get("NOTION_TOKEN")
    if not token:
        raise RuntimeError("NOTION_TOKEN is not set in .env")
    return Client(auth=token)


def _open_tasks(client, date_filter=None):
    """All tasks that aren't Done (optionally also filtered by due date)."""
    conditions = [{"property": "Status", "status": {"does_not_equal": DONE}}]
    if date_filter:
        conditions.append({"property": "Due", "date": date_filter})
    pages, cursor = [], None
    while True:  # Notion returns at most 100 rows at a time
        result = client.data_sources.query(
            data_source_id=DATA_SOURCE_ID, filter={"and": conditions},
            sorts=[{"property": "Due", "direction": "ascending"}],
            **({"start_cursor": cursor} if cursor else {}))
        pages += result["results"]
        if not result["has_more"]:
            return pages
        cursor = result["next_cursor"]


def _describe(page, today):
    p = page["properties"]
    title = "".join(t["plain_text"] for t in p["Task"]["title"]) or "(untitled)"
    due = (p["Due"]["date"] or {}).get("start", "")[:10]
    extras = [due and f"due {due}" + (" (OVERDUE)" if due < today else ""),
              (p["Area"]["select"] or {}).get("name", ""),
              (p["Priority"]["select"] or {}).get("name", "")[2:],  # no emoji
              p["Status"]["status"]["name"]]
    return title, f"- {title} ({', '.join(e for e in extras if e)})"


def list_tasks(when):
    """when: today, overdue, today_and_overdue, this_week or all_open."""
    today = date.today()
    sunday = today + timedelta(days=6 - today.weekday())
    filters = {
        "today": {"equals": today.isoformat()},
        "overdue": {"before": today.isoformat()},
        "today_and_overdue": {"on_or_before": today.isoformat()},
        "this_week": {"on_or_before": sunday.isoformat()},
        "all_open": None,
    }
    pages = _open_tasks(_client(), filters[when])
    lines = [_describe(page, today.isoformat())[1] for page in pages]
    return "\n".join(lines) if lines else "No open tasks for that."


def complete_task(task):
    """Mark the open task whose title best matches `task` as Done. If two
    are about equally close, change nothing and return both, so Claude can
    ask which one."""
    client = _client()
    today = date.today().isoformat()
    scored = sorted(((_match(task, _describe(page, today)[0]), page)
                     for page in _open_tasks(client)),
                    key=lambda pair: pair[0], reverse=True)
    if not scored or scored[0][0] < 0.45:
        return f"No open task matching '{task}'."
    close = [page for score, page in scored if score >= scored[0][0] - 0.1]
    names = {_describe(page, today)[0].lower() for page in close}
    if len(names) > 1:  # (exact duplicates: just mark the first one)
        return "Several tasks match, ask which one:\n" + "\n".join(
            _describe(page, today)[1] for page in close[:5])
    page = scored[0][1]
    client.pages.update(page_id=page["id"],
                        properties={"Status": {"status": {"name": DONE}}})
    return f"Marked done: {_describe(page, today)[0]}"


def _match(query, title):
    """0..1: how well what he said matches a task title. Either the whole
    text is similar, or most of his words appear in the title."""
    q, t = query.lower(), title.lower()
    words = [w for w in q.split() if len(w) > 2]
    overlap = sum(w in t for w in words) / len(words) if words else 0
    return max(difflib.SequenceMatcher(None, q, t).ratio(), overlap)
