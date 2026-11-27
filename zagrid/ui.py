"""The Zagrid corner panel (like Siri on a Mac). It never takes focus, so
you stay in the app you were using.

    [thumbnail]  (orb)  ||||||||||||  waveform              ✕
                 LISTENING            [ You said ] [ Reply ]

Conversation loop: listen -> transcribe -> think -> speak -> repeat."""
import contextlib
import ctypes
import math
import queue
import threading
import time
import tkinter as tk
import tkinter.font as tkfont

from PIL import Image, ImageTk

from zagrid import viewer
from zagrid.audio import Recorder
from zagrid.sentences import SentenceSplitter
from zagrid.speech import Speaker
from zagrid.theme import (BG, BORDER, DIM, FG, STATE_COLORS, SURFACE, blend,
                          round_corners, rounded_image)
from zagrid.transcribe import transcribe
from zagrid.vision import Conversation

MARGIN = 16            # gap from the screen edges
TICK_MS = 33           # redraw ~30 times per second
CLOSE_AFTER_MS = 3000  # when the conversation ends, close after 3 seconds

STATUS = {
    "listening": "Listening", "transcribing": "Transcribing",
    "thinking": "Thinking", "speaking": "Speaking", "done": "Done",
    "retry": "Didn't catch that, tap the orb", "error": "Something went wrong",
}

# Windows "extended window styles" (see make_non_activating)
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080   # no taskbar button, not in Alt+Tab
WS_EX_NOACTIVATE = 0x08000000   # clicking it doesn't steal focus


class Pill:
    """A rounded button drawn on a canvas. Dim and unclickable until enabled."""

    def __init__(self, parent, text, command, s):
        font = tkfont.Font(family="Segoe UI Semibold", size=9)
        self.w, self.h = font.measure(text) + int(24 * s), int(26 * s)
        self.text, self.font, self.command = text, font, command
        self.enabled, self.hover = False, False
        self.canvas = tk.Canvas(parent, width=self.w, height=self.h, bg=BG,
                                highlightthickness=0)
        self.canvas.bind("<Button-1>", lambda e: self.enabled and command())
        self.canvas.bind("<Enter>", lambda e: self._set_hover(True))
        self.canvas.bind("<Leave>", lambda e: self._set_hover(False))
        self.draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.canvas.config(cursor="hand2" if enabled else "")
        self.draw()

    def _set_hover(self, hover):
        self.hover = hover
        self.draw()

    def draw(self):
        c, r, w, h = self.canvas, self.h / 2, self.w, self.h
        c.delete("all")
        fill = blend(SURFACE, FG, 0.12) if self.enabled and self.hover else SURFACE
        # a pill = two circles + a rectangle between them
        for x in (r, w - r):
            c.create_oval(x - r, 0, x + r, h - 1, fill=fill, width=0)
        c.create_rectangle(r, 0, w - r, h - 1, fill=fill, width=0)
        c.create_text(w / 2, h / 2, text=self.text, font=self.font,
                      fill=FG if self.enabled else blend(DIM, BG, 0.4))


