"""Zagrid entry point.

Press Ctrl+Alt+Z (or say "Alexa"): it opens the Zagrid panel, listens to
what you say, and asks Claude. Claude looks at the window you were using
only if it needs to.
"""
import os
import signal
import threading

import webview
from pynput import keyboard

from zagrid import reminders
from zagrid.panel import Panel
from zagrid.screenshot import ScreenContext
from zagrid.speech import Speaker, load_voice
from zagrid.transcribe import load_model
from zagrid.vision import USER_NAME
from zagrid.wakeword import WakeWordListener


def on_hotkey():
    """Hotkey or wake word. Runs on pynput's / the mic's thread."""
    if panel.active:
        return  # a conversation is already going on
    # Note the window right away, before our own panel covers it. The
    # picture stays on this PC unless Claude asks to look.
    screen = ScreenContext()
    print(f"Woke up in: {screen.title or 'unknown window'}")
    panel.start(screen)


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


def started():
    """Runs once the window system is up (on its own thread)."""
    panel.setup()
    hotkeys.start()   # runs on its own thread
    wake.start()      # sounddevice runs it on its own thread
    # Reminders wait while a conversation is going on (the wake word is
    # paused then), so two voices never talk over each other.
    reminders.start(speak_reminder, busy=wake.paused.is_set)
    print('Zagrid running. Press Ctrl+Alt+Z or say "Alexa", '
          'Ctrl+C here to quit.')


# Load Whisper and the voice in the background now, so the first
# transcription and the first spoken sentence are fast.
threading.Thread(target=load_model, daemon=True).start()
threading.Thread(target=load_voice, daemon=True).start()

hotkeys = keyboard.GlobalHotKeys({"<ctrl>+<alt>+z": on_hotkey})
# The wake word does exactly what the hotkey does. It's paused while a
# conversation is on, so Zagrid can't wake itself up.
wake = WakeWordListener(on_hotkey)
panel = Panel(on_open=wake.paused.set, on_close=wake.paused.clear)

# The window system has to own the main thread, and doesn't pass Ctrl+C on
# by itself, so quit the whole program straight away on Ctrl+C.
signal.signal(signal.SIGINT, lambda *args: os._exit(0))
webview.start(started)
