"""Download the voice models into $MODELS_DIR, once. Run by the `models` compose service
before the backend starts; on later starts it only checks that the files are there.

- Kokoro (the tutor's voice): two files from the kokoro-onnx releases, checked by SHA-256.
- faster-whisper (speech to text): the live and final models, into the Hugging Face cache.

The phoneme model (pronunciation feedback) is exported by the `phonemes` service instead,
because it needs torch.
"""

import hashlib
import os
import sys
from pathlib import Path

import httpx

MODELS = Path(os.environ.get("MODELS_DIR", "/models"))
KOKORO_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
CHUNK = 1 << 20


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def fetch(url: str, dest: Path, expected: str) -> None:
    """Download to a temporary name and keep it only if the checksum matches."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"downloading {dest.name} ...", flush=True)
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as response:
        response.raise_for_status()
        with tmp.open("wb") as out:
            for block in response.iter_bytes(CHUNK):
                out.write(block)
    if sha256(tmp) != expected:
        tmp.unlink()
        sys.exit(f"{dest.name}: checksum mismatch, download rejected")
    tmp.rename(dest)


def kokoro() -> None:
    folder = MODELS / "kokoro"
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in KOKORO.items():
        path = folder / name
        if path.is_file() and path.stat().st_size > 0:
            continue
        fetch(KOKORO_URL + name, path, expected)


def whisper() -> None:
    from faster_whisper import download_model

    names = {os.environ.get("STT_MODEL", "base.en"), os.environ.get("STT_FINAL_MODEL", "small.en")}
    for name in sorted(names):
        try:  # already cached in $HF_HOME: works offline
            download_model(name, local_files_only=True)
        except Exception:  # noqa: BLE001 - not cached yet
            print(f"downloading whisper {name} ...", flush=True)
            download_model(name)


def main() -> None:
    kokoro()
    whisper()
    print("voice models ready in", MODELS)


if __name__ == "__main__":
    main()
