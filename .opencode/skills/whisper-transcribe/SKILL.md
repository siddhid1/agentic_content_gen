---
name: Whisper Transcribe
description: Transcribe audio to text with whisper-cli (whisper-cpp). Use after audio extraction for transcripts, SRT/VTT/JSON outputs.
---

## When to use

Use after you have an audio file (or a video segment to extract audio from). Produces timestamped transcripts for clip selection and captions.

## Prerequisites

- Binary: `whisper-cli` (`~/.local/bin/whisper-cli`, whisper.cpp 1.9.6-dev here).
- Model file: `--model <path>`. No models cached yet — see Model setup below.
- Input must be 16kHz mono WAV for best results — always normalize with ffmpeg first.

## Recipes

### 1. Normalize audio for whisper (always do first)

```bash
ffmpeg -n -i "media/raw/<id>/<file>.mp4" -ar 16000 -ac 1 -c:a pcm_s16le "media/work/<job>/audio16k.wav"
ffprobe -v error -show_streams -of default=noprint_wrappers=1 "media/work/<job>/audio16k.wav"
```

For already-audio inputs, same command works (replaces sample rate/channels).

### 2. Transcribe to txt/srt/vtt/json

```bash
whisper-cli -m "models/ggml-base.en.bin" \
  -f "media/work/<job>/audio16k.wav" \
  -l en --output-txt --output-srt --output-vtt --output-json \
  --output-file "media/work/<job>/transcript"
# Produces: transcript.txt, .srt, .vtt, .json
```

Variants:
- Auto-detect language: `-l auto`
- Translate to English: add `--translate` (with multilingual model, e.g. `ggml-base.bin` not `.en`)
- Timestamps only, no prints: add `--no-prints` in scripts, keep prints in interactive runs
- Threads: `-t $(nproc)` for speed

### 3. JSON transcript → clip candidates

`transcript.json` has per-segment `from`/`to` (ms) + `text`. Use it to propose `segments[]` in the job manifest (see `clip-manifest` sketch in AGENTS.md): timestamp + label + reason.

## Model setup

Models are NOT in git. Store in `./models/` (gitignored):

```bash
# example: base.en (~145MB, good default). tiny.en (~75MB) for fast drafts.
curl -L -o models/ggml-base.en.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin
```

| Model | Size | Use |
|---|---|---|
| `tiny.en` | ~75MB | fastest drafts, lower accuracy |
| `base.en` | ~145MB | default English |
| `small.en` | ~244MB | better accuracy, slower |
| `base` (multilingual) | ~145MB | non-English or `--translate` |

If `models/` is empty, tell the user the size before downloading and prefer `tiny.en` for the first test.

## After every transcription, report

- Model used, language flag, wall-clock time, audio duration.
- Output paths (`transcript.txt/srt/vtt/json`), word/segment count.
- Spot-check first/middle/last segments for sync.
- Append to `notes/experiments.md`.
