---
name: whisper-transcribe
description: Transcribe audio to text with whisper-cli (whisper-cpp). Use after audio extraction for transcripts, SRT/VTT/JSON outputs.
---

# Whisper Transcribe

Use after you have an audio file (or a video segment to extract audio from). Produces timestamped transcripts for clip selection and captions. Paths below are relative to the workspace root.

## Prerequisites

- Binary: `whisper-cli` (whisper.cpp). Check `whisper-cli --version`.
- Model file: `--model <path>`. Models live in `./models/` (gitignored): `tiny.en` (~75MB, fast drafts), `base.en` (~145MB, default), multilingual `base` for `--translate`/non-English. Confirm large downloads before fetching.
- Input must be 16kHz mono WAV for best results — always normalize with ffmpeg first.

## Recipes

### 1. Normalize audio for whisper (always do first)

```bash
ffmpeg -n -i "media/raw/<id>/<file>.mp4" -ar 16000 -ac 1 -c:a pcm_s16le "media/work/<job>/audio16k.wav"
ffprobe -v error -show_streams -of default=noprint_wrappers=1 "media/work/<job>/audio16k.wav"
```

### 2. Transcribe to txt/srt/vtt/json (or use the wrapper)

```bash
scripts/whisper_transcribe.sh --input "media/work/<job>/audio16k.wav" --outdir "media/work/<job>" --model models/ggml-base.en.bin --lang en
# Long inputs (>30 min) auto-split into 15-min chunks (memory safety) and merge.
# Progress streams to <outdir>/transcribe.log — watch with: tail -f media/work/<job>/transcribe.log
```

Raw form (what the wrapper runs):

```bash
whisper-cli -m "models/ggml-base.en.bin" \
  -f "media/work/<job>/audio16k.wav" \
  -l en -pp --output-txt --output-srt --output-vtt --output-json \
  --output-file "media/work/<job>/transcript"
# Produces: transcript.txt, .srt, .vtt, .json (+ transcribe.log when run via wrapper)
```

Variants:
- Auto-detect language: `-l auto`
- Translate to English: add `--translate` (with multilingual model, e.g. `ggml-base.bin` not `.en`)
- Threads: `-t $(nproc)` for speed
- For word-level timestamps (precise boundary work): `--output-json-full` to a separate file (token `offsets` in ms) — keep the standard outputs untouched

### 3. JSON transcript → clip candidates

`transcript.json` has per-segment `from`/`to` (ms) + `text`. Use it to propose `segments[]` in the job manifest (timestamp + label + reason). `transcript_full.json` (if generated) has per-token timestamps for word-exact boundaries.

## Boundary rule (pure gap method — transcript-only, no waveform)

Analyst timestamps land mid-word. Never cut on them directly — compute exact ends with `scripts/snap_bounds.py` from the transcript alone:

- E = end of the candidate's last sentence (containing whisper segment's end), S = start of the next sentence, G = S − E.
- **G ≥ 10s** → end at E + 1s (big gap = excluded material, don't wander in).
- **G < 10s** → end at midpoint(E, S), capped at E + 0.6s (bounds dead air).
- **G ≤ 0** → end at E + 0.2s (overlapping whisper segments).
- Starts: snap forward to the hook's speech onset (nearest silence-end within +1.5s of analyst start).
- Cut hard on the computed bounds — **no fades, no room-tone padding**.

## After every transcription, report

- Model used, language flag, wall-clock time, audio duration, segment count.
- Output paths (`transcript.txt/srt/vtt/json`), spot-check of first/middle/last segments.
- Append to `notes/experiments.md`.
