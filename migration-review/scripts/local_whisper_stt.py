"""Local-only Whisper wrapper for Hermes command STT on Windows."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import whisper


ALLOWED_MODELS = {"tiny", "base", "small", "medium", "large", "large-v2", "large-v3"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", default="small")
    parser.add_argument("--language", default="ru")
    args = parser.parse_args()

    source = Path(args.input).expanduser().resolve(strict=True)
    destination = Path(args.output).expanduser().resolve()
    model_name = args.model.strip().lower()
    language = args.language.strip().lower()

    if model_name not in ALLOWED_MODELS:
        raise ValueError(f"unsupported Whisper model: {model_name}")
    if not re.fullmatch(r"[a-z]{2,8}", language):
        raise ValueError("language must be a short alphabetic code")

    model = whisper.load_model(model_name)
    result = model.transcribe(str(source), language=language, fp16=False)
    transcript = str(result.get("text") or "").strip()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(transcript, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
