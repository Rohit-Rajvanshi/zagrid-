"""A back-and-forth conversation with Claude about one screenshot.
Claude can answer questions about the screen, and add tasks to Notion."""
import base64
import io
import json
import os
from datetime import datetime

import anthropic
import jiter
from dotenv import load_dotenv
from PIL import Image

from zagrid.notion import add_task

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

SYSTEM_PROMPT = f"""You are Zagrid, {USER_NAME}'s voice assistant on Windows.
{USER_NAME} pressed a hotkey, which screenshotted the window in front of him,
then spoke to you about it. His words were transcribed from speech, so
expect small transcription mistakes.

He might:
- Ask about the screen ("what does this line mean?"). Answer clearly and
  briefly, then keep listening in case he has a follow-up.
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
                      "description": "Useful context from the screenshot"},
        },
        "required": ["task", "due", "area", "priority", "notes"],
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
        "tools": [NOTION_TOOL],
        # If the safety filter wrongly declines, retry on another model.
        "betas": ["server-side-fallback-2026-07-01"],
        "fallbacks": "default",
    }
    if USE_ADVISOR:
        settings["tools"].append(ADVISOR_TOOL)
        settings["betas"].append("advisor-tool-2026-03-01")
    return settings


class Conversation:
    def __init__(self, screenshot_path):
        self.screenshot_path = screenshot_path
        self.messages = []  # the whole chat so far, resent every turn
        self.client = None

    def send(self, user_text, on_say=None, on_say_done=None,
             on_tool_start=None):
        """Send what the user said. While Claude's reply streams in:
          on_say(text)     gets each new piece of the spoken part ("say")
          on_say_done()    is called when "say" is complete
          on_tool_start(name)  is called when Claude starts using a tool
                               ("add_notion_task" or "advisor")
        Returns (text_to_say, full_reply, keep_listening) at the end."""
        on_say = on_say or (lambda text: None)
        on_say_done = on_say_done or (lambda: None)
        on_tool_start = on_tool_start or (lambda name: None)

        if not os.environ.get("ANTHROPIC_API_KEY"):
            msg = "I don't have an API key yet. Add it to the dot env file."
            return msg, msg, False
        if self.client is None:
            self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY

        if not self.messages:  # first turn: attach the screenshot + date
            today = datetime.now().strftime("%A %Y-%m-%d, %H:%M")
            content = [self._image_block(),
                       {"type": "text", "text": f"(Now: {today})\n{user_text}"}]
        else:
            content = user_text
        self.messages.append({"role": "user", "content": content})

        # Loop because Claude may call the tool, read the result, then reply.
        while True:
            say_reader = _SayReader(on_say, on_say_done)
            # stream() instead of create(): events arrive while Claude is
            # still writing, instead of all at once at the end.
            with self.client.beta.messages.stream(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                messages=self.messages,
                output_config={"format": REPLY_FORMAT, "effort": EFFORT},
                # Later turns reuse the cached screenshot: cheaper and faster.
                cache_control={"type": "ephemeral"},
                **_request_settings(),  # tools, betas, fallbacks
            ) as stream:
                for event in stream:
                    if event.type == "text":
                        say_reader.feed(event.text)
                    elif (event.type == "content_block_start"
                          and event.content_block.type in
                          ("tool_use", "server_tool_use")):
                        on_tool_start(event.content_block.name)
                response = stream.get_final_message()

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
            results = [_run_tool(b) for b in response.content
                       if b.type == "tool_use"]
            self.messages.append({"role": "user", "content": results})

        # Join all text blocks: if a fallback model took over mid-reply, the
        # JSON is split across two blocks.
        text = "".join(b.text for b in response.content if b.type == "text")
        reply = json.loads(text)
        return reply["say"], reply["full_reply"], reply["keep_listening"]

    def _image_block(self):
        """The screenshot, shrunk, as an image block for Claude. The file on
        disk stays full size (the viewer shows that one)."""
        image = Image.open(self.screenshot_path)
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


def _run_tool(block):
    """Run the tool Claude asked for and package the result for Claude."""
    try:
        url = add_task(**block.input)
        content, failed = f"Added to Notion: {url}", False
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
