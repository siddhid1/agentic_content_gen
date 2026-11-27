# Decisions

## Subagents: when to delegate vs. do directly
- Date: 2026-11-27
- Context: User asked why the extractor subagent wasn't used for the first two extractions.
- Options considered: (a) delegate immediately per design, (b) run directly in main session.
- Choice + why: (b) for the first runs — the pipeline was being invented live (n-challenge failure, yt-dlp upgrade, subs 429 split, ffmpeg -n/-y bug, OOM → chunking + merge script). That needed tight debug loops plus mid-stream user decisions (audio-first rule, model choice, progress logging, second URL). A subagent would have added context-shuttling overhead while the scripts themselves were broken.
- Revisit when: now — skills/scripts are proven, so routine URL → audio → transcript work goes to `extractor` going forward. Still open: the AGENTS.md comparison test (scripts vs skills-only vs agent+subagents).

## Segment-first policy + extractor shape
- Date: 2026-11-27
- Context: User wants yt-dlp + whisper-cpp path where segments are default, full video only when necessary.
- Options considered: (a) single script doing all, (b) two skills + one subagent + two thin scripts.
- Choice + why: (b). Two skills (`yt-segment-download`, `whisper-transcribe`) for reusable instructions, one `extractor` subagent to enforce the policy and write `projects/<job>/manifest.json`, two thin scripts for replayability. Matches AGENTS.md candidate breakdown (fetcher/transcriber) and "skills after proven" loop.
- Revisit when: end-to-end run shows friction (e.g. chapter-based vs time-range sections, model accuracy).

## Workspace scaffold
- Date: 2026-11-27
- Context: Repo had only AGENTS.md. Needed standard layout to start exploration.
- Options considered: full layout with opencode.json + .opencode/agents now vs. minimal media/scripts/notes/projects first.
- Choice + why: minimal scaffold now (media/, scripts/, notes/, projects/). Defer opencode.json and agents/skills until recipes proven twice per AGENTS.md rule.
- Revisit when: first切 recipe repeats, or agent breakdown test starts.
