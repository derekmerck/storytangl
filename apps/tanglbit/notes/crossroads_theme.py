"""Crossroads Inn theme: a four-voice chip score, written as MIDI and previewed by a chip synth.

The score is the asset (#770). The music-probe world serves ``crossroads_theme.mid``
to a synthesizing client such as a Playdate sequence. The WAV is only a
preview, rendered by reading the MIDI file back so it plays exactly what was written.
It goes to ``tmp/tanglbit-theme/``, which is gitignored.

Voices follow the NES channel set:

- ch 0: pulse, 25% duty, lead
- ch 1: pulse, 50% duty, broken chords
- ch 2: triangle, bass (4-bit stepped, like the NES triangle)
- ch 9: noise, drums (General MIDI keys 36 kick, 38 snare, 42 hat)

Each note releases a little early, because Playdate forum reports say repeated
notes can merge into one.

Run from the repository root: ``python apps/tanglbit/notes/crossroads_theme.py``
(needs numpy).
"""
from __future__ import annotations

import struct
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
PREVIEW_DIR = ROOT / "tmp" / "tanglbit-theme"
TPQ = 480  # ticks per quarter note
E = TPQ // 2  # one eighth
QUARTER_BPM = 88 * 1.5  # 6/8 felt in two, dotted quarter = 88

# ---- the score: D Dorian, 6/8. A is bars 1-8, B is bars 9-16; bar 16 turns back to bar 1.
CHORDS = ["Dm", "C", "Dm", "Am", "Dm", "C", "G", "A",
          "F", "C", "G", "Dm", "F", "C", "G", "A"]
R = None
MELODY = [  # (MIDI note or rest, eighths); each bar sums to 6
    [(69, 2), (74, 1), (77, 2), (76, 1)],
    [(74, 2), (72, 1), (67, 2), (72, 1)],
    [(74, 1), (76, 1), (77, 1), (81, 2), (77, 1)],
    [(76, 3), (72, 2), (69, 1)],
    [(69, 2), (74, 1), (77, 2), (81, 1)],
    [(79, 2), (76, 1), (72, 2), (76, 1)],
    [(74, 1), (71, 1), (67, 1), (71, 2), (74, 1)],
    [(73, 3), (76, 2), (R, 1)],
    [(72, 1), (77, 1), (81, 1), (79, 2), (77, 1)],
    [(76, 3), (79, 2), (76, 1)],
    [(74, 1), (79, 1), (83, 1), (81, 2), (79, 1)],
    [(77, 3), (74, 3)],
    [(72, 1), (77, 1), (81, 1), (84, 2), (81, 1)],
    [(79, 2), (76, 1), (72, 2), (76, 1)],
    [(74, 2), (71, 1), (74, 2), (79, 1)],
    [(76, 1), (73, 1), (69, 1), (64, 2), (R, 1)],
]
TRIADS = {"Dm": (2, 5, 9), "C": (0, 4, 7), "Am": (9, 0, 4), "G": (7, 11, 2),
          "A": (9, 1, 4), "F": (5, 9, 0)}
BASS_ROOTS = {"Dm": 38, "C": 36, "Am": 45, "G": 43, "A": 45, "F": 41}
KICK, SNARE, HAT = 36, 38, 42


def arpeggio(chord: str) -> list[int]:
    """Chord tones voiced inside [48, 60), then up and back: 1 3 5 8 5 3."""
    v = sorted(48 + (pc - 48) % 12 for pc in TRIADS[chord])
    return [v[0], v[1], v[2], v[0] + 12, v[2], v[1]]


