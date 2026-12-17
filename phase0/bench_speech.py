"""Phase 0: measure TTS (Kokoro), STT (faster-whisper) and phoneme recognition (wav2vec2).

Audio comes from Kokoro itself (clean synthetic speech), so this measures speed, not
accuracy on a real learner voice. Real recordings go through bench_pron.py.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
MODELS = Path.home() / "english-tutor-models"
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))
OUT = HERE / "results"
SENTENCES = [
    "That sounds great! How long have you been working as a developer?",
    "I'm comfortable explaining technical decisions in meetings, but I need more practice.",
]


def timed(fn, *args, **kwargs):
    t0 = time.perf_counter()
    value = fn(*args, **kwargs)
    return value, round(time.perf_counter() - t0, 2)


def bench_tts():
    from kokoro_onnx import Kokoro
    tts, load_s = timed(Kokoro, str(MODELS / "kokoro/kokoro-v1.0.onnx"),
                        str(MODELS / "kokoro/voices-v1.0.bin"))
    rows, wavs = [], []
    for i, text in enumerate(SENTENCES):
        for speed in (1.0, 0.75):
            (audio, sr), secs = timed(tts.create, text, voice="af_heart", speed=speed, lang="en-us")
            dur = len(audio) / sr
            rows.append({"text": text[:40], "speed": speed, "synth_s": secs,
                         "audio_s": round(dur, 2), "rtf": round(secs / dur, 2)})
            if speed == 1.0:
                path = OUT / f"tts_{i}.wav"
                sf.write(path, audio, sr)
                wavs.append(path)
    return {"load_s": load_s, "rows": rows}, wavs


def load_16k(wav):
    audio, sr = sf.read(wav)
    if sr != 16000:
        idx = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / sr))
        audio = np.interp(idx, np.arange(len(audio)), audio)
    return audio.astype(np.float32)


def bench_stt(wavs):
    from faster_whisper import WhisperModel
    out = {}
    for name in ("base.en", "small.en"):
        model, load_s = timed(WhisperModel, name, device="cpu", compute_type="int8", cpu_threads=8)
        rows = []
        for wav in wavs:
            audio = load_16k(wav)

            def run():
                segs, _ = model.transcribe(audio, beam_size=1, word_timestamps=True,
                                           vad_filter=True)
                return " ".join(s.text.strip() for s in segs)
            text, secs = timed(run)
            dur = sf.info(wav).duration
            rows.append({"text": text, "stt_s": secs, "rtf": round(secs / dur, 2)})
        out[name] = {"load_s": load_s, "rows": rows}
    return out


def bench_phonemes(wavs):
    import torch
    from phonemizer import phonemize
    from transformers import AutoModelForCTC, AutoProcessor
    repo = "facebook/wav2vec2-lv-60-espeak-cv-ft"
    (proc, model), load_s = timed(lambda: (AutoProcessor.from_pretrained(repo),
                                           AutoModelForCTC.from_pretrained(repo)))
    torch.set_num_threads(8)
    rows = []
    for wav, text in zip(wavs, SENTENCES):
        audio = load_16k(wav)

        def run():
            inputs = proc(audio, sampling_rate=16000, return_tensors="pt")
            with torch.no_grad():
                ids = model(**inputs).logits.argmax(-1)
            return proc.batch_decode(ids)[0]
        heard, secs = timed(run)
        expected = phonemize(text, language="en-us", backend="espeak", strip=True)
        rows.append({"phoneme_s": secs, "heard": heard, "expected": expected})
    return {"load_s": load_s, "rows": rows}


def main():
    OUT.mkdir(exist_ok=True)
    result = {}
    result["tts"], wavs = bench_tts()
    print("TTS", json.dumps(result["tts"], indent=1), flush=True)
    result["stt"] = bench_stt(wavs)
    print("STT", json.dumps(result["stt"], indent=1), flush=True)
    result["phonemes"] = bench_phonemes(wavs)
    print("PHONEMES", json.dumps(result["phonemes"], ensure_ascii=False, indent=1), flush=True)
    (OUT / "speech.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                     encoding="utf-8")


if __name__ == "__main__":
    main()
