#!/usr/bin/env python3
"""Snap clip boundaries: transcript-only gap rule for ends, onset snap for starts.

End rule (pure gap method, no waveform, no fades assumed downstream):
  E = end of last sentence of the candidate, S = start of next sentence,
  G = S - E.
  G >= --gap-big  -> end at E + --gap-big-pad (don't wander into excluded material)
  G <  --gap-big  -> end at midpoint(E, S), capped at E + --gap-cap
  G <= 0          -> end at E + 0.2 (overlapping whisper segments)
Starts snap forward to the hook's speech onset (nearest silence-end within
+1.5s of analyst start). Outputs JSON {start, end} in seconds.

Usage:
  snap_bounds.py --audio <wav/mp4> --audio-offset <s> --transcript transcript.json \\
      --start 00:04:16 --end 00:04:40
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
    # starts only: find speech onsets near the analyst start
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
    return intervals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--audio-offset", type=float, default=0.0)
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--min-silence", type=float, default=0.15,
                    help="detection floor for start onsets")
    ap.add_argument("--gap-big", type=float, default=10.0)
    ap.add_argument("--gap-big-pad", type=float, default=1.0)
    ap.add_argument("--gap-cap", type=float, default=0.6,
                    help="max extension past the last sentence end (bounds dead air)")
    a = ap.parse_args()

    segs = load_segments(a.transcript)
    s0, e0 = to_s(a.start), to_s(a.end)
    off = a.audio_offset

    # --- end: pure gap rule on sentence boundaries
    containing = [s for s in segs if s[0] < e0 < s[1]]
    seg_end = containing[0][1] if containing else e0
    following = [s for s in segs if s[0] >= seg_end - 1e-6]
    following = [s for s in following if not (containing and abs(s[0] - containing[0][0]) < 1e-9 and abs(s[1] - containing[0][1]) < 1e-9)]
    next_start = following[0][0] if following else None
    if next_start is None:
        crisp_end, how_end = seg_end + a.gap_big_pad, "gap-rule:no-following->+pad"
    else:
        g = next_start - seg_end
        if g >= a.gap_big:
            crisp_end = round(seg_end + a.gap_big_pad, 2)
            how_end = f"gap-rule:big-gap({g:.1f}s)->+{a.gap_big_pad}s"
        elif g <= 0:
            crisp_end = round(seg_end + 0.2, 2)
            how_end = "gap-rule:overlap->+0.2s"
        else:
            crisp_end = round(min((seg_end + next_start) / 2, seg_end + a.gap_cap), 2)
            capped = " (capped)" if g / 2 > a.gap_cap else ""
            how_end = f"gap-rule:midpoint({g:.2f}s){capped}"
    crisp_end = round(crisp_end, 2)

    # --- start: nearest speech onset at/after the analyst start (+1.5s window)
    sils = detect_silences(a.audio, a.min_silence)
    containing_s = [s for s in segs if s[0] < s0 < s[1]]
    sem_start = (containing_s[0][0] if containing_s else s0) - 0.05
    crisp_start, how_start = sem_start, "semantic"
    cands = [se + off for (ss, se, dur) in sils
             if dur >= a.min_silence and s0 - 1.0 <= se + off <= s0 + 1.5]
    if cands:
        fwd = [c for c in cands if c >= s0 - 0.1]
        pick = min(fwd) if fwd else max(cands)
        crisp_start, how_start = pick, f"onset@{pick:.2f}s"

    print(json.dumps({"start": round(crisp_start, 2), "end": crisp_end,
                       "how_start": how_start, "how_end": how_end}))


if __name__ == "__main__":
    main()
