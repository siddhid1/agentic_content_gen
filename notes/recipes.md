# Recipes

Proven commands only (worked at least once). Include input, filter, codec choices, wall-clock notes.
Smoke-tested 2026-11-27: script guards + ffmpeg 16k normalize. End-to-end yt-dlp/whisper pending user URL + model.

## Env check
```bash
yt-dlp --version
ffmpeg -version | head -n 1
ffprobe -version | head -n 1
ffmpeg -hwaccels
ffmpeg -encoders | grep -Ei "nvenc|vaapi|qsv|libx264|aac"
whisper-cli --version
```

## Segment download (default — use this)
```bash
scripts/yt_segment.sh --url "<URL>" --segments "00:01:12-00:01:48,00:05:00-00:05:30"
# audio-only for transcription:
scripts/yt_segment.sh --url "<URL>" --segments "00:01:12-00:01:48" --audio-only
```

## Full download (only with reason)
```bash
scripts/yt_segment.sh --url "<URL>" --full --reason "need full transcript, no timestamps yet"
```

## (pending) Download with metadata + subs
```bash
# Do not run until user provides URL they own / may use.
yt-dlp -f "bv*+ba/b" --merge-output-format mp4 \
  --write-info-json --write-subs --write-auto-subs --sub-langs "en.*" \
  -o "media/raw/%(id)s/%(id)s.%(ext)s" "<URL>"
```

## Transcribe (needs model in models/)
```bash
# normalize (proven with synth 5s sine):
ffmpeg -n -i <input.mp4|wav> -ar 16000 -ac 1 -c:a pcm_s16le media/work/<job>/audio16k.wav
# transcribe (base.en proven on 83min job):
scripts/whisper_transcribe.sh --input media/work/<job>/audio16k.wav --outdir media/work/<job> --model models/ggml-base.en.bin --lang en
# model fetch (ask first, ~75-145MB):
# mkdir -p models && curl -L -o models/ggml-tiny.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin
```

## Transcribe progress (live log)
```bash
# The script passes -pp and tees everything to <outdir>/transcribe.log:
tail -f media/work/<job>/transcribe.log
```

## (pending) Probe
```bash
ffprobe -v error -show_format -show_streams -of json <file>
```

## (pending) Review-draft encode defaults
```bash
# -n = never overwrite per AGENTS.md
ffmpeg -n -i in.mp4 -c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k -movflags +faststart out.mp4
```

## Tail/head audio probes (measure waveform energy honestly)
```bash
# NEVER: ffmpeg -ss AFTER -i ... -af volumedetect (measures cumulative audio from 0 — lies)
# NEVER TRUST: -ss BEFORE -i for tail windows (fast-seek can land past EOF — reads false silence)
# ALWAYS: extract the window to wav first, then measure:
ffmpeg -nostdin -v error -sseof -1.0 -i clip.mp4 -ar 16000 -ac 1 -c:a pcm_s16le /tmp/opencode/tail.wav -y
ffmpeg -nostdin -v info -i /tmp/opencode/tail.wav -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume"
```
