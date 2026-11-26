"""Turn recorded audio into text with Whisper, running locally."""
import threading

from faster_whisper import WhisperModel

MODEL_NAME = "base.en"  # English-only, ~140MB, downloaded once on first use

_model = None
_lock = threading.Lock()


def load_model():
    """Load Whisper once. Slow the first time (download), ~1s after that."""
    global _model
    with _lock:  # stops two threads loading it at the same time
        if _model is None:
            # int8 = smaller numbers -> faster on a normal CPU, tiny accuracy cost
            _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    return _model


def transcribe(audio):
    """audio: 1-D float32 numpy array at 16 kHz. Returns the spoken text."""
    if len(audio) == 0:
        return ""
    # vad_filter skips silent parts; without it Whisper "hears" words like
    # "You" or "Thank you." in pure silence.
    segments, _info = load_model().transcribe(audio, language="en",
                                              vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments).strip()
