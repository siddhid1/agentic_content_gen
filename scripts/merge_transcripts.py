#!/usr/bin/env python3
"""Merge per-chunk whisper-cli transcripts into single transcript.{txt,srt,vtt,json}.

Usage:
  merge_transcripts.py --chunks chunks_dir --prefix chunk --count N --out transcript_base --starts 0,900000,...

Each chunk i has files <prefix>-<i:03d>.{txt,srt,vtt,json} and starts at starts[i] ms.
Timestamps are shifted by the chunk start; srt/vtt blocks are renumbered.
"""
import argparse
import json
import re
import sys

SRT_TS = re.compile(r"(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})")


def parse_ms(ts: str) -> int:
    ts = ts.replace(",", ":").replace(".", ":")
    h, m, s, ms = ts.split(":")
    return (int(h) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms)


def fmt_ms(ms: int, sep: str) -> str:
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def shift_line(line: str, delta: int, sep: str) -> str:
    def rep(m):
        return f"{fmt_ms(parse_ms(m.group(1)) + delta, sep)} --> {fmt_ms(parse_ms(m.group(2)) + delta, sep)}"

    return SRT_TS.sub(rep, line)


def merge_text(files, out, starts):
    with open(out, "w") as fo:
        for i, f in enumerate(files):
            fo.write(f"\n### chunk {i} (starts {starts[i] // 60000}m{(starts[i] // 1000) % 60:02d}s)\n")
            with open(f) as fi:
                fo.write(fi.read())
                if not fi.readable():
                    pass
            fo.write("\n")


def merge_srt(files, out, starts):
    n = 0
    with open(out, "w") as fo:
        for i, f in enumerate(files):
            with open(f) as fi:
                content = fi.read().strip()
            if not content:
                continue
            for block in content.split("\n\n"):
                lines = block.strip().split("\n")
                if len(lines) < 2:
                    continue
                # drop old index (first line if numeric), shift first timestamp line
                rest = lines[1:] if lines[0].strip().isdigit() else lines
                rest[0] = shift_line(rest[0], starts[i], ",")
                n += 1
                fo.write(f"{n}\n" + "\n".join(rest) + "\n\n")


def merge_vtt(files, out, starts):
    with open(out, "w") as fo:
        fo.write("WEBVTT\n\n")
        for i, f in enumerate(files):
            with open(f) as fi:
                content = fi.read()
            # strip header
            content = re.sub(r"^WEBVTT[^\n]*\n", "", content).strip()
            if not content:
                continue
            for block in content.split("\n\n"):
                lines = block.strip().split("\n")
                if not lines:
                    continue
                # find timestamp line (may follow NOTE/cue id lines)
                for j, ln in enumerate(lines):
                    if SRT_TS.search(ln):
                        lines[j] = shift_line(ln, starts[i], ".")
                        break
                fo.write("\n".join(lines) + "\n\n")


def merge_json(files, out, starts):
    merged = None
    all_segs = []
    for i, f in enumerate(files):
        with open(f) as fi:
            d = json.load(fi)
        segs = d.get("transcription", [])
        for s in segs:
            s = dict(s)
            off = s.get("offsets")
            if isinstance(off, dict) and "from" in off:
                s["offsets"] = {"from": off["from"] + starts[i], "to": off["to"] + starts[i]}
            ts = s.get("timestamps")
            if isinstance(ts, dict) and "from" in ts:
                s["timestamps"] = {
                    "from": fmt_ms(parse_ms(ts["from"]) + starts[i], ","),
                    "to": fmt_ms(parse_ms(ts["to"]) + starts[i], ","),
                }
            all_segs.append(s)
        if merged is None:
            merged = {k: v for k, v in d.items() if k != "transcription"}
    merged = merged or {}
    merged["transcription"] = all_segs
    with open(out, "w") as fo:
        json.dump(merged, fo, indent=2, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--prefix", default="chunk")
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--out", required=True, help="output base path without extension")
    ap.add_argument("--starts", required=True, help="comma-separated chunk start offsets in ms")
    a = ap.parse_args()
    starts = [int(x) for x in a.starts.split(",")]
    assert len(starts) == a.count, "starts count must match --count"
    files = lambda ext: [f"{a.chunks}/{a.prefix}-{i:03d}.{ext}" for i in range(a.count)]
    for ext in ("txt", "srt", "vtt", "json"):
        for f in files(ext):
            try:
                open(f).close()
            except OSError:
                print(f"missing chunk file: {f}", file=sys.stderr)
                sys.exit(1)
    merge_text(files("txt"), a.out + ".txt", starts)
    merge_srt(files("srt"), a.out + ".srt", starts)
    merge_vtt(files("vtt"), a.out + ".vtt", starts)
    merge_json(files("json"), a.out + ".json", starts)
    print(f"merged {a.count} chunks -> {a.out}.{{txt,srt,vtt,json}}")


if __name__ == "__main__":
    main()
