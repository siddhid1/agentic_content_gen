# Experiments log

Append newest last. Format per AGENTS.md.

## 2026-11-27 — Environment check
- Goal: Verify yt-dlp, ffmpeg/ffprobe versions and hwaccel availability (agenda item 1).
- Command / approach:
  - `yt-dlp --version`
  - `ffmpeg -version | head -n 1`
  - `ffprobe -version | head -n 1`
  - `ffmpeg -hwaccels`
  - `ffmpeg -encoders | grep -Ei "nvenc|vaapi|qsv|libx264|aac"`
- Result (output path, duration, size, time taken):
  - yt-dlp 2026.10.26
  - ffmpeg n9.0.2, ffprobe n9.0.2
  - hwaccels: vdpau cuda vaapi qsv drm opencl vulkan amf
  - encoders present: libx264, aac, h264_nvenc, hevc_nvenc, av1_nvenc, h264_vaapi/hevc_vaapi, h264_qsv/hevc_qsv
  - Workspace scaffolded: `media/raw|work|out/`, `scripts/`, `notes/`, `projects/`
- What worked / what didn't:
  - Worked: all tools present, NVENC + VAAPI + QSV compiled in.
  - Not yet tested: actual NVENC encode (needs GPU at render time), actual download.
- Follow-up: download one short user-provided test video with metadata + subs into `media/raw/<id>/`, then ffprobe it.

## 2026-11-27 — Segment-first extractor build (skills + agent + scripts)
- Goal: Build yt-dlp segment-first download + whisper-cpp transcription path. Full video only when necessary.
- Command / approach:
  - Verified `whisper-cli` (whisper.cpp 1.9.6-dev, `~/.local/bin/whisper-cli`), no models cached (`find / -name ggml*.bin` empty).
  - Verified `yt-dlp --download-sections "*START-END"` syntax via `--help`; `--force-keyframes-at-cuts` for clean cuts.
  - Created `.opencode/skills/yt-segment-download/SKILL.md`, `.opencode/skills/whisper-transcribe/SKILL.md`, `.opencode/agents/extractor.md` (subagent, segment-first enforcement).
  - Created `scripts/yt_segment.sh` (refuses full without `--full --reason`), `scripts/whisper_transcribe.sh` (ffmpeg 16k mono + whisper-cli txt/srt/vtt/json).
  - Tested: both `--help` clean; enforcement fails correctly (no-segments exit 1, full-without-reason exit 1); ffmpeg synth `sine=440:5s` → `audio16k.wav` (pcm_s16le, 16000Hz, mono) OK; whisper script correctly errors when model missing.
- Result (output path, duration, size, time taken):
  - Skills/agent/scripts on disk, executable, smoke-tested. No media downloaded (awaiting user URL + rights confirm).
  - `models/` empty, gitignored (`models/*.bin`).
- What worked / what didn't:
  - Worked: enforcement logic, 16k normalize, missing-model guard, OpenCode discovery (both skills listed).
  - Didn't / pending: end-to-end download + transcribe (needs URL + model download approval ~75-145MB).
- Follow-up: user provides URL + segments (or approves full with reason); approve `tiny.en` vs `base.en` model; then run one 10-30s audio-only segment → transcribe → manifest.

## 2026-11-27 — Audio-first policy + base.en model ready
- Goal: Honor user rule — audio first on any URL, full video only on explicit instruction. Prove whisper path.
- Command / approach:
  - Updated `yt-segment-download/SKILL.md` + `extractor.md`: first fetch ALWAYS `--audio-only`; video only after timestamps / explicit user call.
  - Downloaded `models/ggml-base.en.bin` (142MB, user-approved) via huggingface.
  - Tested: synth `sine=440:5s` → ffmpeg 16k mono → `whisper-cli -m base.en -l en --output-txt/srt/vtt/json` → all 4 outputs in ~1.07s (`(upbeat music)` on tone, expected).
- Result: whisper path proven end-to-end except real YouTube audio (awaiting URL).
- What worked: model load 110ms, encode 765ms, 4 outputs OK.
- Follow-up: send URL (rights confirm). I will run `scripts/yt_segment.sh --url <URL> --segments ... --audio-only` (or audio-only full if no timestamps), then transcribe + manifest. Full VIDEO only when you say so.

## 2026-11-27 — FlibCSZ93gM audio-first fetch (83min podcast)
- Goal: Audio-only full fetch for transcript path (no timestamps yet, user rule: audio first, full video only on explicit call).
- Command / approach:
  - `~/.local/bin/yt-dlp` user-install upgrade 2026.10.26 → 2026.11.23 (system `/usr/bin/yt-dlp` not writable; `~/.local/bin` shadows it). Old build failed n-challenge (`a.addOnDisposeCallback is not a function`) on deno+node; new build + default clients works with warning (needs `--remote-components ejs:github` for full n-solve, audio formats still listed).
  - Metadata: `FlibCSZ93gM | Michael B. Jordan EXCLUSIVE | 1:23:03` (4983s).
  - First attempt via `scripts/yt_segment.sh --full --audio-only` got subs (`en-orig.vtt` 825KB) then died on `en` subs HTTP 429 — no audio, no info.json (script `set -e` stopped). Lesson: subs failures are fatal in one-shot; split subs/audio or retry.
  - Retry audio-only without subs flags worked: `-f ba/b --extract-audio --audio-format wav --write-info-json` → format 251-1 (opus 122k) → `media/raw/FlibCSZ93gM/FlibCSZ93gM.wav` 913MB, 4983s + `info.json` 1.1MB.
