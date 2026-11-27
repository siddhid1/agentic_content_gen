#!/usr/bin/env python3
"""Snap clip boundaries to waveform silences (semantic + acoustic).

Given a transcript and semantic start/end times, extends the end through the
spoken segment, then lands inside the next real pause (trailing room tone);
pulls the start forward to the hook's speech onset. Outputs JSON {start, end}.

Usage:
  snap_bounds.py --audio <wav/mp4> --audio-offset <s> --transcript transcript.json \\
      --start 00:04:16 --end 00:04:40 [--min-silence 0.3]
--audio-offset: where <audio> starts relative to transcript time (for padded slices).
"""
import argparse
import json
import re
import subprocess
import sys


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
    starts, intervals, cur = [], [], None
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
    ap.add_argument("--room-tone", type=float, default=0.5,
                    help="seconds of natural pause to keep after the last word "
                         "(landing inside room tone, not at its edge)")
    ap.add_argument("--search-end", type=float, default=1.0,
                    help="max seconds past semantic end to accept a silence "
                         "(speech here is near-continuous; farther silences are mid-next-thought)")
    ap.add_argument("--search-start", type=float, default=3.0,
                    help="max seconds before semantic start to hunt for speech onset")
    ap.add_argument("--pad", type=float, default=0.2)
    a = ap.parse_args()

    segs = load_segments(a.transcript)
    s0, e0 = to_s(a.start), to_s(a.end)
    off = a.audio_offset

    # --- semantic end: cover the whole spoken segment containing `end`
    containing = [s for s in segs if s[0] < e0 < s[1]]
    sem_end = (containing[0][1] if containing else e0) + a.pad

    # --- acoustic end: first silence starting near/after sem_end.
    # Land INSIDE the pause (trailing room tone), not at its edge: ending at
    # the exact stop of speech + digital silence reads as a chop. Keep up to
    # --room-tone of the pause, never running into the next onset.
    sils = detect_silences(a.audio, a.min_silence)
    crisp_end, how_end = sem_end, "semantic+pad"
    for (ss, se, dur) in sils:
        ss_t, se_t = ss + off, se + off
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
