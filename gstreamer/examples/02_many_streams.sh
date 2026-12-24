#!/bin/bash
# Multi-stream batched hand pose estimation into a grid RTSP stream (builds on basics/08_mosaic.sh).
# Pipeline: N looping H.264 sources -> hardware decoders (NV12) -> shared pandorahand3dpreproc -> queue -> pandorahand3dinfer -> queue -> pandorahand3dpost -> pandoraoverlay -> composer -> hardware encode -> RTSP.
# Usage:
#   source gstreamer/setup_env.sh
#   N=8 MODEL=models PRECISION=w8a16 INTERVAL=0 gstreamer/examples/02_many_streams.sh
#   N=8 DETECT="1 3 5 7" gstreamer/examples/02_many_streams.sh
# You should see: "Serving 8 streams at rtsp://<board-ip>:8554/hand3d" with synchronized 21-keypoint overlays.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/gstreamer/basics/profile.sh"

ulimit -n 65536 2>/dev/null || true

N="${N:-8}"
if ! [[ "$N" =~ ^[0-9]+$ ]] || [ "$N" -lt 1 ] || [ "$N" -gt 16 ]; then
  echo "ERROR: N must be an integer between 1 and 16 (got: $N)" >&2
  exit 1
fi

VIDEO="${VIDEO:-$ROOT/samples/videos/hand_demo.mp4}"
MODEL="${MODEL:-$ROOT/models}"
PRECISION="${PRECISION:-w8a16}"
BACKEND="${BACKEND:-auto}"
INTERVAL="${INTERVAL:-0}"
DETECT="${DETECT:-}"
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

W="${W:-1920}"
H="${H:-1080}"
if [ "$N" -le 4 ]; then
  COLS=2; ROWS=2
elif [ "$N" -le 9 ]; then
  COLS=3; ROWS=3
else
  COLS=4; ROWS=4
fi
TILE_W=$((W / COLS))
TILE_H=$((H / ROWS))

is_detected() {
  local idx="$1"
  if [ -z "$DETECT" ]; then
    return 0
  fi
  local tok
  for tok in $DETECT; do
    if [ "$tok" = "$idx" ]; then
      return 0
    fi
  done
  return 1
}

USE_ONE_BASED=0
if [ -n "$DETECT" ]; then
  HAS_ZERO=0
  HAS_N=0
  for tok in $DETECT; do
    [ "$tok" = "0" ] && HAS_ZERO=1
    [ "$tok" = "$N" ] && HAS_N=1
  done
  if [ "$HAS_ZERO" -eq 0 ] && [ "$HAS_N" -eq 1 ]; then
    USE_ONE_BASED=1
  fi
fi

SRC_BRANCHES=""
OUT_BRANCHES=""
COMP_PROPS=""
DET_COUNT=0
for ((i=0; i<N; i++)); do
  ROW=$((i / COLS))
  COL=$((i % COLS))
  X=$((COL * TILE_W))
  Y=$((ROW * TILE_H))
  CHECK_IDX="$i"
  if [ "$USE_ONE_BASED" -eq 1 ]; then
    CHECK_IDX=$((i + 1))
  fi
  if is_detected "$CHECK_IDX"; then
    SRC_BRANCHES+=" $SRC_ELEMENT ! $H264_DEC ! $HW_CAPS ! pre.sink_${DET_COUNT}"
    OUT_BRANCHES+=" post.src_${DET_COUNT} ! $QUEUE ! pandoraoverlay ! comp.sink_${i}"
    DET_COUNT=$((DET_COUNT + 1))
  else
    SRC_BRANCHES+=" $SRC_ELEMENT ! $H264_DEC ! $HW_CAPS ! $QUEUE ! comp.sink_${i}"
  fi
  COMP_PROPS+=" $(composer_pad_opts "$i" "$X" "$Y" "$TILE_W" "$TILE_H")"
done

if [ "$BOARD_STACK" = "qti" ]; then
  COMP_OUT_CAPS="$HW_CAPS,width=$W,height=$H"
else
  COMP_OUT_CAPS="video/x-raw,format=NV12,width=$W,height=$H,framerate=30/1,colorimetry=bt601"
fi

IP=$(hostname -I | awk '{print $1}')
echo "Serving ${N} streams (${DET_COUNT} analyzed, ${COLS}x${ROWS} grid) at rtsp://${IP:-<board-ip>}:${PORT}${MOUNT}"

if [ "$DET_COUNT" -gt 0 ]; then
  AI_CHAIN="pandorahand3dpreproc name=pre backend=$BACKEND max-batch=$DET_COUNT interval=$INTERVAL ! $QUEUE ! \
  pandorahand3dinfer model=\"$MODEL\" precision=$PRECISION ! $QUEUE ! \
  pandorahand3dpost name=post attach-meta=true"
else
  AI_CHAIN=""
fi

PIPELINE="( \
  $AI_CHAIN \
  $SRC_BRANCHES \
  $OUT_BRANCHES \
  $COMPOSER $COMPOSER_OPTS name=comp $COMP_PROPS ! $COMP_OUT_CAPS ! \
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
