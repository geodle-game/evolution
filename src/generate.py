
import argparse
import json
import math
import random
from pathlib import Path

import mido


# ============================================================
# EVOLUTION IV — CONTROLLED INSANITY
# Two-hand algorithmic virtuoso piano composer
# ============================================================

TPB = 480
BAR = TPB * 4

BPM_DEFAULT = 148

# Standard 88-key piano range (MIDI note numbers)
LOWEST_NOTE = 21   # A0
HIGHEST_NOTE = 108 # C8

# D harmonic minor
SCALE = [0, 2, 3, 5, 7, 8, 11]
ROOT = 50

LEFT_RANGE = (36, 60)
RIGHT_RANGE = (60, 96)

# Chord roots, in scale degrees.
PROGRESSION = [0, 5, 2, 6, 0, 3, 4, 6]


# ============================================================
# GAME OF LIFE
# Influences phrase selection and rhythmic variation.
# ============================================================

def make_grid(rng, size=16):
    return [
        [int(rng.random() < 0.32) for _ in range(size)]
        for _ in range(size)
    ]


def life_step(grid):
    size = len(grid)
    new = [[0] * size for _ in range(size)]

    for y in range(size):
        for x in range(size):
            neighbours = 0

            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue

                    neighbours += grid[(y + dy) % size][
                        (x + dx) % size
                    ]

            if grid[y][x]:
                new[y][x] = int(neighbours in (2, 3))
            else:
                new[y][x] = int(neighbours == 3)

    return new


def life_activity(grid):
    return sum(sum(row) for row in grid) / (len(grid) ** 2)


# ============================================================
# MANDELBROT
# Controls melodic transformation.
# ============================================================

def mandelbrot(x, y, iterations=64):
    c = complex(x, y)
    z = 0j

    for i in range(iterations):
        z = z * z + c

        if abs(z) > 2:
            return i / iterations

    return 1.0


def fractal_value(bar, bars, seed):
    progress = bar / max(1, bars - 1)

    x = -0.72 + progress * 0.31
    y = math.sin(bar * 0.37 + seed * 0.01) * 0.19

    return mandelbrot(x, y)


# ============================================================
# MUSICAL UTILITIES
# ============================================================

def scale_pitch(degree, octave=0):
    octave_shift, index = divmod(degree, len(SCALE))
    return ROOT + SCALE[index] + 12 * (octave + octave_shift)


def fit_range(pitch, pitch_range):
    low, high = pitch_range

    while pitch < low:
        pitch += 12

    while pitch > high:
        pitch -= 12

    return pitch


