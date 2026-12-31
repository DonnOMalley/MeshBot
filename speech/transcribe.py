"""Turns speech into text on this computer. Run by MeshBot with its own Python.

Reads raw 16 kHz, mono, signed 16-bit little-endian audio on stdin and writes
``{"text": ...}`` to stdout. It lives apart from MeshBot so the model is only in
memory while it works. See ``requirements.txt``.
"""
from __future__ import annotations

import json
import os
import sys

import numpy
from faster_whisper import WhisperModel

_MODEL: str = "base.en"
_SAMPLE_SCALE: float = 32768.0


def main() -> None:
    """Transcribes stdin. The model is downloaded on first use."""
    models: str = os.path.expanduser("~/.local/share/omalleyland-stt/models")
    samples: numpy.ndarray = numpy.frombuffer(sys.stdin.buffer.read(), dtype="<i2")
    audio: numpy.ndarray = samples.astype(numpy.float32) / _SAMPLE_SCALE
    model: WhisperModel = WhisperModel(_MODEL, device="cpu", compute_type="int8", download_root=models)
    segments, _ = model.transcribe(audio, language="en", vad_filter=True)
    print(json.dumps({"text": " ".join(segment.text.strip() for segment in segments).strip()}))


if __name__ == "__main__":
    main()
