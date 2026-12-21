#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

# shellcheck source=/dev/null
source "$ROOT_DIR/gstreamer/setup_env.sh"

PORT="${PORT:-7861}"
RTSP_PORT="${RTSP_PORT:-8554}"
MODEL="${MODEL:-$ROOT_DIR/models}"
PRECISION="${PRECISION:-w8a16}"
VIDEO="${VIDEO:-$ROOT_DIR/samples/videos/hand_demo.mp4}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --rtsp-port) RTSP_PORT="$2"; shift 2 ;;
        --model) MODEL="$2"; shift 2 ;;
        --precision) PRECISION="$2"; shift 2 ;;
        --video) VIDEO="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 1 ;;
    esac
done

exec /usr/bin/python3 "$SCRIPT_DIR/server.py" \
    --port "$PORT" \
    --rtsp-port "$RTSP_PORT" \
    --model "$MODEL" \
    --precision "$PRECISION" \
    --video "$VIDEO"
