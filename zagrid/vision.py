"""A back-and-forth conversation with Claude. Turns are text only; Claude
looks at the screen (look_at_screen tool) only when it needs to, and can
add tasks to Notion."""
import base64
import io
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import anthropic
import jiter
from dotenv import load_dotenv
from PIL import Image

from zagrid import actions, memory, reminders
from zagrid.costlog import log_usage
from zagrid.notion import add_task, complete_task, list_tasks

load_dotenv()  # copies the values in .env into os.environ

# Two setups, switch with USE_ADVISOR:
#  True:  Sonnet (faster, half Opus's price) answers everything and decides
#         by itself when a question is hard enough to consult Opus
#         (the "advisor tool").
#  False: Opus answers everything at low effort (commit e5af1a9's setup).
USE_ADVISOR = True

if USE_ADVISOR:
    MODEL = "claude-sonnet-5-5"
    ADVISOR_MODEL = "claude-opus-5-5"
else:
    MODEL = "claude-opus-5-5"
# How hard the answering model thinks. "low" = the first word arrives
# sooner, which matters for voice. Try "medium" if answers feel shallow.
EFFORT = "low"
# Screenshots are shrunk to this many pixels on the longest side before
# sending: fewer tokens = cheaper and faster. Raise it (e.g. 2000) if Claude
# misreads small text.
MAX_IMAGE_SIDE = 1568
USER_NAME = "Rohit"
# Words that usually mean "look at my screen". If what he says has one
# (and Claude hasn't looked yet), the screenshot goes along right away:
# one API call instead of two. Anything missed, Claude can still look at.
SCREEN_WORDS = re.compile(r"\b(this|these|here|screen|error|look(ing)?|see(ing)?|"
                          r"showing|page|window|tab|code|line)\b", re.I)
# ...unless he's talking about what he copied: that's the clipboard.
CLIPBOARD_WORDS = re.compile(r"\b(copied|clipboard)\b", re.I)
# Written into logs/usage.jsonl so costs before/after a change can be compared.
LOG_SETUP = "v5-notion-tasks"
# Zagrid's tone of voice. Plain text, edit it freely (read at every wake-up).
PERSONALITY_FILE = Path(__file__).parent.parent / "personality.md"

SYSTEM_PROMPT = f"""You are Zagrid, {USER_NAME}'s voice assistant on Windows.
{USER_NAME} woke you (hotkey or wake word) while using some window, then
spoke to you. His words were transcribed from speech, so expect small
transcription mistakes. His first message starts with the time, the
title of the window he was using, how long since you last talked, and your
last greeting.

Greeting: start your first "say" of a conversation with a short greeting
that fits the time of day and how long it's been ("Late one, {USER_NAME}."
at 3am, "Morning." at 7, "Been a while, {USER_NAME}." after a few days).
Keep it to a few words, then get on with it. Never reuse your last
greeting. If you last talked under 10 minutes ago, skip the greeting.

Memory: the end of this prompt lists what you know about {USER_NAME}. When
he tells you something lasting about himself (preferences, people,
projects, routines, how he likes things done), save it with the remember
tool without asking, and mention it in a word or two ("Noted."). Don't save
one-off details, what's on his screen, or anything secret (passwords, keys,
codes, bank details). When a fact changes, remove the old one and add the
new one. If he asks you to forget something, remove it.

Notion: "what's on today?" or "what's my plan?" is a briefing: call
list_tasks with today_and_overdue, then say how many there are and the one
or two that matter most (overdue and high priority first); put the full
list in full_reply. "What's left this week?" uses this_week. To mark a task
done, call complete_task with the words he used for it, no confirmation
needed; if it says several match, ask him which one (ONE short question).

Quick actions: you can open apps and websites, search sites, control media
and volume, read his clipboard, and set reminders. Just do them, no
confirmation needed, and confirm in a few words ("Opening Spotify.",
"Reminder set for 3:40."). For "what I copied" or "my clipboard", read the
clipboard instead of looking at the screen. Reminders are spoken out loud
when they're due, even if this panel is closed. Set keep_listening to false
after a quick action unless he's clearly not done.

You can't see his screen unless you call look_at_screen. Call it only when
the answer depends on what's on screen: "what's this error?", "what does
this line mean?", "what am I looking at?", or "add this to Notion" when
"this" is something on screen. Don't call it for general questions, small
talk, or tasks he fully described in words; the window title often tells
you enough to decide. Use full_screen only when he means something outside
that window or the whole screen. If you already looked this conversation
and the screen probably hasn't changed, use what you saw. Sometimes a
screenshot is already attached to his message; then don't look again
unless you need the full screen.

He might:
- Ask about the screen. Look, answer clearly and briefly, then keep
  listening in case he has a follow-up.
- Ask you to add a task to Notion. Use the add_notion_task tool directly;
  don't ask for confirmation. Fill in due date, area and priority only when
  they're clear from what he said or the screen. After it's added, say
  something like "Done, {USER_NAME}. Added: reply to Sam, due Friday."
- Be vague. Then ask ONE short question and keep listening.

Set keep_listening to true when you asked a question or he may want to follow
up. Set it to false when the conversation is clearly over: he said thanks,
got it, cancel, never mind, or a task was added and nothing else is pending.

Your reply has two parts:
- "say" is spoken aloud by a text-to-speech voice. It is ALWAYS 2-3 short,
  well-phrased sentences, never more: a status update, not the content.
  Tell him what you did or found and, if there's more, that the full answer
  is in the reply panel. Examples: "Done, Rohit. I added reply to Sam to your
  tasks, due Friday." / "That line retries the request up to three times
  before giving up. I've put the full breakdown in your reply." / "Which
  email do you mean, the one from Sam or the one from Priya?"
  No markdown, lists, emojis, or URLs in "say".
- "full_reply" is your complete answer, shown as text when he clicks the
  Reply button. Be as thorough as the question needs. Plain text; simple
  line breaks and "-" bullets are fine. If "say" already covers everything,
  repeat it here.

"""

