# GStreamer

Add real-time 2D and 3D hand pose estimation to hardware-accelerated video pipelines on the board. `pandorahand3dpreproc`, `pandorahand3dinfer`, and `pandorahand3dpost` form a three-stage pipelined GStreamer chain: put them straight after the board's hardware decoder, and they estimate 21-keypoint hand skeletons with frame-accurate synchronization. `pandoraoverlay` draws the boxes and finger skeletons directly on NV12 frames.

## Quick start

Decode a video file, estimate 2D+3D hand keypoints on the NPU, encode the result and serve it as an RTSP stream from the board. Then watch it on your computer.

```text
video file ─► hardware decoder ─► pandorahand3dpreproc ─► pandorahand3dinfer ─► pandorahand3dpost ─► pandoraoverlay ─► hardware encoder ─► RTSP stream
                                   EGL/CPU batch           NPU inference         decode & meta         draw skeleton
```

On the board, from the Demo root, after [Install](../README.md#1-install) and [Get the model](../README.md#2-get-the-model):

```bash
source gstreamer/setup_env.sh          # makes the elements loadable
gstreamer/examples/01_quick_start.sh   # serves the result as an RTSP stream
```

It prints the stream's address:

```text
Serving rtsp://<board-ip>:8554/hand3d
```

On your computer, open that address in VLC (**Media › Open Network Stream**) or with ffplay:

```bash
ffplay -rtsp_transport tcp rtsp://<board-ip>:8554/hand3d
```

You should see the sample hand video with color-coded 21-keypoint hand skeletons drawn in real time. Open the stream in one player at a time. Pass your own H.264 MP4 with `VIDEO=/path/to/video.mp4`. Press `Ctrl+C` on the board to stop it.

### The pipeline

This is the pipeline in `01_quick_start.sh`. `gst-rtsp-server` runs it when a player connects:

```text
filesrc location=samples/videos/hand_demo.mp4   # read built-in H.264 video
  ! qtdemux ! h264parse ! $H264_DEC             # hardware decode to NV12
  ! pandorahand3dpreproc backend=auto           # zero-copy EGL / CPU NEON crop & batch
  ! queue
  ! pandorahand3dinfer model=models precision=w8a16   # NPU inference
  ! queue
  ! pandorahand3dpost attach-meta=true          # attach ROI + PandoraDrawing meta
  ! pandoraoverlay                              # draw 21-keypoint skeleton on NV12
  ! $H264_ENC ! h264parse ! rtph264pay          # hardware encode & serve RTSP
```

To add hand pose estimation to a pipeline of your own, insert `queue ! pandorahand3dpreproc ! queue ! pandorahand3dinfer model=models precision=w8a16 ! queue ! pandorahand3dpost` right after the decoder, and `pandoraoverlay` after it.

### Change the settings

| Property | Default | Meaning |
| --- | --- | --- |
| `backend` (`preproc`) | `"auto"` | `auto` (EGL DMA-BUF with CPU fallback), `egl`, or `cpu` |
| `interval` (`preproc`) | `0` | Frames to skip between inferences per stream |
| `model` (`infer`) | `""` | Path to the model folder containing `models.json` |
| `precision` (`infer`) | `"w8a16"` | Model precision variant |
| `post-messages` (`post`) | `false` | Emit `pandora-hand3d` bus messages with 2D/3D results |

The examples accept `BACKEND`, `INTERVAL`, `MODEL`, `PRECISION`, and `SIDE` environment variables. Live properties can also be updated while the pipeline runs. See [PLUGIN_API.md](PLUGIN_API.md) for every property, keypoint order, and output format.

## GStreamer basics

New to GStreamer or to the board's video elements? Start with the [GStreamer basics](basics/README.md): ten short steps without AI, each runnable in a minute. They cover hardware decoding and encoding, serving, pulling and pushing RTSP streams, combining streams into one view, snapshots, and running a pipeline from a C program. They are the same in every Pandora GStreamer Demo, and the examples below build on them.

## Examples

Advanced uses. Run them on the board from the Demo root, after `source gstreamer/setup_env.sh`.

| Example | What it does |
| --- | --- |
| [02 Many streams](#02-many-streams) | N videos decoded, one shared 3-element chain (`preproc -> infer -> post`) for all, one grid encoded and served as RTSP |
| [03 Live RTSP stream](#03-live-rtsp-stream) | Pulls a live RTSP stream through a leaky queue into the 3-element chain |
| [04 Read the results](#04-read-the-results) | Reads 2D/3D hand results in your own Python or C code |
| [05 Input formats](#05-input-formats) | Compares NV12 EGL (`Pandora::VisionEgl`), NV12 CPU NEON, and RGB (`videoconvert`) paths |
| [06 Chained YOLOv8s-Pose](#06-chained-yolov8s-pose) | Chains upstream `pandorayolov8pose` (`yolov8s_pose` `w8a8`) into the OBT-Hand3D 3-element chain |

### 02 Many streams

```bash
N=8 MODEL=models PRECISION=w8a16 gstreamer/examples/02_many_streams.sh
```

Serves an 8-stream (default `N=8`, up to 16) tiled RTSP feed at `rtsp://<board-ip>:8554/hand3d`. Set `DETECT="1 3 5 7"` to analyze a subset of streams while passing the remaining streams straight to the compositor, or set `INTERVAL=1` for higher stream counts.

### 03 Live RTSP stream

```bash
RTSP_URL=rtsp://<camera-ip>:8554/stream MODEL=models gstreamer/examples/03_rtsp_live.sh
```

Uses `queue max-size-buffers=1 leaky=downstream` so live frames never back up if processing slows down, and prints `pandora-hand3d` messages to the terminal.

### 04 Read the results

Python (uses system Python with PyGObject `gi`, so invoke `/usr/bin/python3` when `.venv` is active):

```bash
/usr/bin/python3 gstreamer/examples/04_read_results/read_results.py --model models --precision w8a16
```

C:

```bash
bash gstreamer/examples/04_read_results/build.sh
source gstreamer/basics/profile.sh
./gstreamer/examples/04_read_results/read_results samples/videos/hand_demo.mp4 models w8a16
```

Sample output:

```text
frame=001 mode=standalone hands=1 infer=1.74ms data=[{'side': 'right', 'mean_score': 18.03, 'wrist_2d': [333.7, 370.3], 'index_tip_3d_mm': [4.8, -141.5, -20.4]}]
```

### 05 Input formats

```bash
FORMAT=all MODEL=models PRECISION=w8a16 gstreamer/examples/05_input_formats.sh
```

Runs `egl`, `cpu`, and `rgb` back-to-back on the built-in sample video and prints wall-clock elapsed time for each path.

### 06 Chained YOLOv8s-Pose

```bash
POSE_MODEL=models/yolov8s_pose MODEL=models gstreamer/examples/06_yolov8_pose_combo.sh
```

Chains the independent upstream `pandorayolov8pose` element (`yolov8s_pose`, `w8a8` from `APLUX-Pandora/YOLOv8-Pose`) directly into `pandorahand3dpreproc ! queue ! pandorahand3dinfer ! queue ! pandorahand3dpost ! pandoraoverlay` and serves the annotated stream over RTSP.

## Requirements

Ubuntu 22.04 or later on aarch64 with GStreamer 1.20+ (tested on QCS8550 QTI IM SDK and mainline V4L2 boards). You also need a device license: without a valid one (`sudo lms check`), `pandorahand3dinfer` refuses to start and reports the authorization error. [basics/profile.sh](basics/profile.sh) auto-detects the board's decoder, encoder and composer (`qtic2vdec`/`qtic2venc`/`qtivcomposer` vs `v4l2h264dec`/`v4l2h264enc`/`compositor`).

## Documentation

- [PLUGIN_API.md](PLUGIN_API.md): pads, properties, keypoints, outputs, errors and limits
- [basics/README.md](basics/README.md): the GStreamer basics, with links to the official GStreamer and Qualcomm documentation and notes from our boards
- `plugins/`: `libgstpandorahand3d.so` and `libgstpandoraoverlay.so`; `setup_env.sh` makes them loadable with the Pandora Runtime installed in the Demo's environment
