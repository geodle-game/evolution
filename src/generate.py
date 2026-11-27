
import argparse
import json
import math
import random
from pathlib import Path

import mido


# ============================================================
# EVOLUTION III
# Algorithmic virtuoso piano composer
# ============================================================

TICKS_PER_BEAT = 480
TICKS_PER_BAR = TICKS_PER_BEAT * 4

# D harmonic minor: a dramatic, flexible piano palette.
SCALE = [0, 2, 3, 5, 7, 8, 11]
ROOT = 50  # D3

LOWEST_NOTE = 36
HIGHEST_NOTE = 96


# ============================================================
# GAME OF LIFE
# Controls gesture activation and rhythmic activity.
# ============================================================

def make_grid(rng, size=16):
    return [
        [1 if rng.random() < 0.34 else 0 for _ in range(size)]
        for _ in range(size)
    ]


def life_step(grid):
    size = len(grid)
    result = [[0] * size for _ in range(size)]

    for y in range(size):
        for x in range(size):
            neighbours = 0

            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue

                    ny = (y + dy) % size
                    nx = (x + dx) % size
                    neighbours += grid[ny][nx]

            if grid[y][x]:
                result[y][x] = int(neighbours in (2, 3))
            else:
                result[y][x] = int(neighbours == 3)

    return result


def activity_pattern(grid, bar, rng):
    row = grid[bar % len(grid)]

    # Convert living cells into rhythmic activation points.
    active = [i for i, cell in enumerate(row) if cell]

    # Prevent a quiet or dying grid from killing the music.
    if len(active) < 4:
        active.extend(rng.sample(range(16), 4))

    return sorted(set(active))


# ============================================================
# MANDELBROT
# Controls phrase transformation and musical complexity.
# ============================================================

def mandelbrot_value(x, y, max_iterations=48):
    c = complex(x, y)
    z = 0j

    for i in range(max_iterations):
        z = z * z + c

        if abs(z) > 2:
            return i / max_iterations

    return 1.0


def fractal_parameters(bar, gesture, total_bars):
    # Explore different regions of the Mandelbrot plane.
    progress = bar / max(1, total_bars - 1)

    x = -0.72 + progress * 0.42
    y = -0.18 + math.sin(gesture * 1.73 + bar * 0.31) * 0.24

    value = mandelbrot_value(x, y)

    return value


# ============================================================
# MUSICAL HELPERS
# ============================================================

def scale_note(degree, octave=0):
    index = degree % len(SCALE)
    extra_octaves = degree // len(SCALE)

    return ROOT + SCALE[index] + 12 * (octave + extra_octaves)


def clamp_pitch(pitch):
    return max(LOWEST_NOTE, min(HIGHEST_NOTE, pitch))


def section_intensity(bar, total_bars):
    p = bar / max(1, total_bars - 1)

    # Gradual growth, instability, then a final peak.
    if p < 0.20:
        return 0.35 + p * 1.3
    elif p < 0.55:
        return 0.61 + (p - 0.20) * 0.65
    elif p < 0.82:
        return 0.84 + (p - 0.55) * 0.35
    elif p < 0.96:
        return 0.94 + (p - 0.82) * 0.42
    else:
        return 0.62


# ============================================================
# VIRTUOSO GESTURES
# These are musical actions, not separate instruments.
# ============================================================

GESTURE_TYPES = [
    "run",
    "arpeggio",
    "repeated",
    "leaps",
    "chords",
    "chromatic",
]


