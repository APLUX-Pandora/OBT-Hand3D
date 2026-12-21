#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

PORT="${PORT:-7860}"
MODEL="${MODEL:-$ROOT_DIR/models}"
PRECISION="${PRECISION:-w8a16}"
POSE_MODEL="${POSE_MODEL:-$ROOT_DIR/models/yolov8s_pose}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --port) PORT="$2"; shift 2 ;;
        --model) MODEL="$2"; shift 2 ;;
        --precision) PRECISION="$2"; shift 2 ;;
        --pose-model) POSE_MODEL="$2"; shift 2 ;;
        *) echo "Unknown argument: $1" >&2; exit 1 ;;
    esac
done

PYTHON="python3"
if [ -x "$ROOT_DIR/.venv/bin/python" ]; then
    PYTHON="$ROOT_DIR/.venv/bin/python"
fi

export PHAND3D_MODEL_DIR="$MODEL"
export PHAND3D_PRECISION="$PRECISION"
export PHAND3D_POSE_MODEL_DIR="$POSE_MODEL"
export PHAND3D_DEMO_ROOT="$ROOT_DIR"

exec "$PYTHON" -m uvicorn server:app --app-dir "$SCRIPT_DIR" --host 0.0.0.0 --port "$PORT"
