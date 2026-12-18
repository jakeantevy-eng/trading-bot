"""data: the voice engine (runs in .voice-venv: Chatterbox + Kokoro, free, on this Mac).

Usage: .voice-venv/bin/python company/voice/tts.py jobs.json
jobs.json: [{"who": "mia", "text": "...", "out": "path.mp3", "engine": "chatterbox"|"kokoro"}, ...]
Each line: sentence by sentence, joined with natural pauses (0.42 s after a statement, 0.55 s
after a question), a quiet breath before long lines, then trimmed, loudness-normalised (-16 LUFS),
lightly compressed, faded, 44.1 kHz MP3. One fixed voice per person (voices.json).
"""
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
CFG = json.loads((ROOT / "company" / "team" / "voices.json").read_text())
SR_OUT = 44100
_kokoro = None
_cb = None


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    out = []
    for p in parts:          # split very long sentences at a comma
        while len(p) > 220 and ", " in p[100:]:
            k = p.index(", ", 100) + 1
            out.append(p[:k])
            p = p[k:].strip()
        if p:
            out.append(p)
    return out


def kokoro(text, voice):
    global _kokoro
    if _kokoro is None:
        from kokoro import KPipeline
        _kokoro = {"a": KPipeline(lang_code="a"), "b": KPipeline(lang_code="b")}
    pipe = _kokoro["b" if voice.startswith("b") else "a"]
    chunks = [a for _, _, a in pipe(text, voice=voice, speed=0.95)]
    return np.concatenate([np.asarray(c) for c in chunks]), 24000


def chatterbox(text, who, k):
    global _cb
    import torch
    if _cb is None:
        import perth
        if getattr(perth, "PerthImplicitWatermarker", None) is None:  # its native part failed
            perth.PerthImplicitWatermarker = perth.DummyWatermarker
        from chatterbox.tts import ChatterboxTTS
        dev = "mps" if torch.backends.mps.is_available() else "cpu"
        _cb = ChatterboxTTS.from_pretrained(device=dev)
    p = CFG["people"][who]
    c = CFG["chatterbox"]
    torch.manual_seed(p["seed"] + k)
    wav = _cb.generate(text, audio_prompt_path=str(ROOT / p["ref"]), temperature=c["temperature"],
                       exaggeration=c["exaggeration"], cfg_weight=c["cfg_weight"])
    return wav.squeeze().cpu().numpy(), _cb.sr


def trim(a, sr, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if len(idx) == 0:
        return a
    pad = int(0.04 * sr)
    return a[max(0, idx[0] - pad): idx[-1] + pad]


def breath(sr, rng):
    n = int(sr * 0.22)
    noise = rng.standard_normal(n) * 0.004
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    return np.concatenate([noise * env, np.zeros(int(sr * 0.08))])


def render(job, rng):
    who, text = job["who"], job["text"]
    engine = job.get("engine") or CFG["people"][who]["engine"]
    sents = sentences(text)
    pieces, sr = [], None
    if engine == "chatterbox" and len(text) > 90:
        pieces.append(None)  # breath, once sr is known
    for k, s in enumerate(sents):
        if engine == "kokoro":
            a, sr = kokoro(s, CFG["people"][who]["kokoro"])
        else:
            a, sr = chatterbox(s, who, k)
        a = trim(np.asarray(a, dtype=np.float32), sr)
        pieces.append(a)
        if k < len(sents) - 1:
            gap = 0.55 if s.endswith("?") else 0.42
            pieces.append(np.zeros(int(sr * (gap + rng.uniform(-0.04, 0.06))), dtype=np.float32))
    if pieces and pieces[0] is None:
        pieces[0] = breath(sr, rng).astype(np.float32) if len(text) > 90 else np.zeros(1, np.float32)
    audio = np.concatenate([p for p in pieces if p is not None])
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    sf.write(tmp.name, audio, sr)
    p = CFG["people"][who]
    filt = []
    if engine == "chatterbox" and p.get("pitch_down"):
        filt.append(f"asetrate={sr}*0.89,aresample={sr},atempo=1/0.89")
    if engine == "chatterbox":
        filt.append(f"atempo={CFG['chatterbox']['atempo']}")
    filt += ["acompressor=threshold=-18dB:ratio=2:attack=20:release=200",
             "loudnorm=I=-16:TP=-1.5:LRA=11", "afade=t=in:d=0.03", "apad=pad_dur=0.12",
             f"aresample={SR_OUT}"]
    out = Path(job["out"])
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp.name, "-af", ",".join(filt),
                    "-ar", str(SR_OUT), "-b:a", "192k", str(out)], check=True)
    os.unlink(tmp.name)
    return str(out)


def main():
    jobs = json.loads(Path(sys.argv[1]).read_text())
    rng = np.random.default_rng(7)
    random.seed(7)
    for j in jobs:
        if Path(j["out"]).exists() and not j.get("force"):
            continue
        try:
            print("ok", render(j, rng), flush=True)
        except Exception as e:  # keep going; the app falls back to captions
            print("fail", j["out"], type(e).__name__, str(e)[:200], flush=True)


if __name__ == "__main__":
    main()
