"""(+) Voice upload checks: container type from the bytes (not the client's content type) and duration.

WAV: RIFF/WAVE, duration = data chunk size / byte rate from the fmt chunk (any codec the fmt chunk describes).
M4A: ISO base media file (ftyp box), duration from moov/mvhd (timescale + duration, version 0 or 1). The moov
box may sit at the end of the file (no "faststart"), so the whole file is scanned; uploads are at most 5 MB.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Literal

AudioKind = Literal["wav", "m4a"]
CONTENT_TYPES: dict[AudioKind, Literal["audio/wav", "audio/mp4"]] = {"wav": "audio/wav", "m4a": "audio/mp4"}
M4A_BRANDS = frozenset(
    {b"M4A ", b"M4B ", b"mp42", b"mp41", b"isom", b"iso2", b"3gp4", b"3gp5", b"MSNV", b"dash"}
)


class AudioError(ValueError):
    """Not a WAV/M4A file, or its duration cannot be read."""


@dataclass(frozen=True)
class AudioInfo:
    kind: AudioKind
    duration_s: float

    @property
    def content_type(self) -> Literal["audio/wav", "audio/mp4"]:
        return CONTENT_TYPES[self.kind]


def sniff(data: bytes) -> AudioKind | None:
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in M4A_BRANDS:
        return "m4a"
    return None


def wav_duration(data: bytes) -> float:
    pos, byte_rate, data_size = 12, 0, -1
    while pos + 8 <= len(data):
        cid, size = data[pos : pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if cid == b"fmt " and size >= 16:
            byte_rate = struct.unpack_from("<I", data, body + 8)[0]
        elif cid == b"data":
            # streaming writers put 0 or 0xFFFFFFFF here: use the bytes actually present
            data_size = min(size, len(data) - body) if size not in (0, 0xFFFFFFFF) else len(data) - body
            break
        pos = body + size + (size & 1)
    if byte_rate <= 0 or data_size < 0:
        raise AudioError("WAV file has no fmt or data chunk")
    return data_size / byte_rate


def _boxes(data: bytes, start: int, end: int) -> list[tuple[bytes, int, int]]:
    """(type, body_start, body_end) of the boxes in data[start:end]."""
    out, pos = [], start
    while pos + 8 <= end:
        size, btype = struct.unpack_from(">I4s", data, pos)
        header = 8
        if size == 1:
            if pos + 16 > end:
                break
            size, header = struct.unpack_from(">Q", data, pos + 8)[0], 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            break
        out.append((btype, pos + header, pos + size))
        pos += size
    return out


def m4a_duration(data: bytes) -> float:
    for btype, b0, b1 in _boxes(data, 0, len(data)):
        if btype != b"moov":
            continue
        for ctype, c0, _c1 in _boxes(data, b0, b1):
            if ctype != b"mvhd":
                continue
            version = data[c0]
            if version == 1:
                timescale, duration = struct.unpack_from(">IQ", data, c0 + 4 + 16)
            else:
                timescale, duration = struct.unpack_from(">II", data, c0 + 4 + 8)
            if timescale <= 0:
                break
            return float(duration) / float(timescale)
    raise AudioError("M4A file has no readable moov/mvhd box")


def inspect(data: bytes) -> AudioInfo:
    kind = sniff(data)
    if kind is None:
        raise AudioError("not a WAV or M4A file")
    try:
        duration = wav_duration(data) if kind == "wav" else m4a_duration(data)
    except struct.error as exc:
        raise AudioError("audio file is truncated") from exc
    return AudioInfo(kind=kind, duration_s=round(duration, 3))
