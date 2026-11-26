"""Speak sentences out loud with Kokoro, a natural-sounding voice that runs
locally. Sentences can be added while earlier ones are still playing."""
import queue
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from kokoro_onnx import Kokoro

MODELS = Path(__file__).parent.parent / "models"
VOICE = "af_heart"  # try others: af_bella, af_nicole, am_michael, bm_george...
SPEED = 1.05
SAMPLE_RATE = 24_000  # what Kokoro produces

_voice = None
_lock = threading.Lock()


def load_voice():
    """Load Kokoro once (~1s), and warm it up: the very first sentence it
    makes is slow, so we make a throwaway one at startup instead."""
    global _voice
    with _lock:  # stops two threads loading it at the same time
        if _voice is None:
            voice = Kokoro(str(MODELS / "kokoro-v1.0.onnx"),
                           str(MODELS / "voices-v1.0.bin"))
            voice.create("Ready.", voice=VOICE, speed=SPEED)
            _voice = voice
    return _voice


class Speaker:
    """One per reply. Two background threads form a little assembly line:
         say() -> [text queue] -> make audio -> [audio queue] -> play
    so sentence 2 is being made while sentence 1 plays: no gaps."""

    def __init__(self):
        self._text = queue.Queue()
        self._audio = queue.Queue()
        self._stopped = threading.Event()
        self.done = threading.Event()  # set when everything has been played
        self.error = None
        self._playing = None           # (audio, start time) of the current one
        threading.Thread(target=self._make_audio, daemon=True).start()
        threading.Thread(target=self._play_audio, daemon=True).start()

    def say(self, sentence):
        self._text.put(sentence)

    def finish(self):
        """No more sentences are coming."""
        self._text.put(None)

    def wait(self):
        """Block until everything is spoken (or stopped)."""
        self.done.wait()
        if self.error:
            raise self.error

    def stop(self):
        """Cut it off right now and drop anything still queued."""
        self._stopped.set()
        sd.stop()
        self._text.put(None)
        self._audio.put(None)

    @property
    def is_playing(self):
        return self._playing is not None

    def level(self):
        """Loudness of what's playing right now (for the animation)."""
        playing = self._playing
        if not playing:
            return 0.0
        audio, start = playing
        i = int((time.monotonic() - start) * SAMPLE_RATE)
        chunk = audio[i:i + 1200]  # the next 1/20th of a second
        return float(np.sqrt(np.mean(chunk ** 2))) if len(chunk) else 0.0

    def _make_audio(self):
        try:
            while not self._stopped.is_set():
                text = self._text.get()
                if text is None:
                    break
                audio, _rate = load_voice().create(text, voice=VOICE,
                                                   speed=SPEED)
                self._audio.put(audio)
        except Exception as e:
            self.error = e
        self._audio.put(None)  # tell the player there's nothing more

    def _play_audio(self):
        while not self._stopped.is_set():
            audio = self._audio.get()
            if audio is None:
                break
            self._playing = (audio, time.monotonic())
            sd.play(audio, SAMPLE_RATE)
            sd.wait()  # returns early if stop() calls sd.stop()
        self._playing = None
        self.done.set()
