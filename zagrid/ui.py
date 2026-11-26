"""The Zagrid popup: screenshot preview, live mic waveform, and a spoken
conversation with Claude (listen -> transcribe -> think -> speak -> repeat)."""
import queue
import threading
import tkinter as tk

from PIL import Image, ImageTk

from zagrid.audio import Recorder
from zagrid.speech import Speaker
from zagrid.transcribe import transcribe
from zagrid.vision import Conversation

BG, FG, DIM, ACCENT = "#16161a", "#eeeeee", "#888888", "#e5484d"
WIDTH = 520
WAVE_H = 70
TICK_MS = 40          # redraw 25 times per second
CLOSE_AFTER_MS = 3000  # when the conversation ends, close after 3 seconds

STATUS = {
    "listening": "Listening... (click the mic to stop)",
    "transcribing": "Transcribing...",
    "thinking": "Thinking...",
    "speaking": "Speaking... (click the mic to interrupt)",
    "retry": "Didn't catch that. Click the mic to try again.",
    "done": "Done",
    "error": "Error",
}


class ZagridWindow:
    def __init__(self, root, screenshot_path):
        self.conversation = Conversation(screenshot_path)
        self.speaker = Speaker()
        self.recorder = None
        self.results = queue.Queue()  # background threads -> UI thread
        self.log = []                 # lines shown under the mic
        self.listen_after_speaking = False

        self.win = tk.Toplevel(root, bg=BG, padx=16, pady=16)
        self.win.title("Zagrid")
        self.win.attributes("-topmost", True)  # stay above other windows
        self.win.bind("<Escape>", lambda e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        # 1. Screenshot preview
        img = Image.open(screenshot_path)
        img.thumbnail((WIDTH, 260))
        self.thumb = ImageTk.PhotoImage(img)  # must keep a reference!
        tk.Label(self.win, image=self.thumb, bg=BG).pack()

        # 2. Status line
        self.status = tk.Label(self.win, bg=BG, fg=DIM, font=("Segoe UI", 10))
        self.status.pack(pady=(12, 4))

        # 3. Waveform
        self.wave = tk.Canvas(self.win, width=WIDTH, height=WAVE_H,
                              bg=BG, highlightthickness=0)
        self.wave.pack()

        # 4. Mic button
        self.mic = tk.Canvas(self.win, width=72, height=72, bg=BG,
                             highlightthickness=0, cursor="hand2")
        self.mic.pack(pady=8)
        self.mic.bind("<Button-1>", lambda e: self.on_mic_click())

        # 5. Captions: what you said and what Zagrid said
        self.text = tk.Label(self.win, bg=BG, fg=FG, font=("Segoe UI", 11),
                             wraplength=WIDTH, justify="left")
        self.text.pack(fill="x", pady=(8, 0))

        self.win.lift()
        self.win.focus_force()
        self.start_listening()
        self.tick()

    # ---- state changes ------------------------------------------------
    def set_state(self, state):
        self.state = state
        self.status.config(text=STATUS[state])

    def add_line(self, line):
        self.log = (self.log + [line])[-4:]  # keep the last 4 lines
        self.text.config(text="\n".join(self.log))

    def start_listening(self):
        self.recorder = Recorder()
        self.recorder.start()
        self.set_state("listening")

    def finish_listening(self):
        self.recorder.stop()
        self.set_state("transcribing")
        self.run_in_background("heard", transcribe, self.recorder.audio())

    def on_mic_click(self):
        if self.state == "listening":
            self.recorder.done.set()        # stop now; tick() handles the rest
        elif self.state == "speaking":
            self.listen_after_speaking = True
            self.speaker.stop()             # interrupt, then listen
        elif self.state in ("retry", "done"):
            self.start_listening()          # talk again

    def run_in_background(self, kind, func, *args):
        """Slow work (Whisper, Claude, speaking) runs off the UI thread so the
        window doesn't freeze. The result comes back through self.results."""
        def work():
            try:
                self.results.put((kind, func(*args)))
            except Exception as e:  # show any error in the window
                self.results.put(("error", f"{type(e).__name__}: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def handle_result(self, kind, value):
        if kind == "heard":
            if not value and not self.conversation.messages:
                self.set_state("retry")     # first try: let him try again
                return
            if not value:                   # silence after a reply: done
                self.set_state("done")
                self.win.after(CLOSE_AFTER_MS, self.close_if_done)
                return
            self.add_line(f"You: {value}")
            self.set_state("thinking")
            self.run_in_background("reply", self.conversation.send, value)

        elif kind == "reply":
            say, keep_listening = value
            self.add_line(f"Zagrid: {say}")
            self.listen_after_speaking = keep_listening
            self.set_state("speaking")
            self.run_in_background("spoken", self.speaker.speak, say)

        elif kind == "spoken":
            if self.listen_after_speaking:
                self.start_listening()      # wait for his reply
            else:
                self.set_state("done")
                self.win.after(CLOSE_AFTER_MS, self.close_if_done)

        elif kind == "error":
            self.set_state("error")
            self.add_line(value)

    # ---- the loop that keeps the window alive -------------------------
    def tick(self):
        if not self.win.winfo_exists():
            return
        if self.state == "listening" and self.recorder.done.is_set():
            self.finish_listening()

        while not self.results.empty():
            self.handle_result(*self.results.get())

        self.draw_wave()
        self.draw_mic(active=self.state == "listening")
        self.win.after(TICK_MS, self.tick)

    def draw_wave(self):
        """Bars for the recent loudness levels, newest on the right."""
        self.wave.delete("all")
        levels = self.recorder.levels if self.recorder else []
        bar, gap = 4, 2
        count = WIDTH // (bar + gap)
        mid = WAVE_H / 2
        for i, level in enumerate(levels[-count:]):
            # sqrt makes quiet speech visible without loud speech clipping
            h = max(2, min(1.0, (level / 0.2) ** 0.5) * (WAVE_H - 4))
            x = i * (bar + gap)
            self.wave.create_rectangle(x, mid - h / 2, x + bar, mid + h / 2,
                                       fill=ACCENT, width=0)

    def draw_mic(self, active):
        self.mic.delete("all")
        c = 36
        if active:  # a ring that grows with your voice
            level = self.recorder.levels[-1] if self.recorder.levels else 0
            r = 26 + min(1.0, (level / 0.2) ** 0.5) * 10
            self.mic.create_oval(c - r, c - r, c + r, c + r,
                                 outline=ACCENT, width=2)
        color = ACCENT if active else "#333338"
        self.mic.create_oval(c - 24, c - 24, c + 24, c + 24,
                             fill=color, width=0)
        self.mic.create_text(c, c, text="🎤", font=("Segoe UI Emoji", 16),
                             fill=FG)

    def close_if_done(self):
        # Only close if you didn't click the mic to keep talking.
        if self.win.winfo_exists() and self.state == "done":
            self.close()

    def close(self):
        if self.recorder:
            self.recorder.stop()
        self.speaker.stop()
        self.win.destroy()
