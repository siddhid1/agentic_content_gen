# AGENTS.md — Video Clipping & Editing Pipeline (Exploration Phase)

## Purpose

This repo is a **sandbox for exploring** how to build a video clipping and general video editing pipeline. Nothing here is final. The goal of this phase is to learn what works, record it, and decide the final architecture (skills vs. full agentic flow) from evidence.

Tools in scope:

| Tool                 | Role                                                                                                                                                                                               | Phase |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| `yt-dlp`             | Download videos, audio, subtitles, metadata                                                                                                                                                        | Now   |
| `ffmpeg` / `ffprobe` | Probe, cut, concat, scale, crop, audio, burn subs                                                                                                                                                  | Now   |
| `whisper-cli` (whisper-cpp) | Transcribe audio to timestamped text (`txt`/`srt`/`vtt`/`json`); models in `./models/` (gitignored)                                                                                      | Now   |
| Hyperframes          | Programmatic / compositional editing (motion graphics, overlays, templated scenes). **Verify its CLI, render model, and install steps against its docs before relying on it; do not guess flags.** | Later |

## How you (the agent) should behave

1. **Explore, don't assume.** If you are unsure how a tool flag or API behaves, run `--help`, read the docs, or test on a tiny sample before running on real media.
2. **Be non-destructive.** Never modify or delete anything in `media/raw/`. Every operation writes a new file to `media/work/` or `media/out/`.
3. **Prefer small experiments.** Use 10 to 30 second samples while iterating. Only run full-length jobs when the command is proven.
4. **Show the command.** Before running a non-trivial ffmpeg/yt-dlp command, state what it does. After running, report output path, duration, size, and any warnings.
5. **Log everything useful.** Append findings to `notes/experiments.md` and decisions to `notes/decisions.md` (formats below). Working recipes go in `notes/recipes.md`.
6. **Keep scripts thin and replayable.** If a command worked and will be reused, save it as a script in `scripts/` with arguments rather than hardcoding paths.
7. **Ask before expensive or irreversible actions** (large downloads, long renders, installing system packages, deleting files).
8. **Respect content rights.** Only download and edit media the user owns, has permission to use, or that is licensed for reuse. Flag anything that looks questionable.
9. **Work through agents and skills incrementally.** Once a skill + subagent path is proven, route routine work through it instead of doing it inline: load the skill, delegate to the subagent, keep the manifest on disk as the contract. The main session orchestrates (plan, delegate, QA, log); subagents execute. Build new skills/agents the same way — prove the recipe first, then codify.

## Built so far (live, not hypotheses)

- Skills: `yt-segment-download` (audio-first, segment-first yt-dlp), `whisper-transcribe` (ffmpeg 16k mono + `whisper-cli`, auto-chunks long inputs). In `.opencode/skills/<id>/SKILL.md`.
- Subagent: `extractor` (sub) — takes `url` + optional `segments`, enforces audio-first, writes `projects/<job>/manifest.json`. In `.opencode/agents/extractor.md`.
- Scripts: `scripts/yt_segment.sh` (refuses full download without `--full --reason`), `scripts/whisper_transcribe.sh` (normalize → chunk → transcribe → merge, progress in `<outdir>/transcribe.log`), `scripts/merge_transcripts.py`.
- Proven twice (2026-11-27): 83-min podcast → 1539 segments; 11-min clip → 165 segments.

## Workspace layout

```
.
├── AGENTS.md
├── .opencode/
│   ├── agents/              # sub-agents: <name>.md (markdown w/ frontmatter, mode: subagent)
│   └── skills/              # skills: <name>/SKILL.md
├── models/                  # whisper model .bin files (gitignored, never commit)
├── media/
│   ├── raw/                 # downloads, READ-ONLY after download
│   ├── work/                # intermediates (safe to delete)
│   └── out/                 # final renders
├── scripts/                 # reusable shell/python wrappers
├── notes/
│   ├── experiments.md       # chronological log
│   ├── decisions.md         # architectural decisions + reasoning
│   ├── recipes.md           # proven commands
│   └── open-questions.md
└── projects/                # one folder per clip/edit job (manifest + outputs + analysis artifacts)
```

> Directory names for agents/skills follow OpenCode's conventions at the time of writing; confirm against the current OpenCode docs if discovery doesn't work.

## Tool conventions

### yt-dlp

- **Audio first.** The first fetch for any URL is audio-only (`-f "ba/b" --extract-audio`). Video segments come only after timestamps are chosen; full video only on the user's explicit call (log the instruction + reason). `scripts/yt_segment.sh` enforces this: `--full` requires `--reason`.
- **Segments first.** With timestamps, use `--download-sections "*START-END"` (repeatable); template must include `%(section_start)s-%(section_end)s`. Full download only when timestamps are unknown and the transcript needs full audio.
- Always save into `media/raw/<id>/` with a predictable template, e.g.
  `-o "media/raw/%(id)s/%(id)s.%(ext)s"` (video) or `-o "media/raw/%(id)s/%(id)s_%(section_start)s-%(section_end)s.%(ext)s"` (sections).