class ZagridWindow:
    def __init__(self, root, screen):
        """screen: a ScreenContext (what was in front of you at wake-up)."""
        self.root = root
        self.screen = screen
        self.screenshot_path = None   # set once Claude looks at the screen
        self.conversation = Conversation(screen.title, self.look)
        self.speaker = None           # a new Speaker for every reply
        self.recorder = None
        self.results = queue.Queue()  # background threads -> UI thread
        self.listen_after_speaking = False
        self.interrupted = False      # you tapped the orb while it spoke
        self.speak_levels = []        # voice loudness history for the bars
        self.prompt_text = ""         # what you said (last turn)
        self.reply_text = ""          # Zagrid's full reply (last turn)
        self.viewer = None            # the open center viewer, if any
        self.frame = 0                # animation clock

        # The app is DPI-aware, so sizes are real pixels: scale them for
        # 125%/150% screens.
        s = self.s = root.winfo_fpixels("1i") / 96
        self.orb_size = int(56 * s)
        self.wave_w, self.wave_h = int(230 * s), int(40 * s)

        self.win = tk.Toplevel(root, bg=BORDER)
        self.win.withdraw()                    # set it up hidden first
        self.win.overrideredirect(True)        # no title bar or borders
        self.win.attributes("-topmost", True)  # float above other windows
        self.win.attributes("-alpha", 0.97)
        body = tk.Frame(self.win, bg=BG, padx=int(14 * s), pady=int(12 * s))
        body.pack(padx=1, pady=1)              # 1px BORDER-colored outline

        # Left: rounded screenshot thumbnail (click to see it big). Only
        # shown once Claude has looked at the screen; see show_thumbnail().
        self.thumb = None
        self.thumb_label = tk.Label(body, bg=BG, cursor="hand2")
        self.thumb_label.bind("<Button-1>", lambda e: self.open_viewer(
            viewer.show_image, self.screenshot_path))

        # Orb: the mic button. Its look changes with the state.
        self.orb = tk.Canvas(body, width=self.orb_size, height=self.orb_size,
                             bg=BG, highlightthickness=0, cursor="hand2")
        self.orb.grid(row=0, column=1, rowspan=2)
        self.orb.bind("<Button-1>", lambda e: self.on_orb_click())

        # Top right: waveform + close button
        self.wave = tk.Canvas(body, width=self.wave_w, height=self.wave_h,
                              bg=BG, highlightthickness=0)
        self.wave.grid(row=0, column=2, columnspan=2, padx=(int(12 * s), 0))
        close = tk.Label(body, text="✕", bg=BG, fg=DIM, cursor="hand2",
                         font=("Segoe UI", 10))
        close.grid(row=0, column=4, sticky="ne", padx=(int(8 * s), 0))
        close.bind("<Button-1>", lambda e: self.close())
        close.bind("<Enter>", lambda e: close.config(fg=FG))
        close.bind("<Leave>", lambda e: close.config(fg=DIM))

        # Bottom right: status word + the two buttons
        self.status = tk.Label(body, bg=BG, fg=DIM,
                               font=("Segoe UI Semibold", 9))
        self.status.grid(row=1, column=2, sticky="w", padx=(int(14 * s), 0))
        pills = tk.Frame(body, bg=BG)
        pills.grid(row=1, column=3, columnspan=2, sticky="e")
        self.prompt_pill = Pill(pills, "You said", lambda: self.open_viewer(
            viewer.show_text, "You said", self.prompt_text), s)
        self.reply_pill = Pill(pills, "Reply", lambda: self.open_viewer(
            viewer.show_text, "Zagrid", self.reply_text), s)
        self.prompt_pill.canvas.pack(side="left", padx=(0, int(6 * s)))
        self.reply_pill.canvas.pack(side="left")

        self.place_top_right()
        self.make_non_activating()
        self.win.deiconify()  # show it, without focusing it
        self.start_listening()
        self.tick()

    # ---- window setup -------------------------------------------------
    def place_top_right(self):
        self.win.update_idletasks()  # so the size below is known
        x = self.win.winfo_screenwidth() - self.win.winfo_reqwidth() - MARGIN
        self.win.geometry(f"+{x}+{MARGIN}")
        round_corners(self.win)

    def make_non_activating(self):
        """Tell Windows this is a 'tool' window that never becomes the active
        window, so your keyboard focus stays in the app you were using."""
        hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id())
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)

    def show_thumbnail(self, path):
        self.screenshot_path = path
        s = self.s
        img = Image.open(path)
        img.thumbnail((int(76 * s), int(56 * s)))
        self.thumb = ImageTk.PhotoImage(rounded_image(img, int(8 * s)))
        self.thumb_label.config(image=self.thumb)
        self.thumb_label.grid(row=0, column=0, rowspan=2,
                              padx=(0, int(12 * s)))
        self.place_top_right()  # the panel got wider: keep it in the corner

    # ---- looking at the screen (runs on a background thread) ----------
    def look(self, target):
        """Called by Claude's look_at_screen tool. Returns the image path."""
        path = self.screen.look(full_screen=(target == "full_screen"),
                                hidden=self.hidden)
        self.results.put(("looked", path))  # UI thread shows the thumbnail
        return path

    @contextlib.contextmanager
    def hidden(self):
        """Make the panel invisible for a moment, so it isn't in the
        screenshot. tkinter only works on the UI thread, so ask it to."""
        ready = threading.Event()
        self.results.put(("alpha", (0.0, ready)))
        ready.wait(1.0)
        time.sleep(0.1)  # give Windows time to redraw what's behind it
        try:
            yield
        finally:
            self.results.put(("alpha", (0.97, None)))

    def open_viewer(self, show, *args):
        """Open the center viewer (only one at a time)."""
        if self.viewer and self.viewer.winfo_exists():
            self.viewer.destroy()
        self.viewer = show(self.root, *args)

    # ---- state changes ------------------------------------------------
    def set_state(self, state):
        self.state = state
        self.status.config(text=STATUS[state].upper(),
                           fg=blend(STATE_COLORS[state][0], FG, 0.25))

    def start_listening(self):
        self.interrupted = False
        self.recorder = Recorder()
        self.recorder.start()
        self.set_state("listening")

    def finish_listening(self):
        self.recorder.stop()
        self.set_state("transcribing")
        self.run_in_background("heard", transcribe, self.recorder.audio())

    def on_orb_click(self):
        if self.state == "listening":
            self.recorder.done.set()        # stop now; tick() handles the rest
        elif self.state == "speaking":
            self.interrupted = True
            self.speaker.stop()             # interrupt, then listen
        elif self.state in ("retry", "done", "error"):
            self.start_listening()          # talk again

    def ask(self, text):
        """Runs in the background. Claude's reply streams in, gets cut into
        sentences, and each sentence is spoken as soon as it's complete:
            Claude -> "say" pieces -> SentenceSplitter -> Speaker"""
        speaker = self.speaker = Speaker()
        splitter = SentenceSplitter()
        streamed = []

        def on_say(piece):
            streamed.append(piece)
            for sentence in splitter.feed(piece):
                speaker.say(sentence)

        def on_say_done():  # speak the last sentence now, not at the very end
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
            splitter.feed(say)
        for sentence in splitter.flush():
            speaker.say(sentence)
        speaker.finish()
        return full_reply, keep_listening

    def run_in_background(self, kind, func, *args):
        """Slow work (Whisper, Claude, speaking) runs off the UI thread so the
        panel doesn't freeze. The result comes back through self.results."""
        def work():
            try:
                self.results.put((kind, func(*args)))
            except Exception as e:  # show any error in the Reply viewer
                self.results.put(("error", f"{type(e).__name__}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def handle_result(self, kind, value):
        if kind == "heard":
            if not value and not self.conversation.messages:
                self.set_state("retry")     # first try: let him try again
                return
            if not value:                   # silence after a reply: done
                self.finish_conversation()
                return
            self.prompt_text = value
            self.prompt_pill.set_enabled(True)
            self.set_state("thinking")
            self.run_in_background("reply", self.ask, value)

        elif kind == "reply":  # Claude is finished (speech may still be going)
            full_reply, keep_listening = value
            self.reply_text = full_reply
            self.reply_pill.set_enabled(True)
            self.listen_after_speaking = keep_listening
            self.run_in_background("spoken", self.speaker.wait)

        elif kind == "spoken":
            if self.listen_after_speaking or self.interrupted:
                self.start_listening()      # wait for his reply
            else:
                self.finish_conversation()

        elif kind == "looked":
            self.show_thumbnail(value)

        elif kind == "alpha":
            alpha, ready = value
            self.win.attributes("-alpha", alpha)
            self.win.update_idletasks()
            if ready:
                ready.set()

        elif kind == "error":
            self.reply_text = value
            self.reply_pill.set_enabled(True)
            self.set_state("error")

    def finish_conversation(self):
        self.set_state("done")
        self.win.after(CLOSE_AFTER_MS, self.close_if_done)

    # ---- animation loop ------------------------------------------------
    def tick(self):
        if not self.win.winfo_exists():
            return
        if self.state == "listening" and self.recorder.done.is_set():
            self.finish_listening()
        if self.state == "thinking" and self.speaker and self.speaker.is_playing:
            self.speak_levels = []
            self.set_state("speaking")  # first sentence has started playing
        if self.state == "speaking":
            self.speak_levels.append(self.speaker.level())

        while not self.results.empty():
            self.handle_result(*self.results.get())

        self.frame += 1
        self.draw_wave()
        self.draw_orb()
        self.win.after(TICK_MS, self.tick)

    def voice_level(self):
        """Current loudness 0..1: yours while listening, Zagrid's while
        speaking (sqrt so quiet sounds still show)."""
        if self.state == "listening" and self.recorder.levels:
            level = self.recorder.levels[-1]
        elif self.state == "speaking" and self.speak_levels:
            level = self.speak_levels[-1]
        else:
            return 0.0
        return min(1.0, (level / 0.2) ** 0.5)

    def draw_orb(self):
        c = self.orb
        c.delete("all")
        mid = self.orb_size / 2
        color_a, color_b = STATE_COLORS[self.state]
        t = self.frame

        # How much the glow "breathes" depends on the state.
        if self.state in ("listening", "speaking"):
            pulse = self.voice_level()
        elif self.state in ("thinking", "transcribing"):
            pulse = 0.3 + 0.2 * math.sin(t * 0.12)
        else:
            pulse = 0.15

        core = mid * 0.52
        # Glow: rings fading from the state color into the background.
        for i in range(4, 0, -1):
            r = core + (mid - core) * (i / 4) * (0.55 + 0.45 * pulse)
            fade = 0.55 + 0.11 * i
            c.create_oval(mid - r, mid - r, mid + r, mid + r, width=0,
                          fill=blend(blend(color_a, color_b, i / 4), BG, fade))
        c.create_oval(mid - core, mid - core, mid + core, mid + core,
                      width=0, fill=blend(color_a, color_b, 0.35))

        if self.state in ("thinking", "transcribing"):
            # A spinning arc around the core.
            r = core + 3 * self.s
            c.create_arc(mid - r, mid - r, mid + r, mid + r, style="arc",
                         start=-t * 9 % 360, extent=100, width=2, outline=FG)
        if self.state == "done":
            u = core * 0.5  # check mark
            c.create_line(mid - u, mid, mid - u * 0.2, mid + u * 0.7,
                          mid + u, mid - u * 0.6, fill=FG,
                          width=max(2, int(2.5 * self.s)), capstyle="round",
                          joinstyle="round")
        else:
            self.draw_mic_icon(mid, core * 0.9)

    def draw_mic_icon(self, mid, u):
        """A little microphone: capsule + holder arc + stem."""
        c, w = self.orb, max(2, int(2 * self.s))
        c.create_line(mid, mid - u * 0.45, mid, mid + u * 0.05, fill=FG,
                      width=u * 0.42, capstyle="round")
        c.create_arc(mid - u * 0.4, mid - u * 0.45, mid + u * 0.4,
                     mid + u * 0.35, start=200, extent=140, style="arc",
                     outline=FG, width=w)
        c.create_line(mid, mid + u * 0.35, mid, mid + u * 0.55, fill=FG,
                      width=w)

    def draw_wave(self):
        """Rounded bars, newest on the right. Listening: your voice.
        Speaking: Zagrid's voice. Thinking: a travelling ripple."""
        c = self.wave
        c.delete("all")
        bar = max(3, int(4 * self.s))
        gap = max(2, int(3 * self.s))
        count = self.wave_w // (bar + gap)
        mid, tallest = self.wave_h / 2, self.wave_h - bar - 2
        color_a, color_b = STATE_COLORS[self.state]
        t = self.frame

        if self.state in ("listening", "speaking"):
            history = (self.recorder.levels if self.state == "listening"
                       else self.speak_levels)
            levels = history[-count:]
            levels = [0.0] * (count - len(levels)) + levels  # pad left
            heights = [min(1.0, (lv / 0.2) ** 0.5) for lv in levels]
        elif self.state in ("thinking", "transcribing"):
            heights = [0.25 * max(0.0, math.sin(t * 0.18 - i * 0.3)) ** 3
                       for i in range(count)]
        else:
            heights = [0.0] * count

        for i, h in enumerate(heights):
            x = i * (bar + gap) + bar / 2
            half = max(0.5, h * tallest / 2)
            color = blend(color_a, color_b, i / max(1, count - 1))
            if h < 0.05:  # resting bars are dim dots
                color = blend(color, BG, 0.7)
            c.create_line(x, mid - half, x, mid + half, fill=color,
                          width=bar, capstyle="round")

    def close_if_done(self):
        # Only close if you didn't tap the orb to keep talking.
        if self.win.winfo_exists() and self.state == "done":
            self.close()

    def close(self):
        if self.recorder:
            self.recorder.stop()
        if self.speaker:
            self.speaker.stop()
        self.win.destroy()
