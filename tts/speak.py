"""Render lesson lines to audio with Kokoro, an open-source voice model that runs locally (Apache 2.0).

Every app calls it through the same small JSON contract, so another engine can replace it as long as it
reads the same input and writes the same files:

    tts/.venv/bin/python tts/speak.py <lang> <out_dir>  < request.json

    lang     Kokoro language code: e = Spanish, z = Mandarin Chinese, p = Brazilian Portuguese, a = US English …
    request  {"voices": {"<speaker substring>": ["<voice>", <speed>], …},
              "default": ["<voice>", <speed>],
              "lines": [{"speaker": "…", "text": "…"}, …]}
    output   <out_dir>/<line index>.wav  (24 kHz mono)

    tts/.venv/bin/python tts/speak.py --warm <lang> <voice>…  downloads the model and those voices, once
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

RATE = 24000
REPO = "hexgrad/Kokoro-82M"


def voice_for(speaker: str, voices: dict, default):
    s = speaker.lower()
    return next((v for key, v in voices.items() if key.lower() in s), default)


def render(lang: str, request: dict, out: Path) -> int:
    pipe = KPipeline(lang_code=lang, repo_id=REPO)
    out.mkdir(parents=True, exist_ok=True)
    lines = request.get("lines", [])
    for i, line in enumerate(lines):
        voice, speed = voice_for(line.get("speaker", ""), request.get("voices", {}), request["default"])
        chunks = [a for _, _, a in pipe(line["text"], voice=voice, speed=speed)]
        if chunks:
            sf.write(out / f"{i}.wav", np.concatenate(chunks), RATE)
    return len(lines)


def main():
    args = sys.argv[1:]
    if len(args) >= 3 and args[0] == "--warm":
        pipe = KPipeline(lang_code=args[1], repo_id=REPO)
        for voice in args[2:]:
            list(pipe("ok", voice=voice))
        print(f"Kokoro ready ({args[1]}: {', '.join(args[2:])})")
    elif len(args) == 2:
        print(render(args[0], json.load(sys.stdin), Path(args[1])), "lines")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
