"""
EVOLUTION v2 — layered procedural piano MIDI generator.

Engines:
  1. Bass: anchors harmony and adds weight.
  2. Arpeggio: fast repeating patterns.
  3. Melody: develops a recurring motif.
  4. Chords: rhythmic harmonic attacks.
  5. Chaos: short high-register runs and bursts.

Game of Life changes the activity map. Mandelbrot escape-time values influence
motif mutation and pitch choices. A rule-based evaluator guides notes toward
the current harmony and nearby melodic motion.

This is algorithmic/rule-based composition, not a trained AI model.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import mido
from mido import Message, MidiFile, MidiTrack, MetaMessage, bpm2tempo

# D harmonic minor gives a stronger leading tone and a dramatic dominant.
SCALE = [0, 2, 3, 5, 7, 8, 11]
CHORDS = [
    [2, 5, 9],    # B diminished colour
    [0, 3, 7],    # D minor
    [5, 9, 0],    # Bb
    [7, 11, 2],   # A major
    [3, 7, 10],   # F
    [8, 0, 3],    # C augmented-ish colour
    [7, 11, 2],   # A major dominant
    [0, 3, 7],    # D minor resolution
]

TPB = 480
TICKS_PER_BAR = TPB * 4


def life_seed(w: int, h: int, rng: random.Random) -> list[list[int]]:
    # A denser initial state, with a few deliberate clusters.
    g = [[1 if rng.random() < 0.34 else 0 for _ in range(w)] for _ in range(h)]
    for cy, cx in [(3, 3), (8, 11), (12, 5)]:
        for dy in range(-1, 2):
            for dx in range(-1, 2):
                g[(cy + dy) % h][(cx + dx) % w] = 1
    return g


def life_step(g: list[list[int]]) -> list[list[int]]:
    h, w = len(g), len(g[0])
    out = [[0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            n = sum(g[(y+dy) % h][(x+dx) % w]
                    for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                    if dx or dy)
            out[y][x] = int(n == 3 or (g[y][x] and n == 2))
    return out


def mandelbrot(w: int, h: int, zoom: float, ox: float, oy: float) -> list[list[int]]:
    result = []
    for y in range(h):
        row = []
        cy = oy + (y / max(1, h-1) - 0.5) * (2.2 / zoom)
        for x in range(w):
            cx = ox + (x / max(1, w-1) - 0.5) * (3.2 / zoom)
            zx = zy = 0.0
            count = 0
            while zx*zx + zy*zy <= 4 and count < 64:
                zx, zy = zx*zx - zy*zy + cx, 2*zx*zy + cy
                count += 1
            row.append(count)
        result.append(row)
    return result


def scale_pitch(p: int) -> int:
    octave, pc = divmod(p, 12)
    nearest = min(SCALE, key=lambda s: min((s-pc) % 12, (pc-s) % 12))
    return octave * 12 + nearest


def chord_tones(chord: list[int], lo: int, hi: int) -> list[int]:
    return [p for p in range(lo, hi+1) if p % 12 in chord]


def adapt_pitch(target: int, chord: list[int], prev: int | None,
                lo: int, hi: int, tension: float = 0.25) -> int:
    candidates = chord_tones(chord, lo, hi)
    def score(p: int) -> float:
        target_cost = abs(p-target) * (0.62 if tension < 0.6 else 0.42)
        leap_cost = 0 if prev is None else abs(p-prev) * (0.32 if tension < 0.6 else 0.12)
        register_cost = abs(p - (lo+hi)//2) * 0.025
        # Under high tension, allow larger leaps and upper-register targets.
        return target_cost + leap_cost + register_cost
    return min(candidates, key=score)


def add_note(events: list[tuple[int, int, int, int]], tick: int, pitch: int,
             velocity: int, duration: int):
    events.append((max(0, tick), pitch, max(1, min(127, velocity)), max(30, duration)))


def motif_from_reference(path: Path, seconds: float = 10.0, slots: int = 16) -> list[int] | None:
    """Extract a rough upper-register contour from the first seconds of a reference MIDI.

    The original V1 file has one track with overlapping notes, so this is not
    true source separation. Sampling the highest note in each time window gives
    us a useful contour seed while leaving the original MIDI untouched.
    """
    if not path.exists():
        return None
    try:
        source = MidiFile(path)
        tempo = 500000
        events = []
        for track in source.tracks:
            tick = 0
            for msg in track:
                tick += msg.time
                if msg.type == "set_tempo":
                    tempo = msg.tempo
                elif msg.type == "note_on" and msg.velocity > 0:
                    sec = mido.tick2second(tick, source.ticks_per_beat, tempo)
                    if sec < seconds:
                        events.append((sec, msg.note))
        if not events:
            return None
        motif = []
        for i in range(slots):
            start = seconds * i / slots
            end = seconds * (i + 1) / slots
            pitches = [pitch for sec, pitch in events if start <= sec < end]
            motif.append(max(pitches) if pitches else (motif[-1] if motif else 74))
        # Keep the contour, but transpose it into a playable middle/high register.
        centre = sum(motif) / len(motif)
        shift = round((78 - centre) / 12) * 12
        return [scale_pitch(p + shift) for p in motif]
    except (OSError, ValueError):
        return None


def generate(seed: int, bars: int, bpm: int, out: Path, density: float):
    rng = random.Random(seed)
    w = h = 24
    life = life_seed(w, h, rng)
    fractal = mandelbrot(w, h, zoom=1.15, ox=-0.55, oy=0.0)

    # Each engine owns a distinct MIDI track. All use piano-family instruments.
    tracks_data: dict[str, list[tuple[int, int, int, int]]] = {
        "Bass": [], "Arpeggio": [], "Melody": [], "Chords": [], "Chaos": []
    }
    previous_melody = None
    motif = [74, 77, 81, 79, 77, 72, 74, 69]
    reference_path = Path("reference/evolution.mid")
    reference_motif = motif_from_reference(reference_path)
    if reference_motif:
        motif = reference_motif
    section_activity = []

    for bar in range(bars):
        section = min(3, int(4 * bar / max(1, bars)))
        # 4-stage arc: emergence, growth, instability, climax/resolution.
        intensity = [0.42, 0.68, 0.86, 1.0][section]
        if section == 3 and bar >= int(bars * 0.94):
            intensity = 0.58  # leave space for a final statement
        chord = CHORDS[bar % len(CHORDS)]
        pop = sum(map(sum, life))
        section_activity.append({"bar": bar + 1, "live_cells": pop,
                                 "section": ["emergence", "growth", "instability", "climax"][section],
                                 "intensity": round(intensity, 2)})

        # Four beats; 16 sixteenth-note slots.
        for step in range(16):
            tick = bar * TICKS_PER_BAR + step * 120
            col = (step * 2 + bar * 3) % w
            row = (bar + step * 3) % h
            life_value = life[row][col]
            neighbours = sum(life[(row+dy) % h][(col+dx) % w]
                             for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                             if dx or dy)
            fractal_value = fractal[(bar * 3 + step) % h][(step + bar) % w]
            pulse = step % 4 == 0

            # BASS: strong beat anchors, occasional octave reinforcement.
            if pulse and (step in (0, 8) or rng.random() < 0.35):
                root_pc = chord[0]
                bass_pitch = min(range(34, 54), key=lambda p: abs(p % 12 - root_pc))
                add_note(tracks_data["Bass"], tick, bass_pitch, int(82 + 25*intensity), 390)
                if intensity > 0.7 and step == 0:
                    add_note(tracks_data["Bass"], tick, bass_pitch + 12, 66, 300)

            # ARPEGGIO: 16ths, with selected 32nd-note flourishes.
            arp_probability = density * (0.35 + intensity * 0.62)
            if rng.random() < arp_probability or (step % 2 == 0 and intensity > 0.65):
                tones = chord_tones(chord, 57, 88)
                index = (step + bar + fractal_value) % len(tones)
                arp_pitch = tones[index]
                add_note(tracks_data["Arpeggio"], tick, arp_pitch,
                         int(56 + 25*intensity), 88)
                if intensity > 0.82 and step in (6, 7, 14, 15):
                    upper = min(96, arp_pitch + 12)
                    add_note(tracks_data["Arpeggio"], tick + 60, upper, 53, 48)

            # MELODY: recurring motif, gently transformed by Life + fractal.
            if step in (0, 2, 4, 6, 8, 10, 12, 14):
                motif_index = (step // 2 + bar) % len(motif)
                mutation = ((fractal_value % 5) - 2) + (neighbours - 3)
                if life_value and rng.random() < 0.65:
                    mutation += rng.choice([-5, -2, 0, 2, 5, 7])
                target = scale_pitch(motif[motif_index] + mutation)
                melody_pitch = adapt_pitch(target, chord, previous_melody, 65, 91,
                                           tension=0.25 + 0.7*intensity)
                vel = int(70 + 28*intensity + (8 if life_value else 0))
                add_note(tracks_data["Melody"], tick, melody_pitch, vel,
                         150 if step % 4 else 220)
                previous_melody = melody_pitch

            # CHORDS: punctuate the bar, with denser inversions as intensity rises.
            if step in (0, 4, 8, 12):
                voicing = chord_tones(chord, 48, 76)
                voicing = sorted(voicing, key=lambda p: abs(p-62))[:3]
                if intensity > 0.65:
                    voicing += [p+12 for p in voicing if p+12 <= 84]
                for p in voicing:
                    add_note(tracks_data["Chords"], tick, p,
                             int(48 + 26*intensity), 210)

            # CHAOS: concentrated bursts, not constant clutter.
            burst_slots = (5, 6, 7, 13, 14, 15)
            burst_probability = (0.12 + 0.68*intensity) * (0.35 + neighbours/12)
            if step in burst_slots and rng.random() < burst_probability:
                run_length = 2 if intensity < 0.7 else rng.choice([3, 4, 5])
                start = rng.choice(chord_tones(chord, 76, 91))
                for j in range(run_length):
                    p = scale_pitch(start + (j * rng.choice([1, 2, 3])))
                    p = max(72, min(100, p))
                    add_note(tracks_data["Chaos"], tick + j*40, p,
                             int(48 + 35*intensity), 34)

        life = life_step(life)
        # If the Life grid becomes too sparse, inject a small new seed cluster.
        if sum(map(sum, life)) < 24:
            cy, cx = rng.randrange(h), rng.randrange(w)
            for dy in range(-1, 2):
                for dx in range(-1, 2):
                    life[(cy+dy) % h][(cx+dx) % w] = 1

    mid = MidiFile(ticks_per_beat=TPB)
    for channel, (name, notes) in enumerate(tracks_data.items()):
        track = MidiTrack()
        mid.tracks.append(track)
        track.append(MetaMessage("track_name", name=name, time=0))
        track.append(MetaMessage("set_tempo", tempo=bpm2tempo(bpm), time=0))
        track.append(Message("program_change", channel=channel, program=0, time=0))
        events = []
        for tick, pitch, velocity, duration in notes:
            events.append((tick, 1, pitch, velocity))
            events.append((tick+duration, 0, pitch, 0))
        events.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for tick, on, pitch, vel in events:
            track.append(Message("note_on" if on else "note_off",
                                 channel=channel, note=pitch, velocity=vel,
                                 time=max(0, tick-last)))
            last = tick
        track.append(MetaMessage("end_of_track", time=0))

    out.parent.mkdir(parents=True, exist_ok=True)
    mid.save(out)
    total = sum(len(v) for v in tracks_data.values())
    report = {
        "title": "EVOLUTION II",
        "reference_motif_used": bool(reference_motif),
        "seed": seed, "bars": bars, "tempo_bpm": bpm,
        "note_events": total,
        "tracks": {k: len(v) for k, v in tracks_data.items()},
        "method": "Game of Life + Mandelbrot + five piano engines + rule-based adaptation",
        "sections": section_activity,
        "note": "High event density is intentional; reduce --density if playback becomes muddy."
    }
    out.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(f"Created {out}: {total} note events across {len(tracks_data)} tracks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--bars", type=int, default=32)
    parser.add_argument("--bpm", type=int, default=148)
    parser.add_argument("--density", type=float, default=0.82,
                        help="Arpeggio activity multiplier, usually 0.4–1.0")
    parser.add_argument("--output", type=Path, default=Path("output/evolution_v2.mid"))
    args = parser.parse_args()
    generate(args.seed, args.bars, args.bpm, args.output, args.density)