- Metadata: `--write-info-json` always. Subtitles best-effort and separate from audio: prefer `--sub-langs "en-orig"` first — manual `en` subs have been rate-limited (HTTP 429) while `en-orig` (auto) succeeds. Never let a subs failure block the audio fetch.
- Prefer `-f "bv*+ba/b"` with `--merge-output-format mp4` for video; `-f "ba/b"` for audio-only.
- Use `-F` first to inspect available formats when quality matters. If the default (web) client fails n-challenge, fall back to `--extractor-args "youtube:player_client=android"` for probing (audio may be limited to 360p muxed there).
- Never re-download if the `<id>` folder already exists, so check first.
- Keep `yt-dlp` current: `python3 -m pip install -U --user yt-dlp` (`~/.local/bin` shadows the system binary; system `/usr/bin` may not be writable).

### ffmpeg / ffprobe

- Run `ffprobe -v error -show_format -show_streams -of json <file>` before editing an unfamiliar file.
- Use `-n` (never overwrite) by default; use `-y` only for files in `media/work/`.
- **Fast cut (no re-encode)**: `-ss <start> -to <end> -i in.mp4 -c copy` (keyframe-aligned, may be imprecise).
- **Accurate cut (re-encode)**: put `-ss` after `-i` or re-encode with `libx264`/`aac`. Note the tradeoff in the log when you pick one.
- Default encode for review drafts: `-c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k -movflags +faststart`.
- Record: input, filter graph, codec choices, and the wall-clock time for each experiment.
- Vertical (9:16) outputs: state the crop/scale strategy used (center crop, face-tracked, letterbox/blur background).

### whisper-cli (whisper-cpp)

- Normalize first: `ffmpeg -n -i <in> -ar 16000 -ac 1 -c:a pcm_s16le <outdir>/audio16k.wav` (16kHz mono required).
- `scripts/whisper_transcribe.sh` handles the full path: normalize → transcribe (`-pp` progress to `<outdir>/transcribe.log`, `tail -f` it) → `transcript.{txt,srt,vtt,json}`.
- Long inputs (>30 min) are auto-split into 15-min chunks (memory safety: a full 83-min audio gets OOM-killed on 16GB RAM) and merged with `scripts/merge_transcripts.py`. Tune with `--chunk-minutes` / `--single-threshold-minutes`.
- Models live in `./models/` (gitignored, ~75–250MB each — confirm before downloading): `tiny.en` for drafts, `base.en` default, multilingual `base` for `--translate`/non-English.

### Hyperframes (when we get there)

- Treat it as the "complex composition" layer, with ffmpeg still doing the pre/post-processing.
- First task when introduced: read its docs, then write a minimal hello-world render and record the install steps, input format, and render command in `notes/recipes.md`.
- Evaluate against ffmpeg-only for the same task and log where each wins (control, speed, ergonomics, determinism).

## Exploration agenda

Work through these roughly in order. Check items off in `notes/experiments.md`.

