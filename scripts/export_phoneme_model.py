"""One-time export of the wav2vec2 phoneme recogniser to ONNX, so the backend container
does not need torch.

Normally it runs in the `phonemes` compose service (profile "pronunciation"), which has
torch and transformers. It writes $MODELS_DIR/phonemes/{model.onnx,vocab.json}, mounted in
the backend at /models/phonemes, and does nothing when they are already there.

fp32 on purpose: int8 quantization (even MatMul-only, per channel) ran 2-3x faster but
changed the very vowels pronunciation feedback depends on (leave /liːv/ came out as /lv/).
"""

import json
import os
import shutil
from pathlib import Path

MODELS = Path(os.environ.get("MODELS_DIR", Path.home() / "english-tutor-models"))
REPO = "facebook/wav2vec2-lv-60-espeak-cv-ft"
OUT = MODELS / "phonemes"
FILES = ("model.onnx", "vocab.json")


def main() -> None:
    if all((OUT / name).is_file() for name in FILES):
        print("phoneme model already exported:", OUT)
        return
    tmp = MODELS / "phonemes.tmp"  # written here first: a half-done export never looks done
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    export(tmp)
    shutil.rmtree(OUT, ignore_errors=True)
    tmp.rename(OUT)
    print("written", sorted(p.name for p in OUT.iterdir()))


def export(out: Path) -> None:
    import torch
    from transformers import AutoModelForCTC, AutoProcessor

    print("downloading", REPO, "(1.2 GB) and exporting it to ONNX; this takes a few minutes")
    processor = AutoProcessor.from_pretrained(REPO)
    model = AutoModelForCTC.from_pretrained(REPO).eval()
    torch.onnx.export(
        model,
        (torch.zeros(1, 16000),),
        str(out / "model.onnx"),
        input_names=["input_values"],
        output_names=["logits"],
        dynamic_axes={"input_values": {1: "samples"}, "logits": {1: "frames"}},
        opset_version=17,
        dynamo=False,
    )
    vocab = processor.tokenizer.get_vocab()
    (out / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
