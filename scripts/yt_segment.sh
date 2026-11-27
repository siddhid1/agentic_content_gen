#!/usr/bin/env bash
# Segment-first yt-dlp wrapper. Refuses full download without --full + --reason.
# Usage:
#   scripts/yt_segment.sh --url URL --segments "00:01:12-00:01:48,00:05:00-00:05:30" [--audio-only] [--outdir media/raw]
#   scripts/yt_segment.sh --url URL --full --reason "need full transcript, no timestamps yet"
set -euo pipefail

URL=""; SEGMENTS=""; AUDIO_ONLY=0; FULL=0; REASON=""; OUTDIR="media/raw"

usage() {
  grep "^# " "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --url) URL="$2"; shift 2;;
    --segments) SEGMENTS="$2"; shift 2;;
    --audio-only) AUDIO_ONLY=1; shift;;
    --full) FULL=1; shift;;
    --reason) REASON="$2"; shift 2;;
    --outdir) OUTDIR="$2"; shift 2;;
    -h|--help) usage 0;;
    *) echo "unknown arg: $1" >&2; usage 1;;
  esac
done

[[ -z "$URL" ]] && { echo "ERROR: --url required" >&2; usage 1; }
if [[ -z "$SEGMENTS" && "$FULL" -eq 0 ]]; then
  echo "ERROR: segment-first policy: pass --segments \"START-END,...\" or --full --reason \"...\"" >&2
  exit 1
fi
if [[ "$FULL" -eq 1 && -z "$REASON" ]]; then
  echo "ERROR: --full requires --reason \"...\" (logged, full video only when necessary)" >&2
  exit 1
fi
if [[ -n "$SEGMENTS" && "$FULL" -eq 1 ]]; then
  echo "ERROR: pass either --segments or --full, not both" >&2
  exit 1
fi

mkdir -p "$OUTDIR"
CMD=(yt-dlp --no-overwrites --write-info-json)

if [[ "$AUDIO_ONLY" -eq 1 ]]; then
  CMD+=(-f "ba/b" --extract-audio --audio-format wav --audio-quality 0)
else
  CMD+=(-f "bv*+ba/b" --merge-output-format mp4 --force-keyframes-at-cuts)
fi

if [[ -n "$SEGMENTS" ]]; then
  IFS=',' read -ra SEGS <<< "$SEGMENTS"
  for s in "${SEGS[@]}"; do
    s="$(echo "$s" | xargs)"  # trim
    CMD+=(--download-sections "*${s}")
  done
  CMD+=(-o "${OUTDIR}/%(id)s/%(id)s_%(section_start)s-%(section_end)s.%(ext)s")
else
  echo "FULL DOWNLOAD — reason: $REASON"
  CMD+=(-o "${OUTDIR}/%(id)s/%(id)s.%(ext)s")
fi
CMD+=("$URL")

echo "+ ${CMD[*]}"
time "${CMD[@]}"
echo "--- subtitles (best-effort, never fatal) ---"
yt-dlp --skip-download --write-subs --write-auto-subs --sub-langs "en-orig.*" \
  --no-overwrites -o "${OUTDIR}/%(id)s/%(id)s.%(ext)s" "$URL" \
  || echo "WARNING: subs fetch failed (often HTTP 429) — continuing without them"
echo "--- outputs ---"
VID="$(yt-dlp --skip-download --print "%(id)s" "$URL" 2>/dev/null | head -n1 || true)"
if [[ -n "$VID" && -d "${OUTDIR}/${VID}" ]]; then
  du -h "${OUTDIR}/${VID}" | tail -n 5
  ls -la "${OUTDIR}/${VID}"
fi
