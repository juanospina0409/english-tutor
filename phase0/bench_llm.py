"""Phase 0: measure local tutor models (speed + correction quality) via Ollama."""
import json
import sys
import time
from pathlib import Path

import httpx

OLLAMA = "http://127.0.0.1:11434/api/chat"
HERE = Path(__file__).resolve().parent
MODELS = sys.argv[1:] or ["gemma3:4b", "qwen3:4b"]

TUTOR = (
    "You are a friendly English conversation tutor for a Spanish-speaking B1 learner "
    "aiming for B2. Scenario: casual chat. Reply naturally in 1-3 short sentences and "
    "end with a follow-up question. Do not correct mistakes in your reply."
)
FEEDBACK = (
    "You are an English teacher. Analyse the learner sentence. Return JSON only: "
    '{"has_error": bool, "corrected": str, "errors": [{"wrong": str, "right": str, '
    '"why_es": str}], "more_natural": str, "vocab": [{"term": str, "meaning_es": str}]}. '
    "why_es and meaning_es in Spanish. If the sentence is correct, has_error=false, "
    "corrected equals the input, errors=[]."
)
SCHEMA_KEYS = {"has_error", "corrected", "errors", "more_natural", "vocab"}


def chat(model, system, user, fmt=None):
    body = {"model": model, "stream": True, "think": False, "keep_alive": "30m",
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "options": {"temperature": 0.3, "num_ctx": 4096}}
    if fmt:
        body["format"] = fmt
    t0, first, text, stats = time.perf_counter(), None, "", {}
    with httpx.stream("POST", OLLAMA, json=body, timeout=300) as r:
        for line in r.iter_lines():
            msg = json.loads(line)
            piece = msg.get("message", {}).get("content", "")
            if piece and first is None:
                first = time.perf_counter() - t0
            text += piece
            if msg.get("done"):
                stats = msg
    total = time.perf_counter() - t0
    tps = stats.get("eval_count", 0) / max(stats.get("eval_duration", 1) / 1e9, 1e-9)
    return text, first or total, total, tps


def check_feedback(raw, case):
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return False, False, None
    valid = SCHEMA_KEYS <= data.keys()
    detected = bool(data.get("has_error")) == case["has_error"]
    return valid, detected, data


def run(model, cases):
    chat(model, TUTOR, "Hi!")  # warm-up / load into RAM
    rows = []
    for case in cases:
        reply, ttft, r_total, tps = chat(model, TUTOR, case["text"])
        raw, _, f_total, _ = chat(model, FEEDBACK, case["text"], fmt="json")
        valid, detected, data = check_feedback(raw, case)
        rows.append({"input": case["text"], "expected_error": case["has_error"],
                     "reply": reply.strip(), "ttft_s": round(ttft, 2),
                     "reply_s": round(r_total, 2), "tokens_per_s": round(tps, 1),
                     "feedback_s": round(f_total, 2), "json_valid": valid,
                     "error_detected_ok": detected, "feedback": data})
        print(f"  {ttft:5.1f}s first | {r_total:5.1f}s reply | {f_total:5.1f}s card | "
              f"json={valid} ok={detected} | {case['text'][:45]}", flush=True)
    return rows


def summary(rows):
    n = len(rows)
    avg = lambda k: round(sum(r[k] for r in rows) / n, 2)  # noqa: E731
    return {"avg_ttft_s": avg("ttft_s"), "avg_reply_s": avg("reply_s"),
            "avg_feedback_s": avg("feedback_s"), "avg_tokens_per_s": avg("tokens_per_s"),
            "json_valid": f"{sum(r['json_valid'] for r in rows)}/{n}",
            "detection_ok": f"{sum(r['error_detected_ok'] for r in rows)}/{n}"}


def main():
    cases = json.loads((HERE / "cases_b1.json").read_text(encoding="utf-8"))
    out = {}
    for model in MODELS:
        print(f"== {model}", flush=True)
        rows = run(model, cases)
        out[model] = {"summary": summary(rows), "rows": rows}
        print(" ", out[model]["summary"], flush=True)
    dest = HERE / "results" / "llm.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