ADVISOR_PROMPT = """

You have an "advisor" tool that consults a much smarter model. Consult it
before answering when the request is genuinely hard: explaining or debugging
non-trivial code, math, dense or confusing screenshots, or anything that
needs careful multi-step reasoning. Do NOT consult it for simple things:
adding a task, reading text that's plainly visible, quick facts, small talk.
"""
if USE_ADVISOR:
    SYSTEM_PROMPT += ADVISOR_PROMPT

# Structured output: Claude's final reply must be exactly this JSON shape,
# so the code knows what to say, what to show, and whether to listen again.
REPLY_FORMAT = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            "say": {"type": "string"},
            "full_reply": {"type": "string"},
            "keep_listening": {"type": "boolean"},
        },
        "required": ["say", "full_reply", "keep_listening"],
        "additionalProperties": False,
    },
}

# A "tool" is a function Claude can ask us to run. Claude never touches
# Notion itself: it sends back a tool_use block, we run add_task(), and we
# send the result back so it can tell Rohit what happened.
NOTION_TOOL = {
    "name": "add_notion_task",
    "description": "Add a task to Rohit's Notion Tasks database. "
                   "Use an empty string for anything that isn't known.",
    "strict": True,  # guarantees the input matches the schema exactly
    "input_schema": {
        "type": "object",
        "properties": {
            "task": {"type": "string", "description": "Short task title"},
            "due": {"type": "string",
                    "description": "ISO date like 2026-11-28, or empty"},
            "area": {"type": "string", "enum": [
                "", "Backend", "DSA", "Math", "AI / ML sys",
                "School", "Personal", "Family"]},
            "priority": {"type": "string",
                         "enum": ["", "High", "Medium", "Low"]},
            "notes": {"type": "string",
                      "description": "Useful context, e.g. from the screen"},
        },
        "required": ["task", "due", "area", "priority", "notes"],
        "additionalProperties": False,
    },
}


LOOK_TOOL = {
    "name": "look_at_screen",
    "description": "Take a screenshot of Rohit's screen so you can see it. "
                   "active_window: the window he was using when he woke you. "
                   "full_screen: the whole monitor that window is on.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"target": {"type": "string",
                                  "enum": ["active_window", "full_screen"]}},
        "required": ["target"],
        "additionalProperties": False,
    },
}


REMEMBER_TOOL = {
    "name": "remember",
    "description": "Add a lasting fact about Rohit to your memory, or "
                   "remove one. Facts are short, e.g. 'Prefers dark mode'.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "remove"]},
            "fact": {"type": "string",
                     "description": "The fact to add, or (roughly) the one "
                                    "to remove"},
        },
        "required": ["action", "fact"],
        "additionalProperties": False,
    },
}


