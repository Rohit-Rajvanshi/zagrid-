"""The Zagrid corner panel: a small frameless webview window (web/panel.html)
that never takes focus, so you stay in the app you were using.

Conversation loop: listen -> transcribe -> think -> speak -> repeat.
The page only draws. All the logic is here, on one background thread per
conversation; anything else (clicks, Claude, Whisper) sends it an event."""
import base64
import contextlib
import ctypes
import ctypes.wintypes as wt
import io
import json
import queue
import threading
import time
from pathlib import Path

import webview
from PIL import Image

from zagrid.audio import Recorder
from zagrid.sentences import SentenceSplitter
from zagrid.speech import Speaker
from zagrid.transcribe import transcribe
from zagrid.vision import Conversation

WEB = Path(__file__).parent / "web"
MARGIN = 16          # gap from the screen edges, in real pixels
TICK = 1 / 30        # how often the loop checks on things
CLOSE_AFTER = 3.0    # seconds the "done" check stays before the panel hides

LABELS = {
    "listening": "Listening", "transcribing": "Transcribing",
    "thinking": "Thinking", "looking": "Looking at your screen",
    "speaking": "Speaking", "done": "Done",
    "retry": "Didn't catch that", "error": "Something went wrong",
}
HINTS = {
    "listening": "Say something, or tap the orb when you're done",
    "retry": "Tap the orb to try again",
}

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080   # no taskbar button, not in Alt+Tab
WS_EX_NOACTIVATE = 0x08000000   # clicking it doesn't steal focus


class _PanelApi:
    """What the page's JavaScript can call (window.pywebview.api.*).
    Names starting with _ are hidden from the page."""

    def __init__(self, panel):
        self._panel = panel

    def orb_click(self):
        self._panel.events.put(("click", None))

    def close(self):
        self._panel.events.put(("close", None))

    def open_viewer(self, which):
        self._panel.events.put(("viewer", which))

    def levels(self):
        return self._panel.levels()


