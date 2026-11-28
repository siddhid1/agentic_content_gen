---
name: yt-segment-download
description: Download only needed YouTube video/audio segments with yt-dlp. Use for any video/audio fetch — full video only with explicit justification.
---

# YT Segment Download

Use this skill for every `yt-dlp` fetch. Default to segments, never full video by default. Paths below are relative to the workspace root.

## Core rule: audio-first, segments-first

- First fetch for any URL is ALWAYS audio-only (`--audio-only`) — transcription/clip selection comes before any video bytes.
- If timestamps are known (even roughly), you MUST also use `--download-sections`.
- Full video download is allowed only when the user explicitly says so. Log the instruction + reason in `notes/experiments.md`. Never decide full video on your own.

## Directory convention (non-destructive)

- Downloads go to `media/raw/<id>/` — never modify/delete after download.
- Check first: if `media/raw/<id>/` already has `.mp4` + `.info.json`, reuse it, do not re-download.
- Segments/intermediates go to `media/work/`, finals to `media/out/`.

## Recipes

### 1. Inspect before downloading (cheap, always do first)

```bash
yt-dlp -F "<URL>" | head -n 30
yt-dlp --skip-download --print "%(id)s | %(title)s | %(duration_string)s" "<URL>"
```

### 2. Segment download (default path)

```bash
# One segment: *START-END, END can be `inf`. Times are HH:MM:SS or MM:SS.
# Repeat --download-sections for multiple segments. Needs ffmpeg.
yt-dlp -f "bv*+ba/b" --merge-output-format mp4 \
  --write-info-json --force-keyframes-at-cuts \
  --download-sections "*00:01:12-00:01:48" \
  --download-sections "*00:05:00-00:05:30" \
  -o "media/raw/%(id)s/%(id)s_%(section_start)s-%(section_end)s.%(ext)s" \
  "<URL>"
```

Or use the repo wrapper (enforces the policy — refuses full without `--full --reason`):

```bash
scripts/yt_segment.sh --url "<URL>" --segments "00:01:12-00:01:48,00:05:00-00:05:30" [--audio-only] [--outdir media/raw]
```

Notes:
- `--force-keyframes-at-cuts` re-encodes at cuts (slow but fewer artifacts). Omit for speed, keep for clean clips.
- Output template MUST include `%(section_start)s-%(section_end)s` when downloading sections, otherwise multiple sections overwrite each other.
- Subtitles are best-effort and NEVER fatal: fetch separately, prefer `--sub-langs "en-orig"` first (manual `en` subs have been rate-limited with HTTP 429). Never let a subs failure block the audio/video fetch.

### 3. Audio-only segment (PRIMARY — always do this first)

```bash
yt-dlp -f "ba/b" --extract-audio --audio-format wav --audio-quality 0 \
  --write-info-json \
  --download-sections "*00:01:12-00:01:48" \
  -o "media/raw/%(id)s/%(id)s_%(section_start)s-%(section_end)s.%(ext)s" \
  "<URL>"
# Then normalize for whisper: ffmpeg -n -i in.wav -ar 16000 -ac 1 -c:a pcm_s16le work/audio16k.wav
```

### 4. Full download (escape hatch — requires explicit user call + logged reason)

```bash
scripts/yt_segment.sh --url "<URL>" --full --reason "<user instruction>" [--audio-only]
```

## After every download, report

- Output path, duration (`ffprobe`), size (`du -h`), wall-clock time.
- Whether it was segment or full + why.
- Append to `notes/experiments.md`. Add reusable form to `notes/recipes.md`.
- `ffprobe -v error -show_format -show_streams -of json <file>` before any edit.

## Rights + cost guardrails

- Only fetch media the user owns / has permission / is licensed for reuse. Flag questionable URLs.
- Prefer 10–30s samples while iterating. Full-length only after command is proven.
- Keep `yt-dlp` current (`python3 -m pip install -U --user yt-dlp`); if the default web client fails n-challenge solving, fall back to `--extractor-args "youtube:player_client=android"` for probing.
- Never install packages or delete files without asking.
