"""Zagrid entry point.

Press Ctrl+Alt+Z (or say "Alexa"): it opens the Zagrid popup, listens to
what you say, and asks Claude. Claude looks at the window you were using
only if it needs to.
"""
import queue
import threading
import tkinter as tk

from pynput import keyboard

from zagrid import reminders
from zagrid.screenshot import ScreenContext
from zagrid.speech import Speaker, load_voice
from zagrid.transcribe import load_model
from zagrid.ui import ZagridWindow
from zagrid.vision import USER_NAME
from zagrid.wakeword import WakeWordListener

# tkinter only works from the main thread, but the hotkey fires on pynput's
# thread. So the hotkey just drops what was on screen into this queue, and
# the main thread checks the queue 10 times a second.
captures = queue.Queue()


def on_hotkey():
    # Note the window right away, before our own popup covers it. The
    # picture stays on this PC unless Claude asks to look.
    screen = ScreenContext()
    print(f"Woke up in: {screen.title or 'unknown window'}")
    captures.put(screen)


def check_for_captures():
    while not captures.empty():
        window = ZagridWindow(root, captures.get())
        # Stop listening for the wake word while we talk (so Zagrid can't
        # wake itself up), and start again once the popup is gone.
        wake.paused.set()
        window.win.bind(
            "<Destroy>",
            lambda e, w=window.win: e.widget is w and wake.paused.clear(),
        )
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

# The wake word does exactly what the hotkey does.
wake = WakeWordListener(on_hotkey)
wake.start()  # sounddevice runs it on its own thread


def speak_reminder(message, missed):
    """Runs on the reminder thread. The wake word is paused while it
    speaks, so Zagrid's voice can't wake it up."""
    print(f"Reminder: {message}")
    wake.paused.set()
    try:
        speaker = Speaker()
        missed = "you missed a reminder earlier: " if missed else ""
        speaker.say(f"Hey {USER_NAME}, {missed}{message}.")
        speaker.finish()
        speaker.wait()
    finally:
        wake.paused.clear()


# Reminders wait while a conversation is going on (the wake word is paused
# then), so two voices never talk over each other.
reminders.start(speak_reminder, busy=wake.paused.is_set)

print('Zagrid running. Press Ctrl+Alt+Z or say "Alexa", Ctrl+C here to quit.')
check_for_captures()
try:
    root.mainloop()
except KeyboardInterrupt:
    pass