class Panel:
    def __init__(self, on_open, on_close):
        """on_open / on_close: called when a conversation starts / ends
        (main.py pauses the wake word in between)."""
        self.on_open, self.on_close = on_open, on_close
        self.active = False
        self.events = queue.Queue()
        self.recorder = self.speaker = None
        self.viewer = None
        self.win = webview.create_window(
            "Zagrid", url=str(WEB / "panel.html"), js_api=_PanelApi(self),
            width=430, height=104, frameless=True, on_top=True, focus=False,
            hidden=True, resizable=False, background_color="#1C1727")

    # ---- window setup (once, after the GUI has started) ---------------
    def setup(self):
        self.win.events.loaded.wait(15)  # the page and its JavaScript
        while self.win.native is None:   # the real Windows window
            time.sleep(0.05)
        hwnd = self.hwnd = self.win.native.Handle.ToInt64()
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                              style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        _round_corners(hwnd)
        # Top-right corner of the main screen, in real pixels.
        rect, work = wt.RECT(), wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)  # work area
        x = work.right - (rect.right - rect.left) - MARGIN
        user32.SetWindowPos(hwnd, 0, x, work.top + MARGIN, 0, 0,
                            0x1 | 0x4 | 0x10)  # keep size, z-order; no focus

    def show(self):
        """Show without activating. pywebview's own show() calls
        Activate(), which would take focus from your app; the window's
        plain Show() doesn't (it has WS_EX_NOACTIVATE)."""
        self._on_gui_thread(self.win.native.Show)

    def hide(self):
        self._on_gui_thread(self.win.native.Hide)

    def _on_gui_thread(self, func):
        """Windows windows may only be touched by the thread that made them."""
        from System import Action  # .NET, via pythonnet (comes with pywebview)
        self.win.native.Invoke(Action(func))

    # ---- starting and ending a conversation ---------------------------
    def start(self, screen):
        """Open the panel for a new conversation. Ignored if one is on."""
        if self.active:
            return
        self.active = True
        self.on_open()
        threading.Thread(target=self._run, args=(screen,), daemon=True).start()

    def _run(self, screen):
        self.screen = screen
        self.conversation = Conversation(screen.title, self.look)
        self.screenshot_path = None
        self.prompt_text = self.reply_text = self.spoken = ""
        self.listen_after_speaking = self.interrupted = False
        self.close_at = None
        self._js("zagrid.reset()")
        self.show()
        self._js("zagrid.show()")
        self.start_listening()
        while self.active:
            try:
                self._tick()
            except Exception as e:  # never let the loop die silently
                self.handle("error", f"{type(e).__name__}: {e}")
            time.sleep(TICK)

    def close(self):
        if self.recorder:
            self.recorder.stop()
        if self.speaker:
            self.speaker.stop()
        self._js("zagrid.hide()")
        time.sleep(0.25)  # let the fade-out play
        self.hide()
        self.active = False
        self.on_close()

    # ---- the loop -------------------------------------------------------
    def _tick(self):
        if self.state == "listening" and self.recorder.done.is_set():
            self.finish_listening()
        if (self.state in ("thinking", "looking") and self.speaker
                and self.speaker.is_playing):
            self.set_state("speaking", None)  # the first sentence started
        while not self.events.empty() and self.active:
            self.handle(*self.events.get())
        if self.close_at and time.monotonic() > self.close_at \
                and self.state == "done":
            self.close()

    def set_state(self, state, caption=""):
        """caption None = keep the current caption."""
        self.state = state
        if caption == "":
            caption = HINTS.get(state, "")
        self._js(f"zagrid.setState({json.dumps(state)}, "
                 f"{json.dumps(LABELS[state])}, {json.dumps(caption)})")

    def start_listening(self):
        self.interrupted = False
        self.close_at = None
        self.recorder = Recorder()
        self.recorder.start()
        self.set_state("listening")

    def finish_listening(self):
        self.recorder.stop()
        self.set_state("transcribing", None)
        self._background("heard", transcribe, self.recorder.audio())

    def handle(self, kind, value):
        if kind == "heard":
            if not value and not self.conversation.messages:
                self.set_state("retry")       # first try: let him try again
            elif not value:                   # silence after a reply: done
                self.finish_conversation()
            else:
                self.prompt_text = value
                self._js("zagrid.enable('said')")
                self.set_state("thinking", f"“{value}”")
                self.spoken = ""
                self._background("reply", self.ask, value)

        elif kind == "say":                   # live subtitles
            self.spoken += value
            self._js(f"zagrid.setCaption({json.dumps(self.spoken)}, true)")

        elif kind == "reply":  # Claude is finished (speech may still play)
            self.reply_text, self.listen_after_speaking = value
            self._js("zagrid.enable('reply')")
            self._background("spoken", self.speaker.wait)

        elif kind == "spoken":
            if self.listen_after_speaking or self.interrupted:
                self.start_listening()
            else:
                self.finish_conversation()

        elif kind == "looking":
            self.set_state("looking", None)

        elif kind == "looked":
            self.screenshot_path = value
            self._js(f"zagrid.setThumb({json.dumps(_data_url(value, 160))})")
            if self.state == "looking":
                self.set_state("thinking", None)

        elif kind == "click":
            if self.state == "listening":
                self.recorder.done.set()      # stop now; _tick does the rest
            elif self.state == "speaking":
                self.interrupted = True
                self.speaker.stop()           # interrupt, then listen
            elif self.state in ("retry", "done", "error"):
                self.start_listening()        # talk again

        elif kind == "close":
            self.close()

        elif kind == "viewer":
            self.open_viewer(value)

        elif kind == "error":
            self.reply_text = value
            self._js("zagrid.enable('reply')")
            self.set_state("error", "Details are under Reply")

    def finish_conversation(self):
        self.set_state("done", None)
        self.close_at = time.monotonic() + CLOSE_AFTER

    # ---- talking to Claude (runs in the background) ---------------------
    def ask(self, text):
        """Claude's reply streams in, gets cut into sentences, and each
        sentence is spoken as soon as it's complete:
            Claude -> "say" pieces -> SentenceSplitter -> Speaker"""
        speaker = self.speaker = Speaker()
        splitter = SentenceSplitter()
        streamed = []

        def on_say(piece):
            streamed.append(piece)
            self.events.put(("say", piece))
            for sentence in splitter.feed(piece):
                speaker.say(sentence)

        def on_say_done():  # speak the last sentence now, not at the end
            for sentence in splitter.flush():
                speaker.say(sentence)

        def on_tool_start(name):  # don't sit in silence while a tool runs
            if name == "remember":
                return              # instant, and Claude says "Noted."
            if name == "advisor":
                speaker.say("Let me think about that one.")
            elif name == "look_at_screen":
                speaker.say("Let me take a look.")
            else:
                speaker.say("On it.")

        try:
            say, full_reply, keep_listening = self.conversation.send(
                text, on_say, on_say_done, on_tool_start)
        except Exception:
            speaker.stop()
            raise
        if not streamed:  # nothing streamed (no API key, refusal): say it all
            self.events.put(("say", say))
            splitter.feed(say)
        for sentence in splitter.flush():
            speaker.say(sentence)
        speaker.finish()
        return full_reply, keep_listening

    def _background(self, kind, func, *args):
        """Slow work runs off the loop thread; the result comes back as an
        event."""
        def work():
            try:
                self.events.put((kind, func(*args)))
            except Exception as e:
                self.events.put(("error", f"{type(e).__name__}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    # ---- looking at the screen (called by Claude's tool) ----------------
    def look(self, target):
        self.events.put(("looking", None))
        path = self.screen.look(full_screen=(target == "full_screen"),
                                hidden=self.hidden)
        self.events.put(("looked", path))
        return path

    @contextlib.contextmanager
    def hidden(self):
        """Hide the panel for a moment, so it isn't in the screenshot."""
        self.hide()
        time.sleep(0.15)  # give Windows time to redraw what's behind it
        try:
            yield
        finally:
            self.show()

    def levels(self):
        """Loudness right now, for the orb: your mic, and Zagrid's voice."""
        mic = self.recorder.levels[-1] if self.recorder and \
            self.recorder.levels else 0.0
        voice = self.speaker.level() if self.speaker else 0.0
        return {"mic": mic, "voice": voice}

    # ---- the center viewer ---------------------------------------------
    def open_viewer(self, which):
        if which == "screenshot":
            if not self.screenshot_path:
                return
            content = {"title": "What Zagrid saw",
                       "image": _data_url(self.screenshot_path, 2400)}
            w, h = Image.open(self.screenshot_path).size
            width = 1000
            height = min(int(width * h / w) + 90, 820)
        else:
            text = self.prompt_text if which == "said" else self.reply_text
            content = {"title": "You said" if which == "said" else "Reply",
                       "text": text}
            width, height = 640, 460
        if self.viewer:
            self.viewer.close()
        self.viewer = _Viewer(content, width, height)

    def _js(self, code):
        try:
            self.win.evaluate_js(code)
        except Exception as e:  # the page isn't loaded yet, etc.
            print(f"Panel: {e}")


class _Viewer:
    """A window in the center of the screen for the full reply, what you
    said, or the screenshot. It takes focus (you clicked to open it), so
    Esc closes it."""

    def __init__(self, content, width, height):
        api = _ViewerApi(content, self)
        self.win = webview.create_window(
            content["title"], url=str(WEB / "viewer.html"), js_api=api,
            width=width, height=height, frameless=True, on_top=True,
            background_color="#1C1727")
        threading.Thread(target=self._center_and_focus, daemon=True).start()

    def _center_and_focus(self):
        """Center it on the main screen (in real pixels) and give it the
        keyboard, so Esc works. Windows allows that because your click on
        the panel was the last input."""
        self.win.events.shown.wait(10)
        while self.win.native is None:
            time.sleep(0.05)
        hwnd = self.win.native.Handle.ToInt64()
        _round_corners(hwnd)
        rect, work = wt.RECT(), wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        user32.SystemParametersInfoW(0x30, 0, ctypes.byref(work), 0)
        w, h = rect.right - rect.left, rect.bottom - rect.top
        user32.SetWindowPos(hwnd, 0, (work.left + work.right - w) // 2,
                            (work.top + work.bottom - h) // 2, 0, 0, 0x1 | 0x4)
        user32.SetForegroundWindow(hwnd)

    def close(self):
        try:
            self.win.destroy()
        except Exception:
            pass  # already closed


class _ViewerApi:
    def __init__(self, content, viewer):
        self._content, self._viewer = content, viewer

    def content(self):
        return self._content

    def close(self):
        self._viewer.close()


def _data_url(path, max_side):
    """An image file as a data: URL the page can show, shrunk to max_side."""
    image = Image.open(path).convert("RGB")
    image.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + \
        base64.b64encode(buffer.getvalue()).decode()


def _round_corners(hwnd):
    """Ask Windows 11 to round the window's corners (no-op on Windows 10)."""
    DWMWA_WINDOW_CORNER_PREFERENCE, ROUND = 33, ctypes.c_int(2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(
        hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(ROUND),
        ctypes.sizeof(ROUND))
