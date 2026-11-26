"""A back-and-forth conversation with Claude about one screenshot.
Claude can answer questions about the screen, and add tasks to Notion."""
import base64
import json
import os
from datetime import datetime

import anthropic
from dotenv import load_dotenv

from zagrid.notion import add_task

load_dotenv()  # copies the values in .env into os.environ

MODEL = "claude-opus-5-5"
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


class Conversation:
    def __init__(self, screenshot_path):
        self.screenshot_path = screenshot_path
        self.messages = []  # the whole chat so far, resent every turn
        self.client = None

    def send(self, user_text):
        """Send what the user said.
        Returns (text_to_say, full_reply, keep_listening)."""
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
            response = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=[NOTION_TOOL],
                messages=self.messages,
                output_config={"format": REPLY_FORMAT},
                # Later turns reuse the cached screenshot: cheaper and faster.
                cache_control={"type": "ephemeral"},
                # If Claude's safety filter wrongly declines, retry on another
                # model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if response.stop_reason == "refusal":
                msg = "Sorry, I can't help with that one."
                return msg, msg, False

            # The reply goes back into the history unchanged (it can contain
            # hidden "thinking" blocks the API checks next turn).
            self.messages.append(
                {"role": "assistant", "content": _for_history(response.content)})

            if response.stop_reason != "tool_use":
                break
            results = [_run_tool(b) for b in response.content
                       if b.type == "tool_use"]
            self.messages.append({"role": "user", "content": results})

        text = next(b.text for b in response.content if b.type == "text")
        reply = json.loads(text)
        return reply["say"], reply["full_reply"], reply["keep_listening"]

    def _image_block(self):
        with open(self.screenshot_path, "rb") as f:
            data = base64.standard_b64encode(f.read()).decode("utf-8")
        return {"type": "image", "source": {
            "type": "base64", "media_type": "image/png", "data": data}}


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
