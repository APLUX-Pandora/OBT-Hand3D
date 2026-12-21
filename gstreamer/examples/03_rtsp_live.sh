#!/bin/bash
# Live RTSP camera/stream analysis with leaky queue (builds on basics/06_rtsp_pull.sh).
# Pipeline: rtspsrc -> rtph264depay -> h264parse -> hardware decode (NV12) -> queue(leaky=downstream) -> pandorahand3dpreproc -> queue -> pandorahand3dinfer -> queue -> pandorahand3dpost -> pandoraoverlay -> fakesink.
# Usage:
#   source gstreamer/setup_env.sh
#   RTSP_URL=rtsp://<camera-ip>:8554/stream MODEL=models PRECISION=w8a16 gstreamer/examples/03_rtsp_live.sh
# You should see: real-time pandora-hand3d bus messages printed as frames arrive without backpressure.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/gstreamer/basics/profile.sh"

RTSP_URL="${RTSP_URL:-}"
MODEL="${MODEL:-$ROOT/models}"
PRECISION="${PRECISION:-w8a16}"
BACKEND="${BACKEND:-auto}"
INTERVAL="${INTERVAL:-0}"

if [ -z "$RTSP_URL" ]; then
    echo "Usage: RTSP_URL=rtsp://<ip>:8554/stream $0" >&2
    exit 1
fi
[ -d "$MODEL" ] || { echo "ERROR: model directory not found: $MODEL" >&2; exit 1; }

exec gst-launch-1.0 -m \
  rtspsrc location="$RTSP_URL" latency=100 protocols=tcp ! rtph264depay ! h264parse ! $H264_DEC ! $HW_CAPS ! \
  queue max-size-buffers=1 leaky=downstream ! \
  pandorahand3dpreproc backend="$BACKEND" interval="$INTERVAL" ! queue ! \
  pandorahand3dinfer model="$MODEL" precision="$PRECISION" ! queue ! \
  pandorahand3dpost attach-meta=true post-messages=true ! pandoraoverlay ! fakesink sync=false