def chord_for_bar(bar):
    degree = PROGRESSION[(bar // 2) % len(PROGRESSION)]

    root = scale_pitch(degree, 0)

    third_degree = degree + 2
    fifth_degree = degree + 4

    return [
        root,
        scale_pitch(third_degree),
        scale_pitch(fifth_degree),
    ]


def section_intensity(bar, bars):
    p = bar / max(1, bars - 1)

    if p < 0.15:
        return 0.35 + p * 1.2

    if p < 0.45:
        return 0.53 + (p - 0.15) * 0.8

    if p < 0.75:
        return 0.77 + (p - 0.45) * 0.45

    if p < 0.94:
        return 0.90 + (p - 0.75) * 0.48

    return 0.62


def section_name(bar, bars):
    p = bar / max(1, bars)

    if p < 0.15:
        return "opening"
    if p < 0.45:
        return "development"
    if p < 0.75:
        return "virtuoso"
    if p < 0.94:
        return "climax"
    return "resolution"


# ============================================================
# NOTE EVENT REPRESENTATION
# (start_tick, end_tick, pitch, velocity, hand)
# ============================================================

def add_note(events, start, duration, pitch, velocity, hand):
    if duration <= 0:
        return

    events.append({
        "start": int(start),
        "end": int(start + duration),
        "pitch": int(pitch),
        "velocity": max(35, min(125, int(velocity))),
        "hand": hand,
    })


# ============================================================
# PHRASE EVALUATION
# Select coherent candidate phrases.
# ============================================================

def phrase_score(pitches, chord, previous_pitch=None):
    if not pitches:
        return -1000

    score = 0.0

    chord_classes = {p % 12 for p in chord}

    # Reward chord tones, but allow scale-based passing notes.
    for pitch in pitches:
        pc = pitch % 12

        if pc in chord_classes:
            score += 3.0
        elif (pitch - ROOT) % 12 in SCALE:
            score += 1.4
        else:
            score -= 2.0

    intervals = [
        pitches[i] - pitches[i - 1]
        for i in range(1, len(pitches))
    ]

    for interval in intervals:
        distance = abs(interval)

        if distance <= 7:
            score += 2.0
        elif distance <= 12:
            score += 1.0
        elif distance <= 19:
            score += 0.1
        else:
            score -= 2.0

    # Reward contour variety.
    directions = {
        1 if x > 0 else -1 if x < 0 else 0
        for x in intervals
    }
    score += len(directions) * 1.5

    # Penalise excessive repeated notes.
    repeats = sum(1 for x in intervals if x == 0)
    score -= repeats * 1.5

    # Avoid a phrase that jumps too abruptly from the previous one.
    if previous_pitch is not None:
        score -= abs(pitches[0] - previous_pitch) * 0.12

    return score / len(pitches)


# ============================================================
# RIGHT HAND: VIRTUOSO PHRASES
# ============================================================

def make_run(start, bar, chord, intensity, fractal, rng,
             previous_pitch=None):
    subdivision = rng.choice([60, 40, 30])

    if intensity > 0.75:
        subdivision = rng.choice([30, 24, 20, 40])

    count = BAR // subdivision
    direction = rng.choice([-1, 1])

    base = rng.choice(chord) + 24

    candidates = []

    for variation in range(6):
        pitches = []
        current = base + rng.choice([-12, 0, 12])

        for i in range(count):
            step = rng.choice([1, 1, 2, 2, 3])
            current += direction * step * (1 if variation % 2 == 0 else -1)

            # Fractal influences occasional octave transformations.
            if rng.random() < fractal * 0.35:
                current += rng.choice([-12, 12])

            pitches.append(
                fit_range(current, RIGHT_RANGE)
            )

        score = phrase_score(pitches, chord, previous_pitch)
        candidates.append((score, pitches))

    candidates.sort(key=lambda item: item[0], reverse=True)
    pitches = candidates[0][1]

    events = []

    for i, pitch in enumerate(pitches):
        tick = start + i * subdivision

        duration = int(subdivision * rng.uniform(0.72, 0.96))
        velocity = 70 + intensity * 35 + rng.randint(-5, 5)

        add_note(
            events, tick, duration, pitch,
            velocity, "right"
        )

    return events, pitches[-1]


def make_arpeggio(start, chord, intensity, fractal, rng):
    subdivisions = rng.choice([60, 40, 30])

    if intensity > 0.8:
        subdivisions = rng.choice([30, 24, 20])

    pattern = [
        0, 1, 2, 1,
        0, 1, 2, 1,
    ]

    if fractal > 0.65:
        pattern = [0, 2, 1, 2, 0, 1, 2, 1]

    pitches = [
        fit_range(chord[index] + 24, RIGHT_RANGE)
        for index in pattern
    ]

    events = []

    for i in range(BAR // subdivisions):
        pitch = pitches[i % len(pitches)]

        add_note(
            events,
            start + i * subdivisions,
            int(subdivisions * 0.85),
            pitch,
            68 + intensity * 37 + rng.randint(-4, 4),
            "right",
        )

    return events, pitches[-1]


def make_repeated_notes(start, chord, intensity, rng):
    subdivisions = rng.choice([60, 40, 30])

    pitch = fit_range(
        chord[rng.randrange(3)] + 24,
        RIGHT_RANGE
    )

    events = []

    for i in range(BAR // subdivisions):
        # Small variations stop this becoming mechanical.
        note = pitch

        if i % 8 == 7 and rng.random() < 0.4:
            note += 2

        add_note(
            events,
            start + i * subdivisions,
            int(subdivisions * 0.72),
            fit_range(note, RIGHT_RANGE),
            75 + intensity * 35,
            "right",
        )

    return events, pitch


def make_leaps(start, chord, intensity, rng):
    events = []

    subdivisions = 60 if intensity < 0.8 else 40
    count = BAR // subdivisions

    current = fit_range(chord[0] + 24, RIGHT_RANGE)

    for i in range(count):
        current += rng.choice([-19, -12, 7, 12, 19])

        current = fit_range(current, RIGHT_RANGE)

        add_note(
            events,
            start + i * subdivisions,
            int(subdivisions * 0.78),
            current,
            72 + intensity * 38,
            "right",
        )

    return events, current


# ============================================================
# LEFT HAND: BASS AND RHYTHMIC FOUNDATION
# ============================================================

def make_left_hand(start, chord, intensity, activity, rng):
    events = []

    root = fit_range(chord[0] - 24, LEFT_RANGE)
    fifth = fit_range(chord[2] - 24, LEFT_RANGE)

    mode = rng.choice(["octaves", "broken", "pulse"])

    if activity > 0.48:
        mode = rng.choice(["broken", "pulse", "octaves"])

    if mode == "octaves":
        spacing = 240 if intensity < 0.75 else 120

        for i in range(BAR // spacing):
            pitch = root if i % 2 == 0 else fifth

            add_note(
                events,
                start + i * spacing,
                spacing * 0.82,
                pitch,
                75 + intensity * 35,
                "left",
            )

            if intensity > 0.7:
                add_note(
                    events,
                    start + i * spacing,
                    spacing * 0.82,
                    pitch + 12,
                    68 + intensity * 30,
                    "left",
                )

    elif mode == "broken":
        pattern = [root, fifth, root + 12, fifth]

        spacing = 120

        for i in range(BAR // spacing):
            add_note(
                events,
                start + i * spacing,
                spacing * 0.82,
                pattern[i % 4],
                70 + intensity * 32,
                "left",
            )

    else:
        spacing = 120 if intensity < 0.8 else 60

        for i in range(BAR // spacing):
            pitch = root if i % 4 == 0 else fifth

            add_note(
                events,
                start + i * spacing,
                spacing * 0.65,
                pitch,
                72 + intensity * 32,
                "left",
            )

    return events


# ============================================================
# PHRASE SCHEDULER
# Chooses one main right-hand gesture per bar.
# ============================================================

def choose_gesture(bar, intensity, activity, rng):
    choices = ["run", "arpeggio"]

    if intensity > 0.45:
        choices += ["repeated", "leaps"]

    if intensity > 0.75:
        choices += ["run", "run", "arpeggio", "leaps"]

    if activity > 0.45:
        choices += ["repeated", "arpeggio"]

    # Give the piece some structural variety.
    if bar % 8 == 7:
        choices = ["run", "leaps"]

    return rng.choice(choices)


# ============================================================
# COMPOSITION
# ============================================================

def compose(seed, bars, bpm):
    rng = random.Random(seed)
    grid = make_grid(rng)

    events = []
    report = []

    previous_pitch = None
    motif = []

    for bar in range(bars):
        if bar > 0:
            grid = life_step(grid)

        activity = life_activity(grid)
        intensity = section_intensity(bar, bars)
        fractal = fractal_value(bar, bars, seed)

        chord = chord_for_bar(bar)
        start = bar * BAR

        # Left hand creates the rhythmic foundation.
        left_events = make_left_hand(
            start, chord, intensity, activity, rng
        )

        events.extend(left_events)

        # Right hand gets one coherent phrase.
        gesture = choose_gesture(
            bar, intensity, activity, rng
        )

        if gesture == "run":
            right_events, previous_pitch = make_run(
                start, bar, chord, intensity,
                fractal, rng, previous_pitch
            )

        elif gesture == "arpeggio":
            right_events, previous_pitch = make_arpeggio(
                start, chord, intensity, fractal, rng
            )

        elif gesture == "repeated":
            right_events, previous_pitch = make_repeated_notes(
                start, chord, intensity, rng
            )

        else:
            right_events, previous_pitch = make_leaps(
                start, chord, intensity, rng
            )

        # Motif memory: bring back a transformed phrase.
        if bar < 4:
            motif.extend(
                e["pitch"] for e in right_events[::4]
            )

        elif motif and bar % 4 == 3:
            # A short quotation, not another full competing phrase.
            for i, pitch in enumerate(motif[:4]):
                transformed = fit_range(
                    pitch + rng.choice([-12, 0, 12]),
                    RIGHT_RANGE
                )

                add_note(
                    right_events,
                    start + i * 240,
                    150,
                    transformed,
                    72 + intensity * 30,
                    "right",
                )

        events.extend(right_events)

        # Occasional chord punctuation at phrase boundaries.
        if bar % 4 == 3:
            for pitch in chord:
                add_note(
                    events,
                    start + BAR - 120,
                    110,
                    fit_range(pitch + 12, RIGHT_RANGE),
                    75 + intensity * 35,
                    "right",
                )

        report.append({
            "bar": bar + 1,
            "section": section_name(bar, bars),
            "intensity": round(intensity, 3),
            "life_activity": round(activity, 3),
            "mandelbrot_value": round(fractal, 3),
            "gesture": gesture,
            "notes": len(left_events) + len(right_events),
        })

    # Final decisive D minor chord.
    final_start = bars * BAR

    final_notes = [
        ROOT - 14,
        ROOT - 2,
        ROOT + 3,
        ROOT + 7,
        ROOT + 12,
        ROOT + 19,
    ]

    for pitch in final_notes:
        add_note(
            events,
            final_start,
            BAR * 2,
            fit_range(pitch, (LOWEST_NOTE, HIGHEST_NOTE)),
            120,
            "right",
        )

    return events, report


# ============================================================
# MIDI EXPORT
# Two hand tracks, same piano instrument.
# ============================================================

def export_midi(events, output, bpm):
    midi = mido.MidiFile(ticks_per_beat=TPB)

    for hand, channel in [("right", 0), ("left", 1)]:
        track = mido.MidiTrack()
        midi.tracks.append(track)

        track.append(mido.MetaMessage(
            "track_name",
            name=f"{hand.title()} Hand",
            time=0,
        ))

        track.append(mido.MetaMessage(
            "set_tempo",
            tempo=mido.bpm2tempo(bpm),
            time=0,
        ))

        track.append(mido.Message(
            "program_change",
            channel=channel,
            program=0,
            time=0,
        ))

        midi_events = []

        for event in events:
            if event["hand"] != hand:
                continue

            midi_events.append((
                event["start"], 1,
                event["pitch"], event["velocity"]
            ))

            midi_events.append((
                event["end"], 0,
                event["pitch"], 0
            ))

        midi_events.sort(key=lambda e: (e[0], e[1]))

        previous_tick = 0

        for tick, is_on, pitch, velocity in midi_events:
            delta = max(0, tick - previous_tick)

            if is_on:
                msg = mido.Message(
                    "note_on",
                    channel=channel,
                    note=pitch,
                    velocity=velocity,
                    time=delta,
                )
            else:
                msg = mido.Message(
                    "note_off",
                    channel=channel,
                    note=pitch,
                    velocity=0,
                    time=delta,
                )

            track.append(msg)
            previous_tick = tick

        track.append(mido.MetaMessage(
            "end_of_track",
            time=0,
        ))

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    midi.save(str(output))

    return output


# ============================================================
# MAIN
# ============================================================

def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--bars", type=int, default=32)
    parser.add_argument("--bpm", type=int, default=BPM_DEFAULT)
    parser.add_argument(
        "--output",
        default="output/evolution.mid"
    )

    args = parser.parse_args()

    events, report = compose(
        args.seed,
        args.bars,
        args.bpm,
    )

    output = export_midi(
        events,
        args.output,
        args.bpm,
    )

    report_data = {
        "title": "EVOLUTION IV - Controlled Insanity",
        "seed": args.seed,
        "bars": args.bars,
        "tempo_bpm": args.bpm,
        "note_events": len(events),
        "hands": ["right", "left"],
        "algorithms": [
            "Conway Game of Life",
            "Mandelbrot",
            "Phrase scheduling",
            "Motif transformation",
            "Evolutionary phrase evaluation",
        ],
        "sections": report,
    }

    report_path = output.with_suffix(".json")
    report_path.write_text(
        json.dumps(report_data, indent=2),
        encoding="utf-8",
    )

    print("EVOLUTION IV generated.")
    print(f"MIDI: {output}")
    print(f"Notes: {len(events)}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