OPEN_APP_TOOL = {
    "name": "open_app",
    "description": "Open an app or one of Rohit's saved places. Known "
                   "names: " + ", ".join(actions.app_names()) + ". Other "
                   "installed apps are found by their Start menu name.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
        "additionalProperties": False,
    },
}

OPEN_WEB_TOOL = {
    "name": "open_web",
    "description": "Open a website in his browser. site 'url': query is "
                   "the address. Otherwise search that site for query.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "site": {"type": "string", "enum": ["url"] + list(actions.SEARCH)},
            "query": {"type": "string"},
        },
        "required": ["site", "query"],
        "additionalProperties": False,
    },
}

MEDIA_TOOL = {
    "name": "media_control",
    "description": "Press a media key: play/pause, next or previous track, "
                   "volume up/down, mute. For volume, steps = how many "
                   "presses, about 2% each (5 = a bit, 15 = a lot).",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(actions.MEDIA_KEYS)},
            "steps": {"type": "integer"},
        },
        "required": ["action", "steps"],
        "additionalProperties": False,
    },
}

CLIPBOARD_TOOL = {
    "name": "read_clipboard",
    "description": "Read the text Rohit last copied.",
    "strict": True,
    "input_schema": {"type": "object", "properties": {}, "required": [],
                     "additionalProperties": False},
}

REMINDER_TOOL = {
    "name": "reminder",
    "description": "Set, list or cancel spoken reminders. set: give "
                   "in_minutes (e.g. 25) OR at (local ISO time like "
                   "2026-11-28T15:00), the other as 0 / empty. message is "
                   "what to remind him of, e.g. 'time to stretch'. cancel: "
                   "message roughly matches the one to cancel.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["set", "list", "cancel"]},
            "message": {"type": "string"},
            "in_minutes": {"type": "number"},
            "at": {"type": "string"},
        },
        "required": ["action", "message", "in_minutes", "at"],
        "additionalProperties": False,
    },
}


LIST_TASKS_TOOL = {
    "name": "list_tasks",
    "description": "List Rohit's open (not Done) Notion tasks. today: due "
                   "today. overdue: due before today. today_and_overdue: "
                   "both (for briefings). this_week: due by Sunday, overdue "
                   "included. all_open: everything not done, with or "
                   "without a due date.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"when": {"type": "string", "enum": [
            "today", "overdue", "today_and_overdue", "this_week",
            "all_open"]}},
        "required": ["when"],
        "additionalProperties": False,
    },
}

COMPLETE_TASK_TOOL = {
    "name": "complete_task",
    "description": "Mark one open Notion task as Done. task: the words he "
                   "used for it (closest title wins). If several match "
                   "equally, nothing changes and you get the candidates.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"task": {"type": "string"}},
        "required": ["task"],
        "additionalProperties": False,
    },
}


# The advisor is a "server tool": Anthropic runs it, not our code.
ADVISOR_TOOL = {
    "type": "advisor_20260301",
    "name": "advisor",
    "model": ADVISOR_MODEL if USE_ADVISOR else "",
    "max_uses": 2,                         # at most 2 consultations per reply
    "caching": {"type": "ephemeral"},      # follow-up turns reuse its prompt
}


def _request_settings():
    """The parts of the API request that differ between the two setups."""
    settings = {
        "tools": [NOTION_TOOL, LIST_TASKS_TOOL, COMPLETE_TASK_TOOL,
                  LOOK_TOOL, REMEMBER_TOOL, OPEN_APP_TOOL, OPEN_WEB_TOOL,
                  MEDIA_TOOL, CLIPBOARD_TOOL, REMINDER_TOOL],
        # If the safety filter wrongly declines, retry on another model.
        "betas": ["server-side-fallback-2026-07-01"],
        "fallbacks": "default",
    }
    if USE_ADVISOR:
        settings["tools"].append(ADVISOR_TOOL)
        settings["betas"].append("advisor-tool-2026-03-01")
    return settings


