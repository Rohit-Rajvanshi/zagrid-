"""Add a task to the Notion "Tasks" database (Planner -> Tasks)."""
import os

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