def score() -> dict[int, list[tuple[int, int, int, int]]]:
    """Per channel: (start tick, length in ticks, note, velocity)."""
    tracks: dict[int, list[tuple[int, int, int, int]]] = {0: [], 1: [], 2: [], 9: []}
    for bar, chord in enumerate(CHORDS):
        t0 = bar * 6 * E
        assert sum(d for _, d in MELODY[bar]) == 6, bar
        t = t0
        for note, d in MELODY[bar]:
            if note is not None:
                tracks[0].append((t, int(d * E * 0.86), note, 100 if t == t0 else 88))
            t += d * E
        for k, note in enumerate(arpeggio(chord)):
            tracks[1].append((t0 + k * E, int(E * 0.7), note, 64 if k in (0, 3) else 52))
        root = BASS_ROOTS[chord]
        fifth = root + 7 if root + 7 <= 47 else root - 5
        for start, d, note in ((0, 3, root), (3, 2, fifth), (5, 1, root + 12)):
            tracks[2].append((t0 + start * E, int(d * E * 0.92), note, 90))
        fill = bar in (7, 15)
        kit = [KICK, HAT, HAT, SNARE, SNARE if fill else HAT, SNARE if fill else HAT]
        for k, note in enumerate(kit):
            vel = {KICK: 96, SNARE: 84, HAT: 44}[note] + (k * 4 if fill and k > 3 else 0)
            tracks[9].append((t0 + k * E, 60, note, vel))
    return tracks


# ---- Standard MIDI File, type 1 -------------------------------------------------------
NAMES = {0: "Pulse 1 (lead)", 1: "Pulse 2 (chords)", 2: "Triangle (bass)", 9: "Noise (drums)"}
GM_PROGRAMS = {0: 80, 1: 80, 2: 38}  # for General MIDI players: square lead, synth bass


def vlq(n: int) -> bytes:
    out = [n & 0x7F]
    while n > 0x7F:
        n >>= 7
        out.append((n & 0x7F) | 0x80)
    return bytes(reversed(out))


def read_vlq(data: bytes, pos: int) -> tuple[int, int]:
    value = 0
    while True:
        byte = data[pos]
        pos += 1
        value = (value << 7) | (byte & 0x7F)
        if byte < 0x80:
            return value, pos


def meta(kind: int, data: bytes) -> bytes:
    return bytes([0xFF, kind]) + vlq(len(data)) + data


def track_chunk(events: list[tuple[int, int, bytes]]) -> bytes:
    """events are (tick, order, message); note-offs (order 0) precede note-ons (order 1)."""
    body, last = b"", 0
    for tick, _, msg in sorted(events, key=lambda e: (e[0], e[1])):
        body += vlq(tick - last) + msg
        last = tick
    body += vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def write_midi(path: Path) -> None:
    tempo = int(60_000_000 / QUARTER_BPM)
    chunks = [track_chunk([(0, 0, meta(0x03, b"Crossroads Inn")),
                           (0, 0, meta(0x51, tempo.to_bytes(3, "big"))),
                           (0, 0, meta(0x58, bytes([6, 3, 36, 8])))])]
    for ch, notes in score().items():
        events = [(0, 0, meta(0x03, NAMES[ch].encode()))]
        if ch in GM_PROGRAMS:
            events.append((0, 0, bytes([0xC0 | ch, GM_PROGRAMS[ch]])))
        for start, length, note, vel in notes:
            events.append((start, 1, bytes([0x90 | ch, note, vel])))
            events.append((start + length, 0, bytes([0x80 | ch, note, 0])))
        chunks.append(track_chunk(events))
    path.write_bytes(b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), TPQ) + b"".join(chunks))


