#!/bin/bash
# Single-stream 2D+3D hand pose estimation over RTSP (builds on basics/05_rtsp_serve.sh).
# Pipeline: looping H.264 source -> hardware decode (NV12) -> pandorahand3dpreproc -> queue -> pandorahand3dinfer -> queue -> pandorahand3dpost -> pandoraoverlay -> hardware encode -> RTSP.
# Usage:
#   source gstreamer/setup_env.sh
#   MODEL=models PRECISION=w8a16 gstreamer/examples/01_quick_start.sh
# You should see: "Serving rtsp://<board-ip>:8554/hand3d" and 21-keypoint hand skeletons in VLC/ffplay.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/gstreamer/basics/profile.sh"

VIDEO="${VIDEO:-$ROOT/samples/videos/hand_demo.mp4}"
MODEL="${MODEL:-$ROOT/models}"
PRECISION="${PRECISION:-w8a16}"
BACKEND="${BACKEND:-auto}"
INTERVAL="${INTERVAL:-0}"
SIDE="${SIDE:-0}"
PORT="${PORT:-8554}"
MOUNT="${MOUNT:-/hand3d}"

[ -f "$VIDEO" ] || { echo "ERROR: video not found: $VIDEO" >&2; exit 1; }
[ -d "$MODEL" ] || { echo "ERROR: model directory not found: $MODEL" >&2; exit 1; }

LOOP_H264=""
CHILD_PID=""
cleanup() {
  if [ -n "$CHILD_PID" ]; then
    kill "$CHILD_PID" 2>/dev/null || true
    wait "$CHILD_PID" 2>/dev/null || true
  fi
  if [ -n "$LOOP_H264" ]; then
    rm -f "$LOOP_H264"
  fi
}
trap cleanup EXIT INT TERM

FPS="25/1"
if command -v ffprobe >/dev/null 2>&1; then
  DETECTED_FPS=$(ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of default=nw=1:nk=1 "$VIDEO" 2>/dev/null || true)
  if [[ "$DETECTED_FPS" =~ ^[0-9]+/[0-9]+$ ]] && [ "${DETECTED_FPS#*/}" != "0" ]; then
    FPS="$DETECTED_FPS"
  fi
fi

SRC_ELEMENT=""
case "$VIDEO" in
  *.h264|*.264)
    SRC_ELEMENT="multifilesrc location=\"$VIDEO\" loop=true caps=\"video/x-h264,stream-format=byte-stream,framerate=$FPS\" ! h264parse"
    ;;
  *)
    LOOP_H264="$(mktemp /tmp/pandora_hand3d_loop_XXXXXX.h264)"
    if gst-launch-1.0 -q filesrc location="$VIDEO" ! qtdemux ! h264parse ! "video/x-h264,stream-format=byte-stream,alignment=au" ! filesink location="$LOOP_H264" >/dev/null 2>&1 && [ -s "$LOOP_H264" ]; then
      SRC_ELEMENT="multifilesrc location=\"$LOOP_H264\" loop=true caps=\"video/x-h264,stream-format=byte-stream,framerate=$FPS\" ! h264parse"
    else
      rm -f "$LOOP_H264"
      LOOP_H264=""
      SRC_ELEMENT="filesrc location=\"$VIDEO\" ! qtdemux ! h264parse"
    fi
    ;;
esac

IP=$(hostname -I | awk '{print $1}')
echo "Serving rtsp://${IP:-<board-ip>}:${PORT}${MOUNT}"

PIPELINE="( $SRC_ELEMENT ! $H264_DEC ! $HW_CAPS ! \
  pandorahand3dpreproc backend=$BACKEND interval=$INTERVAL side=$SIDE ! queue ! \
  pandorahand3dinfer model=\"$MODEL\" precision=$PRECISION ! queue ! \
  pandorahand3dpost attach-meta=true ! pandoraoverlay ! \
  $H264_ENC $(h264_enc_opts 4000000) ! h264parse config-interval=1 ! rtph264pay name=pay0 pt=96 )"

if command -v gst-rtsp-server >/dev/null 2>&1; then
  gst-rtsp-server -a 0.0.0.0 -p "$PORT" -m "$MOUNT" "$PIPELINE" &
  CHILD_PID=$!
  wait "$CHILD_PID"
  exit $?
fi

/usr/bin/python3 - "$PORT" "$MOUNT" "$PIPELINE" <<'PY' &
import signal, sys, gi
gi.require_version("Gst", "1.0")
gi.require_version("GstRtspServer", "1.0")
from gi.repository import GLib, Gst, GstRtspServer

Gst.init(None)
port, mount, launch = sys.argv[1], sys.argv[2], sys.argv[3]
server = GstRtspServer.RTSPServer()
server.set_address("0.0.0.0")
server.set_service(port)
factory = GstRtspServer.RTSPMediaFactory()
factory.set_launch(launch)
factory.set_shared(True)
server.get_mount_points().add_factory(mount, factory)
server.attach(None)
loop = GLib.MainLoop()
signal.signal(signal.SIGINT, lambda *_: loop.quit())
signal.signal(signal.SIGTERM, lambda *_: loop.quit())
loop.run()
PY
CHILD_PID=$!
wait "$CHILD_PID"
