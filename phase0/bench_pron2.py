"""Phase 0 v2: whole-utterance phonemes aligned to the reference script.

v1 cut audio per word with whisper timestamps (misaligned) and compared against the
whisper transcript (wrong reference). v2 decodes phonemes for the full recording and
globally aligns them to the espeak reference of the script, then scores each word.
"""
import json
import time

from bench_pron import EXPECTED_FLAGS, HERE, REC, SCRIPT, load, phonemes, to_wav

THRESHOLD = 0.34
# Lenient classes: reduced/near vowels and length marks should not count as errors.
CLASSES = [set("əɐʌɚɜ"), set("ɪi"), set("ʊu"), set("ɔɑɒoa"), set("eɛæ"), set("ɹr"), set("ɾtd")]


def norm(p: str) -> str:
    return p.replace("ː", "").replace("ˈ", "").replace("ˌ", "").replace("ᵻ", "ɪ")


def sub_cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if len(a) == 1 and len(b) == 1 and any(a in c and b in c for c in CLASSES):
        return 0.25
    return 1.0


def reference(text: str):
    from phonemizer import phonemize
    from phonemizer.separator import Separator
    words = [w.strip(".,!?").lower() for w in text.split()]
    ph = phonemize(words, language="en-us", backend="espeak", strip=True,
                   separator=Separator(phone=" ", word=""))
    return [(w, [norm(x) for x in p.split()]) for w, p in zip(words, ph)]


def align(ref, hyp):
    """Needleman-Wunsch; returns per-reference-token cost (0..1)."""
    n, m = len(ref), len(hyp)
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        D[i][0] = i
    for j in range(1, m + 1):
        D[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i][j] = min(D[i - 1][j] + 1, D[i][j - 1] + 0.5,
                          D[i - 1][j - 1] + sub_cost(ref[i - 1], hyp[j - 1]))
    cost, i, j = [0.0] * n, n, m
    while i > 0:
        if j > 0 and D[i][j] == D[i - 1][j - 1] + sub_cost(ref[i - 1], hyp[j - 1]):
            cost[i - 1] = sub_cost(ref[i - 1], hyp[j - 1]); i, j = i - 1, j - 1
        elif D[i][j] == D[i - 1][j] + 1:
            cost[i - 1] = 1.0; i -= 1
        else:
            j -= 1
    return cost


def score(text, heard):
    ref = reference(text)
    flat = [p for _, ps in ref for p in ps]
    cost = align(flat, [norm(x) for x in heard.split()])
    rows, k = [], 0
    for word, ps in ref:
        c = cost[k:k + len(ps)]; k += len(ps)
        d = round(sum(c) / max(len(c), 1), 2)
        rows.append({"word": word, "expected": " ".join(ps), "dist": d, "flag": d >= THRESHOLD})
    return rows


def main():
    stt, proc, model = load()
    out = {}
    for f in sorted(p for p in REC.iterdir() if p.is_file() and p.stem in SCRIPT):
        t0 = time.perf_counter()
        audio = to_wav(f)
        heard = phonemes(proc, model, audio)
        segs, _ = stt.transcribe(audio, beam_size=1)
        transcript = " ".join(s.text.strip() for s in segs)
        rows = score(SCRIPT[f.stem], heard)
        secs = round(time.perf_counter() - t0, 2)
        flagged = [f"{r['word']}({r['dist']})" for r in rows if r["flag"]]
        target = EXPECTED_FLAGS.get(f.stem)
        caught = any(r["word"] == target and r["flag"] for r in rows) if target else None
        out[f.stem] = {"script": SCRIPT[f.stem], "whisper": transcript, "heard": heard,
                       "secs": secs, "flagged": flagged, "target_caught": caught, "words": rows}
        print(f"{f.stem} {secs:4.1f}s whisper='{transcript}'\n    flagged={flagged} "
              f"target={target} caught={caught}", flush=True)
    (HERE / "results" / "pron2.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                                 encoding="utf-8")


if __name__ == "__main__":
    main()
