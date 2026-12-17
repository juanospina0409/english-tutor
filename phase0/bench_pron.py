"""Phase 0: per-word pronunciation check on the user's real recordings (local, free).

Pipeline: ffmpeg -> 16 kHz mono; whisper word timestamps; wav2vec2 phonemes per word;
compare against espeak-ng reference phonemes with a normalised edit distance.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
REC = HERE / "recordings"
MODELS = Path.home() / "english-tutor-models"
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))
REPO = "facebook/wav2vec2-lv-60-espeak-cv-ft"
THRESHOLD = 0.5  # word flagged when phoneme distance >= this
SCRIPT = {
    "01": "I'm comfortable working with a development team.",
    "02": "I think the weather is better in the south.",
    "03": "She usually eats vegetables and fish.",
    "04": "We walked through the beautiful village yesterday.",
    "05": "I would like a glass of water, please.",
    "06": "My favorite subject at school was chemistry.",
    "07": "The three thousand engineers thought it was a great idea.",
    "08": "I can't believe the specific results were so different.",
    "09": "He hasn't finished the schedule for the event.",
    "10": "I live in a big city, but I'd like to leave it.",
    "11": "I'm comfortable at work.",
    "12": "I thought about it.",
    "13": "I want to leave now.",
}
EXPECTED_FLAGS = {"11": "comfortable", "12": "thought", "13": "leave"}


def to_wav(src: Path) -> np.ndarray:
    dst = REC / "wav" / f"{src.stem}.wav"
    dst.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                    "-ac", "1", "-ar", "16000", str(dst)], check=True)
    audio, _ = sf.read(dst)
    return audio.astype(np.float32)


def distance(a: str, b: str) -> float:
    a, b = a.replace(" ", ""), b.replace(" ", "")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(len(a), len(b), 1)


def load():
    import torch
    from faster_whisper import WhisperModel
    from transformers import AutoModelForCTC, AutoProcessor
    torch.set_num_threads(8)
    return (WhisperModel("small.en", device="cpu", compute_type="int8", cpu_threads=8),
            AutoProcessor.from_pretrained(REPO), AutoModelForCTC.from_pretrained(REPO))


def phonemes(proc, model, chunk):
    import torch
    inputs = proc(chunk, sampling_rate=16000, return_tensors="pt")
    with torch.no_grad():
        ids = model(**inputs).logits.argmax(-1)
    return proc.batch_decode(ids)[0]


def analyse(stt, proc, model, audio):
    from phonemizer import phonemize
    segs, _ = stt.transcribe(audio, beam_size=1, word_timestamps=True)
    words = [w for s in segs for w in s.words]
    rows = []
    for w in words:
        clean = w.word.strip(" .,!?").lower()
        if not clean:
            continue
        lo, hi = max(int((w.start - 0.05) * 16000), 0), int((w.end + 0.05) * 16000)
        heard = phonemes(proc, model, audio[lo:hi]) if hi - lo > 1600 else ""
        ref = phonemize(clean, language="en-us", backend="espeak", strip=True)
        d = round(distance(heard, ref), 2)
        rows.append({"word": clean, "heard": heard, "expected": ref, "dist": d,
                     "flag": d >= THRESHOLD})
    return " ".join(w.word.strip() for w in words), rows


def main():
    stt, proc, model = load()
    files = sorted(p for p in REC.iterdir() if p.is_file() and p.stem in SCRIPT)
    out = {}
    for f in files:
        t0 = time.perf_counter()
        transcript, rows = analyse(stt, proc, model, to_wav(f))
        secs = round(time.perf_counter() - t0, 2)
        flagged = [r["word"] for r in rows if r["flag"]]
        target = EXPECTED_FLAGS.get(f.stem)
        out[f.stem] = {"script": SCRIPT[f.stem], "transcript": transcript, "secs": secs,
                       "flagged": flagged, "target_caught": (target in flagged) if target else None,
                       "words": rows}
        print(f"{f.stem} {secs:5.1f}s flagged={flagged} target={target}", flush=True)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "pron.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                                encoding="utf-8")


if __name__ == "__main__":
    main()
