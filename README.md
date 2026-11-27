# EVOLUTION — algorithmic piano music

A beginner-friendly prototype that turns two mathematical systems into MIDI:

- **Conway's Game of Life** evolves a grid. Its changing cells influence when notes happen and their register.
- **The Mandelbrot set** supplies an escape-time landscape that influences pitch and occasional echoes.
- A small **rule-based musical guide** nudges notes towards the current chord and avoids awkward leaps.

This is not a trained AI model. The "adaptive" part is a set of musical scoring rules that reacts to the generated pattern.

## Run locally

```bash
python -m pip install -r requirements.txt
python src/generate.py --seed 23 --bars 32 --bpm 148
```

The MIDI and a JSON report appear in `output/`.

## Run with GitHub Actions

1. Create a GitHub repository and upload these files, keeping the folder structure.
2. Open the **Actions** tab.
3. Select **Generate EVOLUTION MIDI**.
4. Choose **Run workflow**, then set the seed, bars and tempo.
5. When it finishes, open the run and download the `evolution-midi` artifact.

A push that changes `src/`, `requirements.txt` or the workflow also triggers a generation using the default settings.

## First experiments

- Change `--seed` to explore different starting grids.
- Try 16, 32 or 64 bars.
- In `src/generate.py`, change `SCALE` and `CHORDS` to change the musical colour.
- Change the Mandelbrot zoom and offsets in `mandelbrot_landscape(...)`.

The output is a MIDI file, not an audio recording. Open it in a MIDI-compatible music app to hear it.