1. [x] Environment check: versions of `yt-dlp`, `ffmpeg`, `ffprobe`, GPU/hwaccel availability (`ffmpeg -hwaccels`, NVENC/VAAPI).
2. [x] Download one short test video with metadata + subtitles; verify layout under `media/raw/`. (Done ×2: 83-min + 11-min, audio-first.)
3. [~] Basic edits: trim, concat, speed change, scale/crop to 9:16, audio normalize, burn-in subtitles. (Trim/crop/encode proven in `editor`'s source run; concat/speed/burn-in pending.)
4. [~] Clip selection: use transcript/subtitles to propose candidate segments (timestamps + rationale). (`analyst` subagent live — subjective v1 scoring; objective metrics later.)
5. [~] A per-job **manifest** format (JSON/YAML) describing source, segments, edits, outputs. Try to make edits replayable from the manifest alone. (Stub in use: `source/segments/edits/outputs` + `transcripts[]`; analyst candidates feed `segments[]` AND are stored as standalone artifact `projects/<job>/clips.json` with video metadata; edits/outputs replay not yet proven.)
6. [ ] Introduce Hyperframes for one overlay/title/caption task.
7. [~] Try the same workflow three ways: (a) plain scripts, (b) skills only, (c) agent + sub-agents. Compare. (a+b done; (c) `extractor` proven ×2, `analyst` proven ×1, `editor` built from proven run — first delegation pending.)

## Architecture questions to answer (skills vs. agents)

Use this to guide experiments. Record answers in `notes/decisions.md`.

- Which steps are **deterministic and repeatable** (good as skills/scripts)? Likely: download, probe, cut, concat, encode.
- Which steps need **judgment** (good as agents)? Likely: choosing clips, hooks/titles, deciding crop framing, QA of output.
- Where do sub-agents actually help (isolated context, parallelism, tool restriction) versus add overhead?
- What is the **contract** between steps (manifest file, directory convention, stdout JSON)?
- Where does a human need to approve (clip selection, final render)?
- How is state kept across runs (manifest on disk vs. conversation)?
- Cost/latency: which steps should run on cheaper/smaller models?

### Agent breakdown (extractor + analyst live; compiler new; rest are hypotheses)

| Agent                    | Responsibility                                               | Tools it needs                                    | Status |
| ------------------------ | ------------------------------------------------------------ | ------------------------------------------------- | ------ |
| `orchestrator` (primary) | Take a goal, plan, delegate, track manifest                  | read/write, task delegation                       | main session plays this role |
| `extractor` (sub)        | Audio-first fetch + metadata + transcribe, enforce policy    | bash (yt-dlp, ffmpeg, whisper-cli), write in `media/raw|work`, `projects/` | **live, proven ×2** |
| `analyst` (sub)          | Mines transcripts for viral/reel-worthy moments, returns ranked clip timestamps (read-only; orchestrator writes manifest) | read-only (transcript JSON/SRT, manifest) | **live — subjective scoring v1** |
| `compiler` (sub)         | Builds full-context compilation clips: finds narrative threads, collects serving moments, outputs ordered multi-part specs (1–10 compilations; read-only, orchestrator files) | read-only (transcript JSON/SRT, manifest) | **live — subjective scoring v1** |
| `narrator` (sub)         | Narrative & Continuity gate: full-context review of candidates, boundary correction, transition scoring/repair, sequencing, whole-compilation validation (read-only; orchestrator files timeline) | read-only (transcript JSON/SRT, manifest, clips.json) | **new — first run pending** |
| `editor` (sub)           | Downloads video sections + encodes clips per spec (clipping only + concat assembly for compiler jobs: cuts/crops/encodes/joins; subs + fancier edits are future) | bash (yt-dlp, ffmpeg, ffprobe), write `media/work`, `media/out`; NO edit tool (reports back, orchestrator files manifest) | **live** |
| `composer` (sub, later)  | Hyperframes-based overlays/titles/captions                   | bash (hyperframes), write                         | hypothesis |
| `reviewer` (sub)         | Probe outputs, check duration/audio/sync/format against spec | read-only + ffprobe                               | hypothesis |

### Skills (built ones are live; rest are hypotheses)

- `yt-segment-download` — **live.** Audio-first + segment-first yt-dlp conventions and recipes.
- `whisper-transcribe` — **live.** 16k mono normalize, chunked whisper-cli, `transcribe.log` progress.
- `ffmpeg-edit` — **live.** Section fetch, gap-rule bounds, 9:16 center crop, review-draft encode, ffprobe verification, concat assembly (§4). (Burn-in, transitions, face-tracked crops = future.)
- `video-probe` — standard ffprobe inspection and summary.
- `clip-manifest` — manifest schema + validation.
- `caption-burn` — subtitle generation/burn-in.
- `hyperframes-compose` — (later)

Start by writing the skills that fall out of experiments **after** a recipe has worked at least twice. Don't write a skill speculatively.

## Manifest sketch (iterate freely)

```json
{
  "job_id": "2026-11-27-example",
  "source": { "url": "…", "path": "media/raw/<id>/<id>.mp4" },
  "transcripts": [
    { "srt": "media/work/<job_id>/transcript.srt", "model": "ggml-base.en.bin", "segments": 0 }
  ],
  "segments": [
    {
      "start": "00:01:12.0",
      "end": "00:01:48.5",
      "label": "hook",
      "reason": "…"
    }
  ],
  "edits": [
    { "type": "crop", "aspect": "9:16", "strategy": "center" },
    { "type": "captions", "source": "subtitles", "style": "default" }
  ],
  "outputs": [
    { "path": "media/out/<job_id>/clip_01.mp4", "spec": "1080x1920, h264, aac" }
  ]
}
```

## Log formats

**`notes/experiments.md`** (append, newest last)

```
## YYYY-MM-DD — <short title>
- Goal:
- Command / approach:
- Result (output path, duration, size, time taken):
- What worked / what didn't:
- Follow-up:
```

**`notes/decisions.md`**

```
## <decision>
- Date:
- Context:
- Options considered:
- Choice + why:
- Revisit when:
```

## Definition of done (for any single editing task)

- Output exists in `media/out/` and plays.
- `ffprobe` confirms expected resolution, codec, duration (± tolerance), and an audio stream.
- Audio and video are in sync at start, middle, and end (spot-check).
- Command or script is recorded in `notes/recipes.md` or `scripts/`.
- Anything surprising is logged in `notes/experiments.md`.

## Out of scope for now

- Hosting, queues, web UI, multi-user concerns.
- Auto-publishing to platforms.
- Fine-tuning or training any models.

Revisit these only after the architecture decision (skills vs. agentic flow) is made.
