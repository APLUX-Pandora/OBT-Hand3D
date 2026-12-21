#!/bin/bash
# Chained upstream YOLOv8s-Pose (w8a8) -> OBT-Hand3D (w8a16) 2D+3D hand skeleton pipeline over RTSP.
# Pipeline: filesrc -> hardware decode (NV12) -> pandorayolov8pose (yolov8s_pose w8a8) ->
#   pandorahand3dpreproc -> queue -> pandorahand3dinfer -> queue -> pandorahand3dpost ->
#   pandoraoverlay -> hardware encode -> RTSP.
# Usage:
#   source gstreamer/setup_env.sh
#   POSE_MODEL=models/yolov8s_pose MODEL=models gstreamer/examples/06_yolov8_pose_combo.sh
# Requires the independent YOLOv8-Pose GStreamer plugin (pandorayolov8pose) on GST_PLUGIN_PATH
# and the yolov8s_pose (w8a8) model downloaded from APLUX-Pandora/YOLOv8-Pose.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/gstreamer/basics/profile.sh"

VIDEO="${VIDEO:-$ROOT/samples/videos/hand_demo.mp4}"
MODEL="${MODEL:-$ROOT/models}"
PRECISION="${PRECISION:-w8a16}"
POSE_MODEL="${POSE_MODEL:-$ROOT/models/yolov8s_pose}"
POSE_PRECISION="${POSE_PRECISION:-w8a8}"
BACKEND="${BACKEND:-auto}"
INTERVAL="${INTERVAL:-0}"
PORT="${PORT:-8554}"
MOUNT="${MOUNT:-/hand3d}"

[ -f "$VIDEO" ] || { echo "ERROR: video not found: $VIDEO" >&2; exit 1; }
[ -d "$MODEL" ] || { echo "ERROR: OBT-Hand3D model directory not found: $MODEL" >&2; exit 1; }

if ! gst-inspect-1.0 pandorayolov8pose >/dev/null 2>&1; then
  cat >&2 <<'EOF'
ERROR: Upstream GStreamer element 'pandorayolov8pose' was not found on GST_PLUGIN_PATH.
To run the chained YOLOv8s-Pose + OBT-Hand3D pipeline:
  1. Clone https://github.com/APLUX-Pandora/YOLOv8-Pose and add its gstreamer/plugins directory to GST_PLUGIN_PATH.
  2. Download yolov8s_pose (w8a8) from https://huggingface.co/APLUX-Pandora/YOLOv8-Pose into models/yolov8s_pose.
  3. Re-run this script with POSE_MODEL=models/yolov8s_pose.
EOF
  exit 1
fi

if [ ! -d "$POSE_MODEL" ]; then
  cat >&2 <<EOF
ERROR: Upstream YOLOv8s-Pose model directory not found: $POSE_MODEL
Download yolov8s_pose (w8a8) from APLUX-Pandora/YOLOv8-Pose, for example:
  hf download APLUX-Pandora/YOLOv8-Pose --local-dir models/yolov8s_pose --include "models.json" --include "targets/<soc>_qnn248/*"
EOF
  exit 1
fi

IP=$(hostname -I | awk '{print $1}')
echo "Serving chained YOLOv8s-Pose (w8a8) + OBT-Hand3D (w8a16) at rtsp://${IP:-<board-ip>}:${PORT}${MOUNT}"

PIPELINE="( filesrc location=\"$VIDEO\" ! qtdemux ! h264parse ! $H264_DEC ! $HW_CAPS ! \
  queue ! pandorayolov8pose model=\"$POSE_MODEL\" precision=$POSE_PRECISION ! $QUEUE ! \
  pandorahand3dpreproc backend=$BACKEND interval=$INTERVAL ! $QUEUE ! \
  pandorahand3dinfer model=\"$MODEL\" precision=$PRECISION ! $QUEUE ! \
  pandorahand3dpost attach-meta=true ! pandoraoverlay ! \
  $H264_ENC $(h264_enc_opts 4000000) ! h264parse config-interval=1 ! rtph264pay name=pay0 pt=96 )"

if command -v gst-rtsp-server >/dev/null 2>&1; then
  exec gst-rtsp-server -a 0.0.0.0 -p "$PORT" -m "$MOUNT" "$PIPELINE"
fi

exec /usr/bin/python3 - "$PORT" "$MOUNT" "$PIPELINE" <<'PY'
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