- Result: `media/raw/FlibCSZ93gM/` = wav + info.json + en-orig.vtt. Normalize + `whisper-cli -m base.en -l en` launched in background → `media/work/2026-11-27-FlibCSZ93gM/`, manifest stub at `projects/2026-11-27-FlibCSZ93gM/manifest.json`.
- What worked / didn't: worked — user pip upgrade, android-client probe, audio retry. Didn't — one-shot subs+audio (429), script needs subs-tolerant mode.
- Follow-up: on transcribe finish — update manifest with transcript paths, propose clip candidates from transcript JSON + en-orig.vtt.

## 2026-11-27 — whisper script bug: -n + -y conflict
- Goal: First background transcribe failed instantly (help dump, no outputs).
- Cause: `scripts/whisper_transcribe.sh` passed both `-n` and `-y` to ffmpeg → `Error, both -y and -n supplied`.
- Fix: removed trailing `-y`, kept `-n` per repo rule. Re-runs require deleting the derived work file.
- Relaunched: `whisper_transcribe.sh --input media/raw/FlibCSZ93gM/FlibCSZ93gM.wav --outdir media/work/2026-11-27-FlibCSZ93gM --model base.en` in background (~83min audio, expect several minutes).

## 2026-11-27 — Transcribe progress logging
- Goal: User asked for visible progress on the running 83min transcribe (it runs silent without flags).
- Change: `scripts/whisper_transcribe.sh` now always passes whisper-cli `-pp/--print-progress` and tees output to `<outdir>/transcribe.log`. Live view: `tail -f media/work/<job>/transcribe.log`.
- Note: the currently running job was launched before this change, so it has no live log — it will just complete and notify. Progress logging applies to the next run onward.

## 2026-11-27 — 83min transcribe killed at 89%, fixed with chunking
- Goal: Full-audio whisper run died (`Killed`) at 6.5min, reaching 01:14:20/01:23:03. System has 15GB RAM with ~12GB used — long-audio whisper decode exceeded available memory.
- Fix: `scripts/whisper_transcribe.sh` auto-splits inputs over `--single-threshold-minutes` (default 30) into `--chunk-minutes` (default 15) pieces, transcribes sequentially, merges with new `scripts/merge_transcripts.py` (shifts srt/vtt/json timestamps by chunk offset, renumbers).
- Validated: 40s synth forced through chunk path (1 chunk OK); 2-chunk merge with fake +30s offset — srt renumbered, timestamps/JSON offsets shifted correctly.
- Relaunched 83min job: 4983s → 6× ~14min chunks, in background with `transcribe.log` progress.

## 2026-11-27 — 0GISrdSHUuk audio-first fetch (Chris Williamson, 11:07)
- Goal: Second URL, same rule — audio first, no video.
- Command / approach:
  - Metadata: `0GISrdSHUuk | The Worst Thing A Man Can Waste | 11:07 | Chris Williamson` (667s).
  - Audio + info-json without subs flags worked first try (format 251-20, 11.63MB webm → 123MB wav).
  - Subs best-effort separately: `en-orig.vtt` 97K OK, `en` 429 again — confirmed pattern: `en` manual subs rate-limit, `en-orig` (auto) works. Prefer `--sub-langs en-orig` first.
  - Manifest stub at `projects/2026-11-27-0GISrdSHUuk/manifest.json`. Transcription QUEUED — 83min job still on chunk-002/6, no parallel whisper (CPU/RAM). 11min → single pass, ~1-2min, will start when current job completes.

## 2026-11-27 — FlibCSZ93gM transcript done (1539 segments)
- Result: 6 chunks transcribed + merged in 8.5min wall. `transcript.{json 385K, srt 138K, vtt 131K, txt 82K}`.
- QA spot-check: 1539 segments, first `00:00:00,000` coherent intro, mid `00:46:00` OK, last ends `01:23:03,000` matching 4983s duration. Chunk seams clean.
- Manifest updated with transcript paths. Started queued 0GISrdSHUuk transcribe (667s → single pass) in background.

## 2026-11-27 — 0GISrdSHUuk transcript done (165 segments)
- Result: 11min audio in ~1min wall, single pass. `transcript.{json 37K, srt 16K, vtt 16K, txt 10K}`.
- QA: 165 segments, 00:00 → 00:11:06, opens on-theme ("obsession"). Manifest updated.
- Pipeline status: extractor path (audio-first → chunked whisper → merged transcript → manifest) now proven twice, both jobs.

## 2026-11-27 — `analyst` subagent built (subjective viral scoring v1)
- Goal: Research agent that mines transcripts for viral/reel-worthy moments and returns ranked timestamps for multiple clips.
- Approach: `.opencode/agents/analyst.md` (mode subagent, read-only: no edit/shell). Inputs: job_id, clip_count (5), 15–60s bounds. Scores subjectively v1 — hook-in-3s, quotability, emotional charge, surprise, self-containment, shareability — with 1–2 line rationale each. Outputs manifest-ready JSON + readable ranked list. Objective metrics explicitly parked.
- AGENTS.md updated: analyst row live, agenda item 4 in-progress, open-questions notes objective-metrics future.
- Follow-up: first delegation — run `analyst` on 0GISrdSHUuk (165 segments, 11min) and review candidate quality before trusting it on the 83-min job.

