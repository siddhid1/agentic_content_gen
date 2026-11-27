---
name: FFmpeg Edit
description: Cut, crop, and encode clips with ffmpeg. Section downloads via yt_segment.sh, accurate cuts, 9:16 crops, review-draft encodes, output verification.
---

## When to use

Use for any clip production: fetching video sections, trimming, cropping to 9:16, encoding review drafts. Subtitle burn-in and fancier edits are FUTURE — not covered yet.

## Directory convention

- Read sections from `media/raw/<id>/` (download via `scripts/yt_segment.sh`, never full video without user call). Never modify `media/raw/`.
- Intermediates → `media/work/<job>/`, finals → `media/out/<job>/clip_NN.mp4`.

## Recipes

### 1. Fetch only needed sections (no full video)

```bash
scripts/yt_segment.sh --url "<URL>" --segments "00:04:16-00:04:40,00:06:21-00:06:40"
# Files land as media/raw/<id>/<id>_<startS>-<endS>.mp4 (4K if available — good for crops)
```

### 2. Accurate trims (re-encode; keyframe-exact boundaries)

Section downloads already cut at boundaries (`--force-keyframes-at-cuts`). For extra trimming:

```bash
ffmpeg -n -ss <start> -to <end> -i in.mp4 -c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k out.mp4
# -ss AFTER -i = accurate (slow). BEFORE -i = fast/keyframe-only (imprecise).
```

### 3. 9:16 center crop (default reel strategy)

```bash
ffmpeg -n -i in.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" \
  -c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k -movflags +faststart out.mp4
# crop centers automatically. From 4K source this downscales (sharp); from 1080p it upscales (soft — note it).
# Face-tracked / subject-aware crops are FUTURE work.
```

### 4. Verify every output (definition of done)

```bash
ffprobe -v error -show_entries stream=width,height,duration,codec_name -of default=noprint_wrappers=1 out.mp4
# Expect 1080x1920, h264 + aac. Then compare audio vs video stream durations — must match within ~0.05s.
```

### 5. Crisp boundaries: snap to the waveform, land in room tone, then fade

Analyst timestamps land mid-word (whisper segments run past them). Never cut on them directly:

1. Extend each end through the full final whisper segment (`scripts/snap_bounds.py`), then keep up to 0.5s of the following natural pause (`--room-tone 0.5`) — end INSIDE room tone, never at speech stop (speech-stop + digital silence reads as a chop; verified: -91dB tails on v1 cuts).
2. Detection floor `-30dB:0.15s` (inter-word gaps); end only in pauses ≥0.25s within +1s of semantic end, else semantic end + pad.
3. Snap each start forward to the hook's onset (nearest speech onset within +1.5s of analyst start).
4. Always fade: `-af "afade=t=in:st=0:d=0.02,afade=t=out:st=<D-0.3>:d=0.3"` (0.3s out — 0.15s is too abrupt on loud tails).
5. Pad downloads head -2s / tail +6s (`yt_segment.sh`) so snapped bounds + room tone have media to cut from.
6. Always `-nostdin` on ffmpeg inside any stdin-fed loop (it eats heredocs).

Report per clip: output path, size, wall-clock encode time, resolution/codec check, A/V drift.
