"""Record from the microphone until the user stops talking."""
import threading

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16_000      # Whisper expects 16 kHz audio
BLOCK = 800               # samples per chunk -> 20 chunks per second
SPEECH_LEVEL = 0.015      # loudness above this counts as "talking"
SILENCE_AFTER_SPEECH = 1.5  # seconds of quiet that mean "I'm done"
GIVE_UP_IF_SILENT = 8.0   # seconds to wait if the user never speaks
MAX_SECONDS = 30.0
# Which microphone to use: part of its name (list them with
# `python -m sounddevice`), plus "MME" so Windows converts its audio to the
# 16 kHz we ask for. None = the Windows default mic.
MIC = "fifine MME"


def mic_device():
    """MIC if it's plugged in, otherwise the Windows default."""
    if MIC:
        try:
            sd.query_devices(MIC, "input")
            return MIC
        except ValueError:
            print(f"Mic '{MIC}' not found, using the Windows default.")
    return None


class Recorder:
    """Records in the background. The UI reads `levels` to draw the waves."""

    def __init__(self):
        self.chunks = []      # raw audio pieces, joined at the end
        self.levels = []      # loudness of each chunk, for the waveform
        self.done = threading.Event()
        self._heard_speech = False
        self._quiet_chunks = 0
        self._stream = None

    def start(self):
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            blocksize=BLOCK, callback=self._on_audio, device=mic_device(),
        )
        self._stream.start()

    def stop(self):
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self.done.set()

    def audio(self):
        """All recorded audio as one 1-D array (what Whisper wants)."""
        if not self.chunks:
            return np.zeros(0, dtype="float32")
        return np.concatenate(self.chunks).flatten()

    def _on_audio(self, data, frames, time_info, status):
        # sounddevice calls this ~20x per second from its own thread.
        if self.done.is_set():
            return
        self.chunks.append(data.copy())
        level = float(np.sqrt(np.mean(data ** 2)))  # RMS = loudness
        self.levels.append(level)

        if level > SPEECH_LEVEL:
            self._heard_speech = True
            self._quiet_chunks = 0
        else:
            self._quiet_chunks += 1

        seconds_quiet = self._quiet_chunks * BLOCK / SAMPLE_RATE
        seconds_total = len(self.chunks) * BLOCK / SAMPLE_RATE
        if (
            (self._heard_speech and seconds_quiet > SILENCE_AFTER_SPEECH)
            or (not self._heard_speech and seconds_total > GIVE_UP_IF_SILENT)
            or seconds_total > MAX_SECONDS
        ):
            self.done.set()  # the UI notices and calls stop()