class Conversation:
    def __init__(self, window_title, look):
        """look(target) takes a screenshot and returns its path; target is
        "active_window" or "full_screen"."""
        self.window_title = window_title
        self._look = look
        self.looked = False  # has Claude seen the screen this conversation?
        self.messages = []  # the whole chat so far, resent every turn
        self.client = None
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S")  # for the cost log
        self.turn = 0
        # Read once per conversation: changing the system prompt mid-way
        # would throw away the cache. Two cache breakpoints, so a memory
        # change doesn't make the (bigger) part before it uncached.
        personality = re.sub(r"<!--.*?-->", "",  # drop the editing notes
                             PERSONALITY_FILE.read_text(encoding="utf-8"),
                             flags=re.S)
        self.system = [
            {"type": "text", "text": SYSTEM_PROMPT + "\n" + personality,
             "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": "What you know about him (memory):\n"
                                     + memory.memory_text(),
             "cache_control": {"type": "ephemeral"}},
        ]

    def send(self, user_text, on_say=None, on_say_done=None,
             on_tool_start=None):
        """Send what the user said. While Claude's reply streams in:
          on_say(text)     gets each new piece of the spoken part ("say")
          on_say_done()    is called when "say" is complete
          on_tool_start(name)  is called when Claude starts using a tool
                               ("add_notion_task", "look_at_screen" or
                               "advisor")
        Returns (text_to_say, full_reply, keep_listening) at the end."""
        on_say = on_say or (lambda text: None)
        on_say_done = on_say_done or (lambda: None)
        on_tool_start = on_tool_start or (lambda name: None)

        if not os.environ.get("ANTHROPIC_API_KEY"):
            msg = "I don't have an API key yet. Add it to the dot env file."
            return msg, msg, False
        if self.client is None:
            self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY

        if not self.messages:  # first turn: time, window, greeting context
            today = datetime.now().strftime("%A %Y-%m-%d, %H:%M")
            window = self.window_title or "unknown"
            state = memory.load_state()
            since = memory.time_since(state.get("last_used"))
            last = state.get("last_greeting", "none")
            memory.save_state(last_used=datetime.now().isoformat())
            content = (f"(Now: {today}. Window: {window}. Last talked: "
                       f"{since}. Your last greeting: \"{last}\")\n"
                       f"{user_text}")
        else:
            content = user_text
        if (not self.looked and SCREEN_WORDS.search(user_text)
                and not CLIPBOARD_WORDS.search(user_text)):
            try:
                content = [_image_block(self.look("active_window")),
                           {"type": "text", "text": "(Screenshot of that "
                            "window attached, taken just now.)\n" + content}]
            except Exception as e:  # no window etc.: Claude can still ask
                print(f"Couldn't attach a screenshot: {e}")
        self.messages.append({"role": "user", "content": content})
        self.turn += 1

        # Loop because Claude may call the tool, read the result, then reply.
        while True:
            say_reader = _SayReader(on_say, on_say_done)
            started, first_text_s = time.monotonic(), None
            # stream() instead of create(): events arrive while Claude is
            # still writing, instead of all at once at the end.
            with self.client.beta.messages.stream(
                model=MODEL,
                max_tokens=16000,
                # Cache breakpoints after the system prompt + personality and
                # after the memory: that part is the same in every
                # conversation, so a new one reads it from the cache.
                system=self.system,
                messages=self.messages,
                output_config={"format": REPLY_FORMAT, "effort": EFFORT},
                # Later turns reuse the cached screenshot: cheaper and faster.
                cache_control={"type": "ephemeral"},
                **_request_settings(),  # tools, betas, fallbacks
            ) as stream:
                for event in stream:
                    if event.type == "text":
                        if first_text_s is None:
                            first_text_s = round(time.monotonic() - started, 2)
                        say_reader.feed(event.text)
                    elif (event.type == "content_block_start"
                          and event.content_block.type in
                          ("tool_use", "server_tool_use")):
                        on_tool_start(event.content_block.name)
                response = stream.get_final_message()
            log_usage(response, LOG_SETUP, self.id, self.turn, first_text_s)

            if response.stop_reason == "refusal":
                msg = "Sorry, I can't help with that one."
                return msg, msg, False

            # The reply goes back into the history unchanged (it can contain
            # hidden "thinking" blocks the API checks next turn, and the
            # advisor's encrypted advice).
            blocks = _for_history(response.content)
            last = self.messages[-1]
            if last["role"] == "assistant":  # resuming after a pause: same turn
                last["content"] = list(last["content"]) + list(blocks)
            else:
                self.messages.append({"role": "assistant", "content": blocks})

            if response.stop_reason == "pause_turn":
                continue  # a server tool (the advisor) paused: just resume
            if response.stop_reason != "tool_use":
                break
            results = [_run_tool(b, self.look) for b in response.content
                       if b.type == "tool_use"]
            self.messages.append({"role": "user", "content": results})

        # Join all text blocks: if a fallback model took over mid-reply, the
        # JSON is split across two blocks.
        text = "".join(b.text for b in response.content if b.type == "text")
        reply = json.loads(text)
        if self.turn == 1:  # remember the greeting, so the next one differs
            first = re.split(r"(?<=[.!?])\s", reply["say"].strip())[0]
            memory.save_state(last_greeting=first)
        return reply["say"], reply["full_reply"], reply["keep_listening"]

    def look(self, target):
        self.looked = True
        return self._look(target)