def generate_gesture(kind, start, span, intensity, rng, fractal, motif):
    notes = []

    # More subdivisions as intensity increases.
    subdivision = rng.choice([30, 40, 60, 80])
    if intensity > 0.82:
        subdivision = rng.choice([20, 24, 30, 40])

    count = max(4, int(span / subdivision))
    direction = rng.choice([-1, 1])

    base_degree = rng.randrange(7)
    octave = rng.choice([0, 1, 2])

    # Fractal value controls transposition and contour.
    shift = int(fractal * 9) - 4

    for i in range(count):
        tick = start + i * subdivision

        if tick >= start + span:
            break

        degree = base_degree

        if kind == "run":
            degree += direction * i
            pitch = scale_note(degree, octave) + shift

        elif kind == "arpeggio":
            pattern = [0, 2, 4, 6, 4, 2, 1, 4]
            degree += pattern[i % len(pattern)]
            pitch = scale_note(degree, octave) + shift

        elif kind == "repeated":
            degree += (i // 4) % 3
            pitch = scale_note(degree, octave) + shift

        elif kind == "leaps":
            degree += direction * (i * 2 + (i % 3) * 2)
            pitch = scale_note(degree, octave) + shift

        elif kind == "chromatic":
            degree += direction * i
            pitch = scale_note(degree, octave) + rng.choice([-1, 0, 1])

        elif kind == "chords":
            degree += (i // 2) % 4
            root = scale_note(degree, octave) + shift
            chord = [
                root,
                root + 3,
                root + 7,
                root + 12,
            ]

            # Chords become larger and more frequent near the climax.
            chord_size = 2 + int(intensity * 2)

            for p in chord[:chord_size]:
                notes.append((
                    tick,
                    clamp_pitch(p),
                    subdivision * rng.uniform(1.0, 2.2),
                    int(68 + intensity * 35),
                ))

            continue

        else:
            pitch = scale_note(degree, octave)

        # Occasionally borrow a note from the earlier motif.
        if motif and kind != "chords" and rng.random() < 0.16:
            pitch = motif[i % len(motif)] + rng.choice([-12, 0, 12])

        pitch = clamp_pitch(pitch)

        duration = subdivision * rng.uniform(0.75, 1.8)
        velocity = int(62 + intensity * 43 + rng.randint(-7, 7))
        velocity = max(45, min(125, velocity))

        notes.append((tick, pitch, duration, velocity))

    return notes


# ============================================================
# EVOLUTIONARY PHRASE EVALUATION
# Generate alternatives and select the most musically useful.
# ============================================================

def evaluate_phrase(notes, previous_pitch=None):
    if not notes:
        return -999

    pitches = [n[1] for n in notes]
    score = 0.0

    # Reward notes that belong to the musical scale.
    in_scale = sum(
        1 for p in pitches
        if (p - ROOT) % 12 in SCALE
    )
    score += (in_scale / len(pitches)) * 30

    # Reward melodic movement without excessive random jumping.
    intervals = [
        abs(pitches[i] - pitches[i - 1])
        for i in range(1, len(pitches))
    ]

    if intervals:
        moderate = sum(1 for x in intervals if 1 <= x <= 12)
        score += moderate / len(intervals) * 22

        # Some large jumps are desirable in virtuoso music.
        large = sum(1 for x in intervals if x >= 12)
        score += min(large, 4) * 1.5

        # Penalise excessive identical consecutive pitches.
        repeats = sum(1 for x in intervals if x == 0)
        score -= repeats * 1.8

    # Reward useful register coverage.
    score += min(18, (max(pitches) - min(pitches)) * 0.35)

    # Encourage continuity between gestures.
    if previous_pitch is not None:
        score -= abs(pitches[0] - previous_pitch) * 0.12

    # Reward some variety in the phrase.
    score += len(set(pitches)) * 0.45

    return score


def evolve_gesture(kind, start, span, intensity, rng, fractal, motif,
                   previous_pitch=None):
    candidates = []

    for _ in range(7):
        candidate = generate_gesture(
            kind, start, span, intensity, rng, fractal, motif
        )

        score = evaluate_phrase(candidate, previous_pitch)
        candidates.append((score, candidate))

    candidates.sort(key=lambda item: item[0], reverse=True)

    # Occasionally select a less predictable candidate.
    if len(candidates) > 1 and rng.random() < 0.18:
        return rng.choice(candidates[:3])[1]

    return candidates[0][1]


# ============================================================
# COMPOSITION ENGINE
# ============================================================

def compose(seed, bars, bpm):
    rng = random.Random(seed)
    grid = make_grid(rng)

    all_notes = []
    motif = []
    previous_pitch = None
    section_data = []

    for bar in range(bars):
        intensity = section_intensity(bar, bars)

        # Evolve the cellular automaton.
        if bar > 0:
            grid = life_step(grid)

        active = activity_pattern(grid, bar, rng)

        # The number of gestures rises throughout the piece.
        gesture_count = int(3 + intensity * 5)

        if bar == bars - 1:
            gesture_count += 2

        bar_notes = []

        for g in range(gesture_count):
            fractal = fractal_parameters(bar, g, bars)

            # Cell activity influences gesture timing.
            cell = active[g % len(active)]
            start = bar * TICKS_PER_BAR + cell * 120

            # Some gestures overlap deliberately.
            if g > 0 and rng.random() < intensity * 0.55:
                start -= rng.choice([30, 60, 90])

            start = max(bar * TICKS_PER_BAR, start)

            span = rng.choice([240, 360, 480, 600])

            # Select gesture type using both systems.
            kind_index = int(
                (fractal * 5 + cell / 16 * 2 + rng.random()) * 2
            ) % len(GESTURE_TYPES)

            kind = GESTURE_TYPES[kind_index]

            # Runs and note storms become more common later.
            if intensity > 0.75 and rng.random() < 0.45:
                kind = rng.choice(["run", "repeated", "leaps"])

            if intensity > 0.9 and rng.random() < 0.30:
                kind = "chords"

            gesture = evolve_gesture(
                kind,
                start,
                span,
                intensity,
                rng,
                fractal,
                motif,
                previous_pitch,
            )

            bar_notes.extend(gesture)

            if gesture:
                previous_pitch = gesture[-1][1]

        # Keep an opening motif for later transformation.
        if bar < min(4, bars):
            motif.extend(n[1] for n in bar_notes[:8])

        # Bring back transformed material throughout the piece.
        if motif and bar > 5 and rng.random() < 0.65:
            for i, pitch in enumerate(motif[:12]):
                if rng.random() < intensity:
                    transformed = pitch + rng.choice([-24, -12, 0, 12, 24])
                    bar_notes.append((
                        bar * TICKS_PER_BAR + i * 30,
                        clamp_pitch(transformed),
                        45,
                        int(65 + intensity * 45),
                    ))

        all_notes.extend(bar_notes)

        section_data.append({
            "bar": bar + 1,
            "live_cells": sum(sum(row) for row in grid),
            "intensity": round(intensity, 3),
            "gestures": gesture_count,
            "note_events": len(bar_notes),
        })

    # Final dramatic chord.
    final_tick = bars * TICKS_PER_BAR
    final_chord = [ROOT - 2, ROOT + 3, ROOT + 7, ROOT + 12, ROOT + 19]

    for pitch in final_chord:
        all_notes.append((
            final_tick,
            clamp_pitch(pitch),
            TICKS_PER_BEAT * 4,
            120,
        ))

    return all_notes, section_data


# ============================================================
# MIDI EXPORT
# One piano track, one piano channel.
# ============================================================

def export_midi(notes, output, bpm):
    midi = mido.MidiFile(ticks_per_beat=TICKS_PER_BEAT)
    track = mido.MidiTrack()
    midi.tracks.append(track)

    track.append(mido.MetaMessage(
        "set_tempo",
        tempo=mido.bpm2tempo(bpm),
        time=0,
    ))

    track.append(mido.Message(
        "program_change",
        channel=0,
        program=0,
        time=0,
    ))

    events = []

    for start, pitch, duration, velocity in notes:
        end = start + max(30, int(duration))

        events.append((
            int(start),
            1,
            pitch,
            velocity,
        ))
        events.append((
            int(end),
            0,
            pitch,
            0,
        ))

    # Note-offs before note-ons at the same tick.
    events.sort(key=lambda e: (e[0], e[1]))

    previous_tick = 0

    for tick, is_on, pitch, velocity in events:
        delta = max(0, tick - previous_tick)

        if is_on:
            message = mido.Message(
                "note_on",
                channel=0,
                note=pitch,
                velocity=velocity,
                time=delta,
            )
        else:
            message = mido.Message(
                "note_off",
                channel=0,
                note=pitch,
                velocity=0,
                time=delta,
            )

        track.append(message)
        previous_tick = tick

    track.append(mido.MetaMessage("end_of_track", time=0))

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    midi.save(str(output))

    return output


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="EVOLUTION III - Algorithmic Virtuoso Piano"
    )

    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--bars", type=int, default=32)
    parser.add_argument("--bpm", type=int, default=148)
    parser.add_argument("--output", default="output/evolution.mid")

    args = parser.parse_args()

    notes, sections = compose(
        args.seed,
        args.bars,
        args.bpm,
    )

    output = export_midi(
        notes,
        args.output,
        args.bpm,
    )

    report = {
        "title": "EVOLUTION III - Virtuoso Engine",
        "seed": args.seed,
        "bars": args.bars,
        "tempo_bpm": args.bpm,
        "note_events": len(notes),
        "tracks": 1,
        "algorithm": [
            "Conway Game of Life",
            "Mandelbrot escape-time exploration",
            "Evolutionary phrase selection",
            "Virtuoso gesture generation",
        ],
        "sections": sections,
    }

    report_path = output.with_suffix(".json")
    report_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print(f"Generated: {output}")
    print(f"Note events: {len(notes)}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
