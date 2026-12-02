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

### 2. Boundary rule: transcript-only gap method (no waveform, no fades)

Analyst timestamps land mid-word. Never cut on them directly. Compute exact ends with `scripts/snap_bounds.py` from the transcript alone:

- E = end of the candidate's last sentence (containing whisper segment's end), S = start of the next sentence, G = S − E.
- **G ≥ 10s** → end at E + 1s (big gap = excluded material, don't wander in).
- **G < 10s** → end at midpoint(E, S), capped at E + 0.6s (bounds dead air).
- **G ≤ 0** → end at E + 0.2s (overlapping whisper segments).
- Starts: snap forward to the hook's speech onset (nearest silence-end within +1.5s of analyst start).
- Cut hard on the computed bounds — **no fades, no room-tone padding**. The midpoint IS the landing.

### 3. 9:16 center crop (default reel strategy)

```bash
ffmpeg -n -ss <start> -to <end> -i in.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" \
  -c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k -movflags +faststart out.mp4
# -ss/-to AFTER -i = accurate. crop centers automatically.
# From 4K source this downscales (sharp); from 1080p it upscales (soft — note it).
# Face-tracked / subject-aware crops are FUTURE work.
```

### 4. Compilation assembly (multi-part compiler jobs)

Cut each part with the IDENTICAL recipe (§2 bounds per part, §3 crop+encode), then join with the concat demuxer (same codec/params throughout, so stream-copy is safe):

```bash
printf "file 'part_01.mp4'\nfile 'part_02.mp4'\n" > media/work/<job>/comp_01.txt
ffmpeg -nostdin -n -f concat -safe 0 -i media/work/<job>/comp_01.txt -c copy media/out/<job>/comp_01.mp4
# Verify: duration ≈ sum of parts; spot-check the joints (last 0.5s / first 0.5s of each seam).
# If any part used different encode settings, re-encode at join instead: replace -c copy with the §3 codec flags.
```

### 5. Verify every output (definition of done)

```bash
ffprobe -v error -show_entries stream=width,height,duration,codec_name -of default=noprint_wrappers=1 out.mp4
# Expect 1080x1920, h264 + aac. Then compare audio vs video stream durations — must match within ~0.05s.
```

Report per clip: output path, size, wall-clock encode time, resolution/codec check, A/V drift.
