"""Listen to the microphone all the time and call a function on the wake word."""
import threading

import sounddevice as sd
from openwakeword.model import Model

from zagrid.audio import mic_device

# A ready-made word that ships with openWakeWord. Swap for our own
# "Zagrid" model later.
WAKE_WORD = "alexa"
SAMPLE_RATE = 16_000
FRAME = 1280      # openWakeWord checks 80 ms of audio at a time
THRESHOLD = 0.5   # score 0..1; raise it if it wakes up by mistake


class WakeWordListener:
    """Calls `on_wake()` (from the audio thread) each time it hears the word.

    While `paused` is set, audio is ignored, so Zagrid can't wake itself up
    by saying its own name, and one conversation can't start a second one.
    """

    def __init__(self, on_wake):
        self.on_wake = on_wake
        self.paused = threading.Event()
        # "onnx" because the default (tflite) doesn't run on Windows.
        self._model = Model(wakeword_models=[WAKE_WORD],
                            inference_framework="onnx")
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="int16",
            blocksize=FRAME, callback=self._on_audio, device=mic_device(),
        )

    def start(self):
        self._stream.start()

    def _on_audio(self, data, frames, time_info, status):
        if self.paused.is_set():
            return
        scores = self._model.predict(data[:, 0])  # {"alexa": 0.0..1.0}
        if max(scores.values()) > THRESHOLD:
            # The score stays high for a few frames after the word; reset so
            # one wake word triggers once, not three times.
            self._model.reset()
            self.on_wake()


if __name__ == "__main__":
    # Quick test: python -m zagrid.wakeword, then say the wake word.
    import time

    WakeWordListener(lambda: print("Heard it!")).start()
    print("Listening... say 'Alexa' (Ctrl+C to quit)")
    while True:
        time.sleep(1)