## 2026-11-27 — First `analyst` delegation: 5 candidates, all verified
- Result: analyst swept 11:07 end-to-end, excluded sponsor/outro (00:10:04+), returned 5 non-overlapping 19–32s candidates spread 00:00–00:07 with verbatim hooks + 1-2 line rationales + reel titles.
- QA (orchestrator): no overlaps, all within 667s duration, hooks verified verbatim in transcript JSON, durations match claims. Filed into `projects/2026-11-27-0GISrdSHUuk/manifest.json` segments[].
- What worked: output contract held (manifest-ready JSON + readable list), full-duration sweep, sensible exclusions. Review before trusting on 83-min job: PASSED.
- Follow-up: cutting video clips needs VIDEO bytes — requires user's explicit full/segment video fetch call (audio-only so far). Then `editor` work: download segments + 9:16 crops.

## 2026-11-27 — Analyst output stored as `clips.json` artifact
- What: `projects/2026-11-27-0GISrdSHUuk/clips.json` (artifact_version 1) bundles the 5 analyst candidates with full video metadata (title, uploader, upload_date, duration, views/likes/comments, tags, description, thumbnail) + source file paths + analyst run info (subjective-v1, bounds, verification note, sponsor exclusion).
- Convention going forward: every analyst run writes `projects/<job>/clips.json` alongside `manifest.json` (whose `segments[]` mirrors the candidates). AGENTS.md projects line + item 5 updated.

## 2026-11-27 — Core logic pushed to GitHub
- What: `git init` + hardened `.gitignore` (models/, media blobs, *.wav/mp4/vtt/srt/info.json) + push to `siddhid1/agentic_content_gen` (`main`).
- In: AGENTS.md, `.opencode/` (extractor, analyst, 2 skills), `scripts/` × 3, `notes/` × 4, project manifests + clips.json, dir `.gitkeep`s. Out: all audio/video/models (~1.2GB stays local). Repo footprint 244K.

## 2026-11-27 — 5 reel clips generated from analyst output (0GISrdSHUuk)
- Goal: Turn analyst's 5 candidates into playable 9:16 clips.
- Commands:
  - `scripts/yt_segment.sh --url <url> --segments "00:04:16-00:04:40,..." ` (5 sections, video path) — first attempt died on `en` subs 429 again; fixed script to match skill (subs now best-effort + non-fatal, `en-orig` only). Re-ran OK in 3m20s.
  - Bonus: sections came down in 4K (3840x2160), so 9:16 center crops downscale to 1080x1920 (sharp).
  - `ffmpeg -n -i <section>.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920" -c:v libx264 -crf 20 -preset veryfast -c:a aac -b:a 160k -movflags +faststart media/out/2026-11-27-0GISrdSHUuk/clip_0N.mp4` × 5 — 36s total.
- Result: clip_01..05.mp4, all 1080x1920 h264+aac, 6–12MB. A/V durations match ≤0.03s on all five. Manifest `edits[]` + `outputs[]` filled.
- Definition-of-done check: outputs exist and play (ffprobe OK), res/codec confirmed, A/V in sync, commands in recipes/scripts, logged here.
- This was the first `editor`-shaped work (done inline, like extractor v1) — codify `editor` subagent + `ffmpeg-edit` skill next after one more repeat.

## 2026-11-27 — `editor` subagent + `ffmpeg-edit` skill built (clipping only)
- What: `.opencode/agents/editor.md` (mode subagent, shell for yt-dlp/ffmpeg/ffprobe, NO edit tool — reports structured JSON back, orchestrator files manifest) + `.opencode/skills/ffmpeg-edit/SKILL.md` (section fetch, accurate trims, 9:16 center crop, review-draft encode, ffprobe verification).
- Scope: clipping only. Subtitle burn-in, transitions, face-tracked crops explicitly future — new skills first, no improvised filters.
- AGENTS.md updated: editor row live, ffmpeg-edit live, agenda items 3 and 7 updated. First real delegation pending (next clip batch).

