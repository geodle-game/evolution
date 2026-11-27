"""
EVOLUTION: a deterministic mathematical music generator with an adaptive musical layer.

Game of Life supplies evolving rhythmic/melodic activity.
A Mandelbrot escape-time map supplies a slowly changing pitch landscape.
A lightweight musical "guide" scores candidate notes for harmonic fit and voice-leading.

This is rule-based adaptation, not a trained AI model.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import mido
from mido import Message, MidiFile, MidiTrack, MetaMessage, bpm2tempo

SCALE = [0, 2, 3, 5, 7, 9, 10]  # D natural minor
CHORDS = [
    [0, 3, 7],   # Dm
    [5, 9, 0],   # Bb
    [10, 2, 5],  # C
    [7, 10, 2],  # Am-ish colour
]


def seed_grid(width: int, height: int, seed: int) -> list[list[int]]:
    rng = random.Random(seed)
    return [[1 if rng.random() < 0.29 else 0 for _ in range(width)] for _ in range(height)]


def life_step(grid: list[list[int]]) -> list[list[int]]:
    h, w = len(grid), len(grid[0])
    nxt = [[0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            neighbours = sum(
                grid[(y + dy) % h][(x + dx) % w]
                for dy in (-1, 0, 1)
                for dx in (-1, 0, 1)
                if dx or dy
            )
            nxt[y][x] = int(neighbours == 3 or (grid[y][x] and neighbours == 2))
    return nxt


def mandelbrot_landscape(width: int, height: int, zoom: float, offset_x: float, offset_y: float):
    """Return escape-time values sampled over a rectangular region of the complex plane."""
    values = []
    for y in range(height):
        row = []
        cy = offset_y + (y / max(1, height - 1) - 0.5) * (2.2 / zoom)
        for x in range(width):
            cx = offset_x + (x / max(1, width - 1) - 0.5) * (3.2 / zoom)
            zx = zy = 0.0
            count = 0
            while zx * zx + zy * zy <= 4.0 and count < 48:
                zx, zy = zx * zx - zy * zy + cx, 2 * zx * zy + cy
                count += 1
            row.append(count)
        values.append(row)
    return values


def nearest_scale_pitch(midi_pitch: int) -> int:
    """Snap a MIDI pitch to D natural minor."""
    octave = midi_pitch // 12
    pc = midi_pitch % 12
    best = min(SCALE, key=lambda s: min((s - pc) % 12, (pc - s) % 12))
    return octave * 12 + best


def choose_note(target: int, chord: list[int], previous: int | None, density: int) -> int:
    """Adaptive musical guide: reward chord fit, smooth movement and a little melodic surprise."""
    candidates = [p for p in range(48, 89) if p % 12 in chord and p % 12 in SCALE]
    def score(p: int) -> float:
        target_cost = abs(p - target) * 0.75
        leap_cost = 0 if previous is None else abs(p - previous) * (0.22 if density > 5 else 0.42)
        register_bonus = -1.5 if 60 <= p <= 79 else 0
        return target_cost + leap_cost + register_bonus
    return min(candidates, key=score)


def build(seed: int, bars: int, output: Path, bpm: int):
    width, height = 16, 16
    grid = seed_grid(width, height, seed)
    fractal = mandelbrot_landscape(width, height, zoom=1.0, offset_x=-0.55, offset_y=0.0)

    midi = MidiFile(ticks_per_beat=480)
    track = MidiTrack()
    midi.tracks.append(track)
    track.append(MetaMessage("set_tempo", tempo=bpm2tempo(bpm), time=0))
    track.append(Message("program_change", channel=0, program=0, time=0))  # acoustic grand piano

    # One bar per Life generation; 4 beats per bar, 4 subdivisions per beat.
    ticks_per_step = 120
    absolute_events = []
    previous = None
    activity_log = []

    for bar in range(bars):
        chord = CHORDS[bar % len(CHORDS)]
        density = sum(map(sum, grid))
        activity_log.append({"bar": bar + 1, "live_cells": density, "chord_pitch_classes": chord})
        for step in range(16):
            col = (step + bar * 3) % width
            live_rows = [y for y in range(height) if grid[y][col]]
            fractal_row = (bar * 2 + step) % height
            fractal_value = fractal[fractal_row][col]

            if live_rows:
                # The Life pattern determines whether a note occurs and influences register.
                row = live_rows[(step + bar) % len(live_rows)]
                raw = 50 + row * 2 + (fractal_value % 12)
                target = nearest_scale_pitch(raw)
                note = choose_note(target, chord, previous, density)
                velocity = min(112, 68 + len(live_rows) * 5 + (fractal_value % 9))
                duration = 90 if density > 100 else 150
                absolute_events.append((bar * 16 * ticks_per_step + step * ticks_per_step,
                                        note, velocity, duration))
                previous = note

            # A quieter high-register echo is occasionally triggered by strong fractal detail.
            if fractal_value >= 34 and step in (3, 7, 11, 15):
                target = nearest_scale_pitch(72 + (fractal_value % 13))
                echo = choose_note(target, chord, previous, density)
                absolute_events.append((bar * 16 * ticks_per_step + step * ticks_per_step,
                                        echo, 48, 70))
                previous = echo

        grid = life_step(grid)

    # Convert absolute event times to MIDI delta times. End each note before the next event.
    midi_events = []
    for tick, pitch, velocity, duration in absolute_events:
        midi_events.append((tick, 1, pitch, velocity))
        midi_events.append((tick + duration, 0, pitch, 0))
    midi_events.sort(key=lambda e: (e[0], e[1]))  # note-offs before note-ons at same tick
    last_tick = 0
    for tick, is_on, pitch, velocity in midi_events:
        track.append(Message("note_on" if is_on else "note_off",
                             channel=0, note=pitch, velocity=velocity,
                             time=max(0, tick - last_tick)))
        last_tick = tick
    track.append(MetaMessage("end_of_track", time=0))

    output.parent.mkdir(parents=True, exist_ok=True)
    midi.save(output)
    report = {
        "title": "EVOLUTION",
        "seed": seed,
        "bars": bars,
        "tempo_bpm": bpm,
        "note_events": len(absolute_events),
        "method": "Game of Life + Mandelbrot escape-time map + rule-based harmonic adaptation",
        "bar_activity": activity_log,
    }
    output.with_suffix(".json").write_text(json.dumps(report, indent=2))
    print(f"Created {output} ({len(absolute_events)} note events)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate an evolving algorithmic piano MIDI.")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--bars", type=int, default=32)
    parser.add_argument("--bpm", type=int, default=148)
    parser.add_argument("--output", type=Path, default=Path("output/evolution.mid"))
    args = parser.parse_args()
    build(args.seed, args.bars, args.output, args.bpm)
