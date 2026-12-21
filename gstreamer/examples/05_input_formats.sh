#!/bin/bash
# Compare NV12 DMA-BUF/GBM EGL (Pandora::VisionEgl), NV12 CPU NEON, and RGB input paths.
# Builds on basics/03_decode_file.sh with the 3-element chain (preproc -> infer -> post).
# Usage:
#   source gstreamer/setup_env.sh
#   FORMAT=all MODEL=models PRECISION=w8a16 gstreamer/examples/05_input_formats.sh
# FORMAT: egl | cpu | rgb | all (default: all)
# You should see: wall-clock timing for each path; NV12 EGL avoids CPU color conversion.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/gstreamer/basics/profile.sh"

VIDEO="${VIDEO:-$ROOT/samples/videos/hand_demo.mp4}"
MODEL="${MODEL:-$ROOT/models}"
PRECISION="${PRECISION:-w8a16}"
FORMAT="${FORMAT:-all}"

[ -f "$VIDEO" ] || { echo "ERROR: video not found: $VIDEO" >&2; exit 1; }
[ -d "$MODEL" ] || { echo "ERROR: model directory not found: $MODEL" >&2; exit 1; }

run_mode() {
    local mode="$1"
    local t0 t1 elapsed
    echo "=== Running input format mode: $mode ==="
    t0=$(date +%s%3N)
    case "$mode" in
        egl)
            gst-launch-1.0 -q \
              filesrc location="$VIDEO" ! qtdemux ! h264parse ! $H264_DEC ! $HW_CAPS ! \
              pandorahand3dpreproc backend=egl ! queue ! \
              pandorahand3dinfer model="$MODEL" precision="$PRECISION" ! queue ! \
              pandorahand3dpost attach-meta=true ! fakesink sync=false
            ;;
        cpu)
            gst-launch-1.0 -q \
              filesrc location="$VIDEO" ! qtdemux ! h264parse ! $H264_DEC ! video/x-raw,format=NV12 ! \
              pandorahand3dpreproc backend=cpu ! queue ! \
              pandorahand3dinfer model="$MODEL" precision="$PRECISION" ! queue ! \
              pandorahand3dpost attach-meta=true ! fakesink sync=false
            ;;
        rgb)
            gst-launch-1.0 -q \
              filesrc location="$VIDEO" ! qtdemux ! h264parse ! $H264_DEC ! video/x-raw,format=NV12 ! \
              videoconvert ! video/x-raw,format=RGB ! \
              pandorahand3dpreproc backend=cpu ! queue ! \
              pandorahand3dinfer model="$MODEL" precision="$PRECISION" ! queue ! \
              pandorahand3dpost attach-meta=true ! fakesink sync=false
            ;;
        *)
            echo "Unknown FORMAT=$mode (use egl|cpu|rgb|all)" >&2
            exit 1
            ;;
    esac
    t1=$(date +%s%3N)
    elapsed=$((t1 - t0))
    echo "Mode $mode completed in ${elapsed} ms"
}

if [ "$FORMAT" = "all" ]; then
    run_mode egl
    run_mode cpu
    run_mode rgb
else
    run_mode "$FORMAT"
fi
