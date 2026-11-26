"""Zagrid entry point.

Press Ctrl+Alt+Z: it screenshots the active window, opens the Zagrid popup,
listens to what you say, and asks Claude about it.
"""
import queue
import threading
import tkinter as tk

from pynput import keyboard

from zagrid.screenshot import save_screenshot
from zagrid.speech import load_voice
from zagrid.transcribe import load_model
from zagrid.ui import ZagridWindow

# tkinter only works from the main thread, but the hotkey fires on pynput's
# thread. So the hotkey just drops the screenshot path into this queue, and
# the main thread checks the queue 10 times a second.
captures = queue.Queue()


def on_hotkey():
    # Screenshot right away, before our own popup covers the window.
    path = save_screenshot()
    if path:
        print(f"Saved: {path}")
        captures.put(path)


def check_for_captures():
    while not captures.empty():
        ZagridWindow(root, captures.get())
    # Re-scheduling every 100ms also gives Python a chance to notice Ctrl+C.
    root.after(100, check_for_captures)


root = tk.Tk()
root.withdraw()  # hide the empty main window; we only show popups

# Load Whisper and the voice in the background now, so the first
# transcription and the first spoken sentence are fast.
threading.Thread(target=load_model, daemon=True).start()
threading.Thread(target=load_voice, daemon=True).start()

hotkeys = keyboard.GlobalHotKeys({"<ctrl>+<alt>+z": on_hotkey})
hotkeys.start()  # runs on its own thread

print("Zagrid running. Press Ctrl+Alt+Z to capture, Ctrl+C here to quit.")
check_for_captures()
try:
    root.mainloop()
except KeyboardInterrupt:
    pass