def read_midi(path: Path) -> tuple[list[tuple[int, float, float, int, int]], float]:
    """Notes as (channel, start s, end s, note, velocity), and the loop length in seconds."""
    data = path.read_bytes()
    _, _, _, ntracks, tpq = struct.unpack(">4sIHHH", data[:14])
    pos, tempo, notes, end_tick = 14, 500_000, [], 0
    for _ in range(ntracks):
        end = pos + 8 + struct.unpack(">I", data[pos + 4:pos + 8])[0]
        pos, tick, status, held = pos + 8, 0, 0, {}
        while pos < end:
            delta, pos = read_vlq(data, pos)
            tick += delta
            if data[pos] == 0xFF:
                kind = data[pos + 1]
                length, pos = read_vlq(data, pos + 2)
                if kind == 0x51:
                    tempo = int.from_bytes(data[pos:pos + 3], "big")
                pos += length
                continue
            if data[pos] & 0x80:
                status, pos = data[pos], pos + 1
            kind, ch = status & 0xF0, status & 0x0F
            if kind in (0x80, 0x90):
                note, vel, pos = data[pos], data[pos + 1], pos + 2
                if kind == 0x90 and vel:
                    held[(ch, note)] = (tick, vel)
                else:
                    start, v = held.pop((ch, note))
                    notes.append((ch, start, tick, note, v))
            else:
                pos += 1 if kind in (0xC0, 0xD0) else 2
        end_tick = max(end_tick, tick)
        pos = end
    sec = tempo / 1e6 / tpq
    bars = len(CHORDS)
    return [(c, s * sec, e * sec, n, v) for c, s, e, n, v in notes], bars * 6 * (tpq // 2) * sec


# ---- chip synth preview --------------------------------------------------------------
SR = 44100


def lfsr(short: bool) -> np.ndarray:
    """The NES noise channel's 15-bit shift register, long or short mode."""
    reg, out, tap = 1, [], 6 if short else 1
    for _ in range(93 if short else 32767):
        bit = (reg ^ (reg >> tap)) & 1
        reg = (reg >> 1) | (bit << 14)
        out.append(1.0 if reg & 1 else -1.0)
    return np.array(out)


NOISE = {False: lfsr(False), True: lfsr(True)}


def voice(ch: int, dur: float, note: int, vel: int) -> np.ndarray:
    if ch == 9:
        t = np.arange(int(0.16 * SR)) / SR
        if note == KICK:
            f = 60 + 140 * np.exp(-t / 0.03)
            body = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t / 0.06)
            sig = 0.5 * NOISE[False][(t * 2500).astype(int) % 32767] * np.exp(-t / 0.035)
            sig = sig + 0.8 * body
        elif note == SNARE:
            sig = NOISE[False][(t * 14000).astype(int) % 32767] * np.exp(-t / 0.07)
        else:
            sig = NOISE[True][(t * 44000).astype(int) % 93] * np.exp(-t / 0.018)
        return sig * vel / 127
    t = np.arange(int((dur + 0.02) * SR)) / SR
    f = 440 * 2 ** ((note - 69) / 12) * np.ones_like(t)
    if ch == 0 and dur > 0.3:  # delayed vibrato on held lead notes
        f *= 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.clip((t - 0.15) / 0.1, 0, 1)
    phase = np.cumsum(f) / SR
    if ch in (0, 1):
        sig = np.where(phase % 1 < (0.25 if ch == 0 else 0.5), 1.0, -1.0)
        env = 0.6 + 0.4 * np.exp(-t / 0.18)
    else:
        tri = 1 - 4 * np.abs((phase + 0.25) % 1 - 0.5)
        sig, env = np.round((tri + 1) / 2 * 15) / 15 * 2 - 1, 1.0
    gate = np.clip((dur - t) / 0.01 + 1, 0, 1) * np.clip(t / 0.003, 0, 1)
    return sig * env * gate * vel / 127


def render_preview(midi: Path, wav: Path, loops: int = 2) -> None:
    notes, loop = read_midi(midi)
    total = int((loop * loops + 0.5) * SR)
    mix = {ch: np.zeros(total) for ch in (0, 1, 2, 9)}
    for k in range(loops):
        for ch, start, end, note, vel in notes:
            i0 = int((start + k * loop) * SR)
            sig = voice(ch, end - start, note, vel)[: max(0, total - i0)]
            mix[ch][i0:i0 + len(sig)] += sig
    out = 0.26 * mix[0] + 0.12 * mix[1] + 0.34 * mix[2] + 0.17 * mix[9]
    a = np.exp(-2 * np.pi * 9000 / SR)  # gentle one-pole low-pass, like a console output stage
    y, acc = np.empty_like(out), 0.0
    for i, x in enumerate(out):
        acc = (1 - a) * x + a * acc
        y[i] = acc
    y -= np.convolve(y, np.ones(2205) / 2205, mode="same")  # remove DC drift
    y *= 0.89 / np.abs(y).max()
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    midi = ROOT / "worlds/tanglbit_music_probe/media/crossroads_theme.mid"
    write_midi(midi)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    render_preview(midi, PREVIEW_DIR / "crossroads_theme_preview.wav")
    print(f"wrote {midi} and {PREVIEW_DIR / 'crossroads_theme_preview.wav'}")
