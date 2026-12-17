"""Phase 0: re-score saved phonemes (no models) with tuned rules.

Changes vs v2: i/ɪ are distinct (leave vs live), function words are not scored,
and a second pass uses the whisper transcript as reference (free speech, no script).
"""
import json

import bench_pron2 as v2
from bench_pron import EXPECTED_FLAGS, HERE

v2.CLASSES = [set("əɐʌɚɜ"), set("ʊu"), set("ɔɑɒoa"), set("eɛæ"), set("ɹr"), set("ɾtd")]
v2.norm = lambda p: p.replace("ˈ", "").replace("ˌ", "").replace("ᵻ", "ɪ").replace("ː", "")
STOP = {"i", "i'm", "a", "the", "to", "of", "at", "it", "in", "and", "for", "is", "was",
        "were", "so", "but", "he", "she", "we", "my", "would", "i'd", "can't", "about"}


def flags(text, heard):
    return [f"{r['word']}({r['dist']})" for r in v2.score(text, heard)
            if r["flag"] and r["word"] not in STOP]


def main():
    data = json.loads((HERE / "results" / "pron2.json").read_text(encoding="utf-8"))
    for k, d in data.items():
        script_flags = flags(d["script"], d["heard"])
        free_flags = flags(d["whisper"], d["heard"])
        s_words = [w.strip(".,!?").lower() for w in d["script"].split()]
        w_words = {w.strip(".,!?").lower() for w in d["whisper"].split()}
        misheard = [w for w in s_words if w not in w_words and w not in STOP]
        t = EXPECTED_FLAGS.get(k)
        hit = t and (any(f.startswith(t + "(") for f in script_flags) or t in misheard)
        print(f"{k} script={script_flags} free={free_flags} misheard={misheard}"
              + (f"  target={t} caught={bool(hit)}" if t else ""))


if __name__ == "__main__":
    main()
