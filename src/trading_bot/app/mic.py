"""Ask out loud: record from the Mac's microphone and turn it into text, all on this Mac.

The page can't use the mic inside the app window, so the local server does it: sounddevice
records 16 kHz mono; it stops on a second click or after 2 seconds of silence (30 s at most);
faster-whisper (base.en, int8, CPU, downloaded once) transcribes it. Nothing leaves the Mac.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np

RATE = 16000
SILENCE_S = 2.0
MAX_S = 30.0
_state: dict[str, Any] = {"state": "idle", "text": "", "error": ""}
_stop = threading.Event()
_model: Any = None


def _whisper() -> Any:
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel("base.en", device="cpu", compute_type="int8")
    return _model


def transcribe(audio: np.ndarray) -> str:
    segs, _ = _whisper().transcribe(audio.astype(np.float32), language="en", vad_filter=True)
    return " ".join(s.text.strip() for s in segs).strip()


NO_SOUND = ("macOS isn't letting the app hear the mic yet. Open System Settings > Privacy & "
            "Security > Microphone and turn on Swift & Steady, then try again. Meanwhile, type "
            "your question or use Mac Dictation (press fn twice).")


def _record(max_s: float = MAX_S) -> None:
    import queue

    import sounddevice as sd
    q: queue.Queue[np.ndarray] = queue.Queue()
    chunks: list[np.ndarray] = []
    heard = False
    quiet = 0.0
    start = time.time()
    try:
        def got(data: np.ndarray, *_: Any) -> None:
            _state["audio"] = True
            q.put(data[:, 0].copy())
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=1600,
                            callback=got):
            while not _stop.is_set() and time.time() - start < max_s:
                try:
                    block = q.get(timeout=4.0)       # nothing at all for 4 s: mic is blocked
                except queue.Empty:
                    _state.update(state="error", error=NO_SOUND)
                    return
                chunks.append(block)
                loud = float(np.sqrt(np.mean(block ** 2)))
                if loud > 0.012:
                    heard, quiet = True, 0.0
                else:
                    quiet += len(block) / RATE
                if heard and quiet >= SILENCE_S:
                    break
                if not heard and time.time() - start > 8:
                    break
        audio = np.concatenate(chunks) if chunks else np.zeros(0, np.float32)
        if float(np.abs(audio).max(initial=0)) < 1e-5:
            _state.update(state="error", error=NO_SOUND)   # all zeros: permission not given
            return
        if not heard:
            _state.update(state="error", error="I didn't hear anything. Try again, a bit closer "
                          "to the Mac.")
            return
        _state.update(state="transcribing")
        text = transcribe(audio)
        _state.update(state="done", text=text,
                      error="" if text else "I couldn't make out any words.")
    except Exception as e:  # noqa: BLE001 - tell the page, it falls back to typing
        _state.update(state="error", error=f"The mic didn't work ({type(e).__name__}). Type your "
                      "question, or use Mac Dictation (press fn twice).")


def start() -> dict[str, Any]:
    if _state["state"] in ("listening", "transcribing"):
        return dict(_state)
    _stop.clear()
    _state.update(state="listening", text="", error="", since=time.time(), audio=False)
    threading.Thread(target=_record, daemon=True).start()
    return dict(_state)


def stop() -> dict[str, Any]:
    _stop.set()
    return dict(_state)


def status() -> dict[str, Any]:
    """While macOS's permission box is waiting, opening the mic just hangs: after 10 s with no
    sound at all, say so (the page then puts the cursor in the text box)."""
    if (_state["state"] == "listening" and not _state.get("audio")
            and time.time() - _state.get("since", time.time()) > 10):
        _stop.set()
        _state.update(state="error", error=NO_SOUND)
    return {k: _state[k] for k in ("state", "text", "error")}