## 2026-11-27 — extractor zksgMtoEB3Y: full audio + base.en transcript
- Goal: full transcript of "You Can Have Everything You Want in 90 Days" (MoreMozi, 599s) for 5-clip selection, no timestamps yet.
- Command / approach: `scripts/yt_segment.sh --url "https://www.youtube.com/watch?v=zksgMtoEB3Y" --full --reason "need full transcript for 5-clip selection, no timestamps yet - user request 2026-11-27" --audio-only` (full AUDIO, not video — segments-first policy; video sections come after analyst picks timestamps). Then `ffmpeg -n -i media/raw/zksgMtoEB3Y/zksgMtoEB3Y.wav -ar 16000 -ac 1 -c:a pcm_s16le media/work/2026-11-27-zksgMtoEB3Y/audio16k.wav`, then `scripts/whisper_transcribe.sh --input .../audio16k.wav --outdir media/work/2026-11-27-zksgMtoEB3Y --model models/ggml-base.en.bin` (note: --model takes a path, `base.en` alone errors). Subs best-effort: en-orig auto-subs fetched (101KB .vtt) alongside manual-en attempt.
- Result (output path, duration, size, time taken): media/raw/zksgMtoEB3Y/zksgMtoEB3Y.wav 598.69s/110M (fetch ~11s incl. challenge-solver warnings, n-challenge unsolved but audio format 251-7 succeeded); audio16k.wav 19M; transcript.{txt(1992 words),srt,vtt,json} 111 segments, single-pass whisper base.en ~50s wall (16 threads). Manifest: projects/2026-11-27-zksgMtoEB3Y/manifest.json.
- What worked / what didn't: worked — audio-first full fetch + single-pass transcribe for sub-30min input; en-orig subs succeeded. Didn't — `--model base.en` rejected (script needs full path models/ggml-base.en.bin); yt-dlp JS-challenge warnings (deno/node remote components skipped) but non-fatal.
- Follow-up: analyst mines transcript.json (111 segs) for 5 clip candidates → editor fetches video sections.

## 2026-11-27 — zksgMtoEB3Y 5 clips end-to-end (extractor→analyst→editor)
- Goal: 5 reels from "You Can Have Everything You Want in 90 Days" (MoreMozi, 599s).
- Command / approach:
  - extractor: audio-only full WAV (110M) → normalize 16k mono → whisper base.en single pass ~50s → 111 segments, 1992 words.
  - analyst: subjective-v1, 5 non-overlapping 15-45s candidates spread 0:00-9:51, hooks verified verbatim.
  - editor: sections-only video fetch (1080p source, soft upscale to 1080x1920) → `crop=ih*9/16:ih,scale=1080:1920` + libx264 crf20 veryfast / aac 160k + faststart ×5.
- Result: media/out/2026-11-27-zksgMtoEB3Y/clip_01..05.mp4 (15s/28s/24s/41s/45s, 2-12MB), all 1080x1920 h264+aac, AV drift 0.00s. Manifest edits[]+outputs[] filed, clips.json artifact written. Wall ~4min editor + ~1min transcribe.
- What worked / didn't: full agent chain (extractor→analyst→editor delegation) worked first try; 1080p source = soft upscale (vs 4K sharp last job). Center crop only, no face-track.
- Follow-up: captions/burn-in + face-tracked crops still future skills.

## 2026-11-27 — Abrupt clip ends fixed with waveform-snapped bounds (0GISrdSHUuk)
- Problem: all 5 clips cut mid-word — analyst timestamps land inside whisper's final segment (final word runs 80–600ms past). Worst: clip_05 ended on dangling "you."
- Fix: `scripts/snap_bounds.py` (new): semantic cover-the-segment + `silencedetect` snap. Rules learned the hard way: tight silence window (+1s, pauses ≥0.25s — farther silences are mid-next-thought); starts snap FORWARD to hook onset within +1.5s (never drag previous-sentence tail); detection floor `-30dB:0.15s`; `-nostdin` everywhere (ffmpeg eats heredocs); pad downloads head -2s/tail +6s.
- New bounds: c1 00:04:16.85–00:04:40.80, c2 00:06:21.08–00:06:40.35, c3 00:00:21.28–00:00:40.36, c4 00:06:46.52–00:07:18.34 (true breath pause), c5 00:02:19.35–00:02:39.24. Micro-fades `afade in 0.02s / out 0.15s`.
- Re-cut all 5 from padded sections; A/V ≤0.04s on all five. `clips.json` keeps analyst + snapped bounds (`bound_snap` block); manifest `edits[]` records method. Recipe added to `ffmpeg-edit` skill §5.