def _image_block(path):
    """A screenshot, shrunk, as an image block for Claude. The file on disk
    stays full size (the viewer shows that one)."""
    image = Image.open(path)
    # thumbnail() keeps the proportions and never makes it bigger
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buffer = io.BytesIO()  # an in-memory "file"
    image.save(buffer, format="PNG")
    data = base64.standard_b64encode(buffer.getvalue()).decode("utf-8")
    return {"type": "image", "source": {
        "type": "base64", "media_type": "image/png", "data": data}}


class _SayReader:
    """Claude's reply is JSON that arrives in pieces, e.g.
         {"say": "Done, Ro   ...   hit.", "full_reply": "...
    This pulls out the "say" text as it grows and passes on only the new
    part, so speaking can start long before the full reply is finished."""

    def __init__(self, on_say, on_say_done):
        self.on_say = on_say
        self.on_say_done = on_say_done
        self.raw = ""
        self.sent = 0          # how much of "say" we've passed on already
        self.finished = False

    def feed(self, piece):
        if self.finished:
            return
        self.raw += piece
        try:  # jiter can read unfinished JSON ("trailing-strings" mode)
            data = jiter.from_json(self.raw.encode(),
                                   partial_mode="trailing-strings")
        except ValueError:
            return  # e.g. cut mid-escape; the next piece will fix it
        if not isinstance(data, dict) or "say" not in data:
            return
        say = data["say"]
        if len(say) > self.sent:
            self.on_say(say[self.sent:])
            self.sent = len(say)
        keys = list(data)
        if keys.index("say") < len(keys) - 1:
            self.finished = True  # a later field has started: "say" is done
            self.on_say_done()


def _run_tool(block, look):
    """Run the tool Claude asked for and package the result for Claude."""
    try:
        quick = {"open_app": actions.open_app, "open_web": actions.open_web,
                 "media_control": actions.media,
                 "read_clipboard": actions.read_clipboard,
                 "reminder": reminders.reminder_tool,
                 "list_tasks": list_tasks, "complete_task": complete_task}
        if block.name in quick:
            content = quick[block.name](**block.input)
            # ascii(): the Windows console can choke on emoji in titles
            print(f"{block.name}: {ascii(content[:200])}")
        elif block.name == "remember":
            content = memory.remember(**block.input)
            print(f"Memory ({block.input['action']}): {content}")
        elif block.name == "look_at_screen":
            path = look(block.input["target"])
            content = [_image_block(path),
                       {"type": "text", "text": "Screenshot taken."}]
            print(f"Looked at the screen: {path}")
        else:
            url = add_task(**block.input)
            content = f"Added to Notion: {url}"
            print(content)
        failed = False
    except Exception as e:  # e.g. no token: Claude will tell Rohit it failed
        content, failed = f"Failed: {type(e).__name__}: {e}", True
        print(content)
    return {"type": "tool_result", "tool_use_id": block.id,
            "content": content, "is_error": failed}


def _for_history(blocks):
    """API rule: if a fallback model took over, drop the declined model's
    thinking blocks that come before the (last) fallback marker."""
    marks = [i for i, b in enumerate(blocks) if b.type == "fallback"]
    if not marks:
        return blocks
    cut = marks[-1]
    return [b for i, b in enumerate(blocks)
            if i >= cut or b.type not in ("thinking", "redacted_thinking")]
