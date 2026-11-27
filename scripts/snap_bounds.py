#!/usr/bin/env python3
"""Snap clip boundaries (semantic + acoustic).

Given a transcript and semantic start/end times, extends the end through the
spoken segment, then lands inside the next real pause (trailing room tone)
-- or, with --gap-rule, applies the transcript-only gap rule and retires the
waveform hunt for ends. Pulls the start forward to the hook's speech onset.
Outputs JSON {start, end} in seconds.

Usage:
  snap_bounds.py --audio <wav/mp4> --audio-offset <s> --transcript transcript.json \\
      --start 00:04:16 --end 00:04:40 [--min-silence 0.15] [--gap-rule]
--audio-offset: where <audio> starts relative to transcript time (for padded slices).
"""
import argparse
import json
import re
import subprocess


def to_s(t):
    t = str(t).replace(",", ".")
    if ":" in t:
        h, m, s = t.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    return float(t)


def load_segments(path):
    d = json.load(open(path))
    return [(to_s(s["timestamps"]["from"]), to_s(s["timestamps"]["to"]), s["text"]) for s in d["transcription"]]


def detect_silences(audio, min_d):
    p = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "info", "-i", audio, "-af", f"silencedetect=noise=-30dB:d={min_d}",
         "-f", "null", "-"],
        capture_output=True, text=True)
    intervals, cur = [], None
    for line in p.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            cur = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+) \| silence_duration: ([\d.]+)", line)
        if m and cur is not None:
            intervals.append((cur, float(m.group(1)), float(m.group(2))))
            cur = None
    if cur is not None:  # trailing silence to EOF
        intervals.append((cur, float("inf"), float("inf")))
    return intervals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--audio-offset", type=float, default=0.0)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--min-silence", type=float, default=0.15,
                    help="detection floor: inter-word gaps are 0.15-0.25s")
    ap.add_argument("--min-silence-end", type=float, default=0.25,
                    help="a clip may only end in a real pause this long or more")
    ap.add_argument("--search-end", type=float, default=1.0,
                    help="max seconds past semantic end to accept a silence "
                         "(speech here is near-continuous; farther silences are mid-next-thought)")
    ap.add_argument("--search-start", type=float, default=3.0,
                    help="max seconds before semantic start to hunt for speech onset")
    ap.add_argument("--pad", type=float, default=0.2)
    ap.add_argument("--room-tone", type=float, default=0.5,
                    help="seconds of natural pause to keep after the last word "
                         "(landing inside room tone, not at its edge)")
    ap.add_argument("--gap-rule", action="store_true",
                    help="transcript-only end rule (no waveform): G = next-sentence "
                         "start - last-sentence end; G >= --gap-big -> end+pad; "
                         "G < --gap-big -> midpoint; G <= 0 -> small pad")
    ap.add_argument("--gap-big", type=float, default=10.0)
    ap.add_argument("--gap-big-pad", type=float, default=1.0)
    ap.add_argument("--gap-cap", type=float, default=0.6,
                    help="max extension past the last word end (midpoint capped; "
                         "longer tails are dead air)")
    ap.add_argument("--words-json", default=None,
                    help="whisper --output-json-full file: anchor the end to the last "
                         "word token instead of the (overshooting) segment end")
    a = ap.parse_args()

    segs = load_segments(a.transcript)
    s0, e0 = to_s(a.start), to_s(a.end)
    off = a.audio_offset

    # --- semantic end: cover the whole spoken segment containing `end`
    containing = [s for s in segs if s[0] < e0 < s[1]]
    seg_end = containing[0][1] if containing else e0
    sem_end = seg_end + a.pad
    # next sentence outside the candidate
    following = [s for s in segs
                 if s[0] >= seg_end - 1e-6 and not (containing and s == containing[0])]
    next_start = following[0][0] if following else None

    if a.words_json:
        # --- word anchor: whisper segment ends overshoot actual speech; use the
        # last content token (skip [_BEG_]/[_END_]/timing tokens) near the end.
        try:
            wd = json.load(open(a.words_json))["transcription"]
            toks = []
            for ws in wd:
                for tok in ws.get("tokens", []):
                    tx = tok.get("text", "")
                    if tx.startswith("[_"):
                        continue
                    toff = tok.get("offsets", {})
                    if "from" in toff and "to" in toff and toff["from"] < e0 * 1000 + 500:
                        toks.append((toff["from"] / 1000.0, toff["to"] / 1000.0))
            if toks:
                w_end = max(t for _, t in toks)
                if w_end > e0 - 5.0:  # sanity: must be near the analyst end
                    seg_end = w_end
                    how_anchor = f"word@{w_end:.2f}s"
                else:
                    how_anchor = "word-fallback(seg)"
            else:
                how_anchor = "word-fallback(seg)"
        except (OSError, KeyError, ValueError) as ex:
            how_anchor = f"word-error({ex}):fallback(seg)"
    else:
        how_anchor = "segment"

    sils = detect_silences(a.audio, a.min_silence)

    if a.gap_rule and next_start is not None:
        # --- transcript-only gap rule (waveform retired for ends)
        g = next_start - seg_end
        if g >= a.gap_big:
            crisp_end = round(seg_end + a.gap_big_pad, 2)
            how_end = f"gap-rule:big-gap({g:.1f}s)->+{a.gap_big_pad}s [{how_anchor}]"
        elif g <= 0:
            crisp_end = round(seg_end + 0.2, 2)
            how_end = f"gap-rule:overlap->+0.2s [{how_anchor}]"
        else:
            crisp_end = round(min((seg_end + next_start) / 2, seg_end + a.gap_cap), 2)
            capped = " (capped)" if g / 2 > a.gap_cap else ""
            how_end = f"gap-rule:midpoint({g:.2f}s){capped} [{how_anchor}]"
    else:
        # --- acoustic end: first silence starting near/after sem_end.
        # Land INSIDE the pause (trailing room tone), not at its edge: ending at
        # the exact stop of speech + digital silence reads as a chop. Keep up to
        # --room-tone of the pause, never running into the next onset.
        crisp_end, how_end = sem_end, "semantic+pad"
        for (ss, se, dur) in sils:
            ss_t = ss + off
            if dur >= a.min_silence_end and ss_t >= sem_end - 0.5:
                if ss_t <= sem_end + a.search_end:
                    room = min(a.room_tone, dur - 0.05)
                    if room >= 0.2:
                        crisp_end = round(ss_t + room, 2)
                        how_end = f"room-tone@{ss_t:.2f}s+{room:.2f}"
                    else:
                        crisp_end, how_end = sem_end, "semantic+pad"
                break

    # --- semantic start: if `start` falls inside a segment, the clean hook is
    # usually the NEXT segment's onset (don't drag in the previous sentence's tail)
    containing_s = [s for s in segs if s[0] < s0 < s[1]]
    sem_start = (containing_s[0][0] if containing_s else s0) - 0.05

    # --- acoustic start: nearest speech onset, preferring forward (the hook),
    # within a tight window so we never rewrite the clip's scope
    crisp_start, how_start = sem_start, "semantic"
    cands = [se + off for (ss, se, dur) in sils
             if dur >= a.min_silence and s0 - 1.0 <= se + off <= s0 + 1.5]
    if cands:
        fwd = [c for c in cands if c >= s0 - 0.1]
        pick = min(fwd) if fwd else max(cands)
        crisp_start, how_start = pick, f"onset@{pick:.2f}s"

    print(json.dumps({"start": round(crisp_start, 2), "end": round(crisp_end, 2),
                       "how_start": how_start, "how_end": how_end}))


if __name__ == "__main__":
    main()