## 2026-11-27 — Clean slate + full pipeline re-run (all delegated)
- What: wiped media/{raw,work,out} + projects/* (1.9G reclaimed; code, skills, agents, notes, models kept). Committed wipe. Re-running extractor→analyst→editor on all three URLs via subagents, shortest first.
- Order: 0GISrdSHUuk (11min) → zksgMtoEB3Y (10min) → FlibCSZ93gM (83min, chunked).
- 2026-11-27 update: Jordan episode (FlibCSZ93gM) KILLED from the queue per user — re-run covers the two short videos only.

## 2026-11-27 — extractor re-run job 1/2: 0GISrdSHUuk audio-first + transcribe
- Goal: fresh pipeline re-run job 1 of 2 (FlibCSZ93gM killed; zksgMtoEB3Y is job 2). No timestamps yet → audio-only full with logged reason.
- Command / approach:
  - scripts/yt_segment.sh --url "https://www.youtube.com/watch?v=0GISrdSHUuk" --full --reason "fresh pipeline re-run job 1 of 3: no timestamps yet, audio-first full needed for transcription" --audio-only
  - Subs: en-orig.vtt auto-fetch succeeded (best-effort, non-blocking).
  - scripts/whisper_transcribe.sh --input media/raw/0GISrdSHUuk/0GISrdSHUuk.wav --outdir media/work/2026-11-27-0GISrdSHUuk --model models/ggml-base.en.bin --lang en (single pass, 11min < 30min threshold)
- Result: "The Worst Thing A Man Can Waste", 667s (11:07). Raw WAV 128M + info.json + en-orig.vtt (133M dir). audio16k.wav 21M. Transcript: 165 segments, 1841 words, base.en, ~49s wall (16 threads). Manifest: projects/2026-11-27-0GISrdSHUuk/manifest.json.
- What worked: n-challenge warnings but opus 251 format downloaded fine; matches prior run's 165-segment count exactly.
- Follow-up: hand off to analyst for clip candidates; editor fetches video sections only after timestamps chosen.

## 2026-11-27 — extractor: zksgMtoEB3Y audio-first fetch + transcribe (job 2 of 2)
- Goal: Fetch + transcribe https://www.youtube.com/watch?v=zksgMtoEB3Y (job_id 2026-11-27-zksgMtoEB3Y, "You Can Have Everything You Want in 90 Days" MoreMozi ~10min). Fresh run; FlibCSZ93gM untouched.
- Command / approach: `scripts/yt_segment.sh --url ... --full --reason "job 2026-11-27-zksgMtoEB3Y: no timestamps yet, first fetch audio-only full for transcript" --audio-only` → `scripts/whisper_transcribe.sh --input media/raw/zksgMtoEB3Y/zksgMtoEB3Y.wav --outdir media/work/2026-11-27-zksgMtoEB3Y --model models/ggml-base.en.bin --lang en`. Manifest → projects/2026-11-27-zksgMtoEB3Y/manifest.json.
- Result: audio-only FULL (no timestamps yet — transcript path, per audio-first policy). media/raw/zksgMtoEB3Y/zksgMtoEB3Y.wav 110M, 598.7s (9:59, matches YT 599s) + info.json + en-orig.vtt subs (101KB, auto-subs succeeded). Normalized audio16k.wav 19M. Transcribe single-pass (under 30min threshold) with ggml-base.en.bin, 1m36s wall → transcript.{txt,srt,vtt,json}: 111 segments, 1992 words. Spot-check in sync (first 0:00-0:05 "productivity hack", mid 4:42 "Saturday afternoons off", last 9:56-9:58 "rest of your life").
- What worked / what didn't: audio fetch ~10s; subs best-effort succeeded via en-orig (no 429); whisper single pass fine for 10min.
- Follow-up: ready for analyst clip mining (transcript.json has per-segment ms timestamps).

## 2026-11-27 — Full delegated re-run complete (2 videos, 10 clips)
- Chain per video: extractor → analyst → editor, all via subagents; orchestrator filed manifests only.
- 0GISrdSHUuk: 165 segs → 5 candidates → 5 clips (14.7–57.3s), 4K source = sharp downscale, all drift ≤0.038s.
- zksgMtoEB3Y: 111 segs → 5 candidates → 5 clips (14.7–54s), 1080p source = soft upscale (noted). Editor caught truncated section download at verification (drift 14.8s), re-fetched, re-snapped, re-encoded clean — recipe earns its keep.
- FlibCSZ93gM killed per user; not re-run.

## 2026-11-27 — Room-tone landings fix abrupt clip ends (zksgMtoEB3Y re-cut)
- Diagnosis: v1 tails measured -91dB (digital silence) — bounds were correct but endings felt chopped (speech-stop + nothing).
- Fix: snap_bounds.py --room-tone 0.5 (land inside the pause, not at its edge); fade-out 0.15s -> 0.3s; skill §5 updated.
- Result: 5/5 re-cut, tails now ~-19dB mean decaying signal, A/V drift ≤0.033s. Manifest + skill updated.
- Probe lesson (from editor): tail-check with -ss BEFORE -i falsely reads -91dB (fast-seek artifact); always -ss AFTER -i for tail probes.

## 2026-11-27 — Gap-rule ends replace waveform hunt (zksgMtoEB3Y re-cut v3)
- Rule: G = next-sentence start - last-sentence end; G>=10s -> +1s; G<10s -> midpoint (capped +1.5s); overlap -> +0.2s. Implemented as snap_bounds.py --gap-rule. Starts unchanged (hook onsets).
- Result: 5/5 re-cut, A/V drift ≤0.03s. Ranks 3+5 tightened vs room-tone version (old logic had crossed into next sentence). Tails decay to silence via 0.3s fade.
- Probe lesson #2 (from editor): volumedetect under output-seeking measures CUMULATIVE audio from 0 — extract window to wav first, then measure. Recorded in recipes.
- Open: clip_05 starts with ~0.5s soft lead-in (onset snap caught sub-threshold sound pre-voice). Start behavior frozen for this round.

## 2026-11-27 — Word-anchored gap-rule ends (zksgMtoEB3Y re-cut v4)
- Change: snap_bounds.py --words-json (anchor to last word token, not segment end) + gap-cap 1.5 -> 0.6. New tokens_full.json via whisper --output-json-full (~47s).
- Result: 5/5 re-cut, A/V drift ≤0.023s. Clip_01 tail fixed (ends on speech + fade, max -20.6dB).
- Caveat (editor-verified): word tokens ALSO overshoot true speech end by ~1s (clip_02 token claims 16.58, audio silent from ~15.5). Clips 2-5 carry 1.5-2s airy tails. Next step if wanted: acoustic clamp on the word anchor (silence-detect pull-back) — parked, user dropped waveform for ends.

## 2026-11-27 — clip_01 pure gap-method cut (no dead air, no fade)
- User call: regenerate rank1 with ONLY the gap rule — midpoint end, zero fade, zero room tone.
- Cut 0.92 -> 16.32 from padded section, no afade. 15.4s, 1080x1920 h264+aac.

## 2026-11-27 — Pure gap rule locked in, Hormozi set complete (v6)
- User verdict: pure gap midpoint is exactly right. snap_bounds.py rewritten: gap rule is the ONLY end method (waveform/room-tone/word-anchor code removed). ffmpeg-edit §2 rewritten to match: no fades, hard cuts.
- Clips 02-05 re-cut pure-gap, bounds reproduced exactly, A/V drift ≤0.03s. Clip_01 (pure gap, no fade) approved as template.
- Full Hormozi set now: 5/5 pure-gap hard cuts. Williamson set still on older method — same treatment on request.

## 2026-11-28 — Dzoi7S_BXAc full pipeline (extract → analyst → editor, pure gap rule)
- Goal: Generate 5 9:16 reel clips from `https://www.youtube.com/watch?v=Dzoi7S_BXAc` ("GTA co-creator on GTA 4 writing process | Dan Houser and Lex Fridman", 9:28, job_id `2026-11-28-Dzoi7S_BXAc`).
- Command / approach: Audio-first full fetch via `scripts/yt_segment.sh --full --audio-only` → `scripts/whisper_transcribe.sh` (`ggml-base.en.bin`, single pass, 42.2s) → `analyst` subagent (5 ranked candidates, 29–46s) → `editor` subagent (padded video sections via `yt_segment.sh`, `snap_bounds.py` pure gap rule, 9:16 center crop `1080x1920` `libx264 crf=20 veryfast`, `aac 160k`).
- Result: 5/5 clips in `media/out/2026-11-28-Dzoi7S_BXAc/clip_01.mp4`..`clip_05.mp4` (45.8s, 31.1s, 32.5s, 37.4s, 40.6s; total 33M; all `1080x1920 h264+aac`, A/V drift ≤ 0.03s). Manifest in `projects/2026-11-28-Dzoi7S_BXAc/manifest.json`.
- What worked / what didn't: 1080p source (`616+251-1`) soft-upscaled to `1080x1920`; `PATH="/usr/bin:$PATH"` needed for `yt-dlp` because `~/.local/bin/yt-dlp` had a broken mise python3 path; Rank 5 `snap_bounds.py` fell back to `semantic` before section start so editor snapped start to detected speech onset at `466.08s`.
- Follow-up: Ready for review.

## 2026-12-01 — First YouTube upload via Data API v3 (zksgMtoEB3Y clip_01)
- Auth: OAuth Desktop-app flow, scopes youtube.upload + youtube.readonly (upload-only scope fails channels.list — fixed). Channel "SD" verified. Test-mode tokens: re-auth weekly until consent screen leaves testing.
- Upload: clip_01 (15.4s) -> Eq02DEbLKh0 (https://youtu.be/Eq02DEbLKh0), unlisted, 4s wall. Status uploaded/processing at file time. Quota spent: 1600 + ~2 reads.
- Tooling: scripts/yt_upload.py + youtube-upload skill (.opencode + .agents mirrors). Secrets gitignored.

## 2026-12-01 — Comment pull for zksgMtoEB3Y (yt_comments.py)
- New script scripts/yt_comments.py: commentThreads.list (100/page) + comments.list per reply thread. Needs youtube.force-ssl scope (upload+readonly insufficient) — added to both scripts, 3rd OAuth round, final scope set.
- Result: 107 threads + 71 replies -> media/work/2026-11-27-zksgMtoEB3Y/comments.json. Top: "i open this vd instead of doing the work" (736 likes, 18 replies); 16-17hr days awe; book rec; anti-hustle take.
- Use: future objective viral metrics (comment density/velocity per timestamp region) + audience language mining for titles/hooks.

## 2026-12-01 — Batch upload: 5 more clips (quota-capped)
- Uploaded unlisted: Hormozi 02 (aKb1U15jDH4), 03 (gtvdiY2xo5Y), 04 (GiB3F39EHXk), 05 (yM3kxzFmiHI) + Williamson 01 (O8T1Lvyfd04). 2 processed, 3 processing at verify time.
- Quota day total ~9,650/10,000 (6 uploads + reads). REMAINING for tomorrow: Williamson 02-05.

## 2026-12-01 — Public batch: Williamson 02-04 live, 05 blocked by channel cap
- Uploaded PUBLIC: 02 y5KYfs54vAc, 03 f7xnm4Bxm7g, 04 sW4LQHr_4SY (all verified). 05 rejected: uploadLimitExceeded — CHANNEL-level daily cap (~10/day on this account), NOT API quota (console still shows headroom).
- Found user's manual curl upload of clip_02 (luDmBR_kQaw 18:24) -> duplicate live; recommend deleting one in YT Studio.
- Lesson: two separate ceilings — API quota (100 uploads/day/project) vs channel upload limit (~10/day new accounts, rolling). Batch planner must check both; API console alone misleads.
- Remaining: Williamson 05 -> retry after channel-limit reset.

## 2026-12-01 — Second channel onboarded + all 10 clips mirrored (Zico Park)
- 2nd account authed (token-second.json, separate file). All 10 clips re-uploaded PUBLIC, driven from clips.json metadata. 10/10 landed, no channel-cap trip on Zico Park.
- Manifest outputs[] migrated to uploads[] per-account records (SD vs Zico Park).
- Pre-existing non-public videos on Zico Park left untouched.

## 2026-12-02 — extractor: 1m1bHTyTK3Y audio-first fetch + transcribe
- Goal: fresh pipeline job 2026-12-02-1m1bHTyTK3Y, audio-first full (no timestamps yet) + base.en transcript.
- Reason (full audio): fresh pipeline job, no timestamps yet — audio-only full for transcript-first clip selection. No video bytes fetched.
- Command / approach: scripts/yt_segment.sh --full --reason "..." --audio-only (yt-dlp 2026.11.23 via ~/.local/bin); subs best-effort en-orig succeeded (58KB .vtt); ffmpeg normalize to 16k mono; scripts/whisper_transcribe.sh --model models/ggml-base.en.bin --lang en (single pass, 410s < 30min threshold).
- Result: media/raw/1m1bHTyTK3Y/1m1bHTyTK3Y.wav (76M, 410.11s), .info.json + .en-orig.vtt; media/work/2026-12-02-1m1bHTyTK3Y/audio16k.wav (13M) + transcript.{txt,srt,vtt,json}; transcribe ~77s wall; 125 segments, 1285 words; manifest projects/2026-12-02-1m1bHTyTK3Y/manifest.json.
- What worked: audio fetch ~6.5s; en-orig subs succeeded (manual en 429 avoided per skill); single-pass whisper, no chunking needed.
- Spot-check: first seg 00:00:00 "women never do something just once" ✓; mid seg #62 00:04:35 "If she values you..." ✓; last seg 00:06:49 outro ✓. Note: one SRT entry (#18 ~00:57) has empty text; seg #100/#124 share outro line (likely repeated in video, not a merge bug).
- Follow-up: analyst clip mining on transcript.json when requested.

## 2026-12-02 — 1m1bHTyTK3Y pipeline complete, uploads queued (both channels capped)
- Extract (125 segs, 77s) -> analyst (5 verified) -> editor (5 clips, drift ≤0.023s) -> rank2 start fixed to hook (66.6s, 16.97s).
- Transcript corrupt 00:03:32+ (whisper loop); truths 5-6 unrecoverable with base.en. Back-half re-decode partially clean.
- Uploads BLOCKED both accounts (uploadLimitExceeded, rolling ~10/day channel cap). 10 clips queued for retry post-reset. SD still owes Williamson-05 too.

## 2026-12-02 — `compiler` agent built (full-context compilations, 1-10)
- What: `.opencode/agents/compiler.md` + `.agents/agents/compiler.md` (read-only, like analyst). Finds narrative threads (setup->evidence->payoff), outputs ordered 2-5 part specs per compilation, manifest `compilations[]` contract.
- Supporting changes: ffmpeg-edit §4 concat assembly recipe (both mirrors); editor accepts compiler jobs (concat = assembly, still no effects); AGENTS.md table.
- Not yet run — first delegation pending (Therapist "6 truths" video is the natural fit).

## 2026-12-02 — Compiler maiden job: 3 compilations assembled (therapist)
- Extractor -> compiler -> editor chain works. 3 comps (81/69/82s actual vs 68/59/72 spec — gap rule completes sentences, deterministic).
- Editor judgment verified: rejected tool backward-snap (same 9s lead-in caught before), applied re-encode-at-join hatch where demuxer drift exceeded 0.05 (AAC seam padding, not desync).
- Corrupt-span compliance held: only verified 275-280 used from 00:03:32+.

## 2026-12-01 — `narrator` agent built (Narrative & Continuity, per spec)
- What: `.opencode/agents/narrator.md` + `.agents/agents/narrator.md` (read-only). 7 stages: context model -> clip analysis (12-role taxonomy + dependencies) -> boundary correction -> transition scoring (0-1, configurable thresholds, 10-class relationships) -> bounded repair (6-step priority, max_revisions) -> sequencing (structures A-E, nonlinear allowed+flagged) -> 10-check whole-compilation validation.
- Output: video_analysis/compilation/selected_moments (original+corrected timestamps)/transitions/rejected_moments/final_sequence/validation contract; orchestrator files, editor executes unchanged.
- Deviations from spec (only where it touched existing code): prompt-agent not coded agent (no provider abstractions exist); scores subjective v1; validation = contract + orchestrator mechanical checks; tests = golden-set human review.
- No existing files modified except AGENTS.md row + this log.

## 2026-12-02 — Narrator maiden run + re-cut complete (therapist comps)
- Narrator reviewed 3 compilations: APPROVED all, comp_03 primary. 2 critical end-fixes (C3-P1 triplet, C3-P3 dangling Why?), 1 start repair (C2-P2, overridden: garble cost > dangle cost), hygiene trims, corrupt-span exclusion held.
- Editor re-cut to corrected bounds: 9/9 joints clean, drift ≤0.034, C2-P2 override respected, 275-280 island exact. Skill §4 re-encode hatch used for 2 joins.
- Retitled comp_03 per narrator (6-Truths -> 4 Brutal Truths; only 4 usable). Filed timeline + outputs; pushed.

## 2026-12-02 — Narrator GENERATE mode added (both mirrors)
- Change: narrator now has two modes. REVIEW (default, unchanged) gates analyst/compiler output. GENERATE (mode: generate) reads the transcript alone and constructs compilations itself — Stage 0 moment mining (threads from its own context model, 2-5 parts each, punchy-but-unpunchy-serving moments excluded), then the same boundary/transition/sequencing/validation discipline.
- Rationale: user wants narrative-first compilation straight from the transcript, without compiler candidates as input. Existing stages untouched; review mode fully backward compatible.

## 2026-12-03 — Narrator GENERATE mode maiden run (therapist, unanchored)
- Mode: generate, no access to compiler/analyst outputs. 3 compilations built straight from transcript: C1 "Never Just Once" 41.1s (A-structure, nonlinear island closer), C2 "She Never Says Sorry" 32.5s, C3 "Don't Stay Without Respect" 87.3s. 11 transitions scored, all >=0.74, APPROVED. The three tile the clean region with zero overlap.
- BONUS FINDING: corruption loop starts 02:52.96 (S46-S48), not 03:32 — refined clean map: [0,172.96] + S49 island [188.72,212.32] + verified island [275.32,280.32].
- Orchestrator verification: durations exact (41.06/32.52/87.28), no intra/cross overlaps, corruption zones clean, S49 island text confirmed.
- Repair discipline observed: 3 garble-excising boundary corrections, 1 repair evaluated-and-rejected (garble cost > dangle cost), rejected-spans list complete (8 spans, reasons).
- Filed under clips.json/manifest "narrative_generated" (compiler compilations + review timeline preserved for comparison). Editor assembling gen_01..03 with special audio-check flag on the 23.6s two-sentence segment (03:08.72-03:32.32).

## 2026-12-03 — MAJOR FINDING: whisper "corruption" is hallucination, audio is clean
- Editor's special audio check on gen3 P5 (188.72-212.32): no dead air, no loop residue — wall-to-wall real speech (~9 sentences per YouTube en-orig subs). The two target sentences sit at the span's end (~204.9-212.35). "23.6s/2 sentences" was whisper mis-segmentation.
- The "junk" span 175.72-188.72 is ALSO real speech per YT subs (father-respect context, on-thesis). base.en hallucinated the loop; the en-orig subs are ground truth for this Hinglish video.
- Consequence: gen_03 P4->P5 seam opens mid-word (188.72 inside "not" of "she is not respecting you") — narrator revision round 1 dispatched with the evidence (within its max_revisions=2).
- gen_01/02 assembled clean: 40.32s/31.76s, drift 0.025/0.005, joints verified. gen_03 assembled 87.12s drift 0.049 (tail residue trimmed 5.3ms, "recognize your value" fully audible).
- Lesson recorded: for Hinglish sources, treat whisper base.en transcripts as suspect in "repetitive" regions — cross-check against en-orig subs before declaring spans unusable.

## 2026-12-03 — Narrator revision round 1 (gen_03) filed; editor re-assembling
- Narrator used the editor's sub-verified evidence directly (read en-orig word timings itself): P5 revised to 02:52.96-03:09.05 (father-respect evidence, butt-joins P4 at the real 872ms pause, may cut as one span), payoff carved to new P6 03:23.80-03:32.40 at the TRUE onset (203.9 estimate would have clipped "friend"; old end shaved 29ms off "value"). Weakest seam 0.74 -> 0.95; new P5->P6 0.80. C3 total 88.37s, coherence 0.85 -> 0.88.
- Corruption claims RETRACTED for all post-02:52.96 spans (real speech); exclusions now editorial-only with reasons (compassion beat defuses peak; first-two-dates frame shift; 63s analogy balloons; Truth #6 different thread). Truth #6 verified real — supersedes "only 4 truths" premise (comp_03 retitle note now stale, flagged, no action taken).
- Bonus fixes: P3/P4 seam 02:32.84 -> 02:32.70 (was clipping "Fourth" onset, which P6's "Fifth" enumerates from). C1 hook text noted as whisper paraphrase (subs: "sees you" not "values you") — bounds clean, metadata only.
- Orchestrator verification: 6 parts sum 88.37 exactly, no overlaps, C2/C3 flush adjacency holds. Revision filed to clips.json/manifest; editor re-assembling gen_03 with snap windows + never-clip rules.

## 2026-12-03 — GENERATE-mode loop complete (therapist): gen_01-03 final
- gen_03 re-assembled per revision: 88.37s content (audio exact = spec sum), drift 0.0336 (join re-encode per hatch after copy-concat 0.0547), 5/5 joints clean. All narrator snap windows honored: P5 end 189.05 in window, P6 opens on full "My friend" (not mid-word), "Fourth" restored at P3 seam, "value." completes.
- Full loop exercised: narrator mine -> editor assemble -> editor audio evidence -> narrator revision (1 of 2 rounds) -> re-assembly. The architecture's feedback loop works end to end on a real job.
- Final state: gen_01 40.32s / gen_02 31.76s / gen_03 88.37s, all 1080x1920, drifts 0.025/0.005/0.034. Compiler set (comp_01-03) preserved for A/B.
- Probe lesson #3 (editor): -f null energy probes with output-side -ss measure [0, ss+t) — two-stage extract-to-WAV required (already in recipes; re-confirmed).
