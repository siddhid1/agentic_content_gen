#!/usr/bin/env bash
# Normalize audio to 16kHz mono + transcribe with whisper-cli (whisper-cpp).
# Progress streams to stdout and is saved to <outdir>/transcribe.log (tail -f it).
# Usage:
#   scripts/whisper_transcribe.sh --input media/raw/<id>/<file> --outdir media/work/<job> [--model models/ggml-base.en.bin] [--lang en] [--translate] [--threads N]
#   [--chunk-minutes 15] [--single-threshold-minutes 30]
# Long inputs are auto-split into --chunk-minutes pieces (memory-safe) and merged.
# Progress streams to stdout and is saved to <outdir>/transcribe.log (tail -f it).
set -euo pipefail

INPUT=""; OUTDIR=""; MODEL="models/ggml-base.en.bin"; LANG="en"; TRANSLATE=0; THREADS="$(nproc 2>/dev/null || echo 4)"
CHUNK_MIN=15; THRESH_MIN=30

usage() { grep "^# " "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --input) INPUT="$2"; shift 2;;
    --outdir) OUTDIR="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    --lang) LANG="$2"; shift 2;;
    --translate) TRANSLATE=1; shift;;
    --threads) THREADS="$2"; shift 2;;
    --chunk-minutes) CHUNK_MIN="$2"; shift 2;;
    --single-threshold-minutes) THRESH_MIN="$2"; shift 2;;
    -h|--help) usage 0;;
    *) echo "unknown arg: $1" >&2; usage 1;;
  esac
done

[[ -z "$INPUT" ]] && { echo "ERROR: --input required" >&2; usage 1; }
[[ -z "$OUTDIR" ]] && { echo "ERROR: --outdir required" >&2; usage 1; }
[[ -f "$INPUT" ]] || { echo "ERROR: input not found: $INPUT" >&2; exit 1; }
if [[ ! -f "$MODEL" ]]; then
  echo "ERROR: model not found: $MODEL" >&2
  echo "Download one first, e.g.:" >&2
  echo "  mkdir -p models && curl -L -o models/ggml-base.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin" >&2
  echo "  (tiny.en ~75MB for drafts, base.en ~145MB default)" >&2
  exit 1
fi
command -v whisper-cli >/dev/null || { echo "ERROR: whisper-cli not on PATH" >&2; exit 1; }

mkdir -p "$OUTDIR"
WAV="$OUTDIR/audio16k.wav"
echo "+ ffmpeg -n -i \"$INPUT\" -ar 16000 -ac 1 -c:a pcm_s16le \"$WAV\""
ffmpeg -n -i "$INPUT" -ar 16000 -ac 1 -c:a pcm_s16le "$WAV" 2>&1 | tail -n 3 || true
# -n (never overwrite) per repo rule. Source in media/raw/ is never modified.
# Delete the derived work file to re-run.

transcribe_one() {
  # $1 = wav path, $2 = output base (no ext), $3 = log file (append)
  local WAV1="$1" BASE="$2" LOG1="$3"
  local ARGS=(-m "$MODEL" -f "$WAV1" -l "$LANG" -t "$THREADS" -pp
    --output-txt --output-srt --output-vtt --output-json
    --output-file "$BASE")
  [[ "$TRANSLATE" -eq 1 ]] && ARGS+=(--translate)
  echo "+ whisper-cli ${ARGS[*]}"
  time whisper-cli "${ARGS[@]}" 2>&1 | tee -a "$LOG1" | tail -n 3
}

LOG="$OUTDIR/transcribe.log"
: > "$LOG"  # fresh log per run
DUR="$(ffprobe -v error -show_entries format=duration -of default=nw=1:nk=1 "$WAV" 2>/dev/null || echo 0)"
DUR_INT="${DUR%.*}"
THRESH_S=$((THRESH_MIN * 60)); CHUNK_S=$((CHUNK_MIN * 60))
if [[ "$DUR_INT" -gt "$THRESH_S" ]]; then
  echo "Long input (${DUR_INT}s > ${THRESH_S}s): splitting into ${CHUNK_MIN}min chunks."
  CHDIR="$OUTDIR/chunks"; mkdir -p "$CHDIR"
  # ceil(duration / chunk)
  N=$(( (DUR_INT + CHUNK_S - 1) / CHUNK_S ))
  STARTS=()
  for (( i=0; i<N; i++ )); do
    S=$((i * CHUNK_S)); LEN=$CHUNK_S
    [[ $((S + LEN)) -gt "$DUR_INT" ]] && LEN=$((DUR_INT - S))
    C="$(printf "%s/chunk-%03d.wav" "$CHDIR" "$i")"
    echo "+ chunk $((i+1))/$N: ${S}s + ${LEN}s -> $C"
    ffmpeg -v error -y -ss "$S" -t "$LEN" -i "$WAV" -c:a pcm_s16le "$C"
    STARTS+=($((S * 1000)))
    transcribe_one "$C" "$(printf "%s/chunk-%03d" "$CHDIR" "$i")" "$LOG"
  done
  echo "+ merging $N chunks -> $OUTDIR/transcript.{txt,srt,vtt,json}"
  python3 scripts/merge_transcripts.py --chunks "$CHDIR" --prefix chunk \
    --count "$N" --out "$OUTDIR/transcript" --starts "$(IFS=,; echo "${STARTS[*]}")" 2>&1 | tee -a "$LOG"
else
  echo "+ whisper-cli single pass (progress: tail -f $LOG)"
  transcribe_one "$WAV" "$OUTDIR/transcript" "$LOG"
fi
echo "--- outputs ---"
ls -la "$OUTDIR"/transcript.* "$WAV"
