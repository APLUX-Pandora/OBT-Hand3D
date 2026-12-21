# GStreamer plugin API

`gstreamer/plugins/libgstpandorahand3d.so` · elements `pandorahand3dpreproc`, `pandorahand3dinfer`, `pandorahand3dpost` · 2D pixel and wrist-relative 3D metric 21-keypoint hand pose estimation on Qualcomm NPU.

Back to the [GStreamer guide](README.md).

## Load the element

```bash
source gstreamer/setup_env.sh
gst-inspect-1.0 pandorahand3dpreproc
gst-inspect-1.0 pandorahand3dinfer
gst-inspect-1.0 pandorahand3dpost
gst-inspect-1.0 pandoraoverlay
```

`pandorahand3dinfer` loads the encrypted AIDEM model and initializes the QNN HTP runtime on the `NULL -> READY` state transition. Without a valid Aidlux LMS device license (`sudo lms check` returns `true`), `pandorahand3dinfer` refuses to start and posts an initialization error on the bus.

## Pads and caps

| Element | Pad | Direction | Caps |
| --- | --- | --- | --- |
| `pandorahand3dpreproc` | `sink_%u` | sink (request) | `video/x-raw(memory:GBM), format=NV12`; `video/x-raw(memory:DMABuf), format=NV12`; `video/x-raw, format={NV12, RGB, BGR}` |
| `pandorahand3dpreproc` | `src` | src (always) | `application/x-pandora-hand3d-batch` |
| `pandorahand3dinfer` | `sink` | sink (always) | `application/x-pandora-hand3d-batch` |
| `pandorahand3dinfer` | `src` | src (always) | `application/x-pandora-hand3d-infer` |
| `pandorahand3dpost` | `sink` | sink (always) | `application/x-pandora-hand3d-infer` |
| `pandorahand3dpost` | `src_%u` | src (request) | Passthrough original video caps (`NV12 (GBM/DMABuf/system)`, `RGB`, `BGR`) with ROI and hand3d metadata |

Each stream connects to `pandorahand3dpreproc.sink_%u` and leaves through the matching `pandorahand3dpost.src_%u` (up to 16 concurrent streams via `max-batch`). `pandorahand3dpreproc` uses unified `pandora-vision` (`Pandora::VisionEgl`) headless EGL 1.5 + GLES 3.2 compute-shader DMA-BUF NV12 zero-copy preprocessing on both QTI GBM (`memory:GBM`) and mainline V4L2 (`GstDmabufMemory`), with automatic CPU NEON fallback for system memory `NV12`/`RGB`/`BGR`. Do not insert `videoconvert` to RGB before `pandorahand3dpreproc`; no `LD_PRELOAD` is required.

Single-stream straight-line pipeline fragment:

```text
... ! pandorahand3dpreproc backend=auto ! queue ! pandorahand3dinfer model=models precision=w8a16 ! queue ! pandorahand3dpost attach-meta=true ! pandoraoverlay ! ...
```

## Properties

### `pandorahand3dpreproc`

| Property | Type | Default | Range | Applies | Meaning |
| --- | --- | --- | --- | --- | --- |
| `backend` | string | `"auto"` | `auto`, `egl`, `cpu` | at start | Preprocessing backend: `auto` uses `Pandora::VisionEgl` for DMA-BUF NV12 with automatic CPU NEON fallback; `egl` prefers EGL; `cpu` forces CPU NEON |
| `batch-timeout-ms` | uint | `8` | `1`–`200` | live | Maximum wait time in milliseconds to form a multi-stream batch |
| `max-batch` | uint | `8` | `1`–`16` | at start | Maximum number of frames collected per batch |
| `interval` | uint | `0` | `0`–`60` | live | Frames to skip between inferences per stream (`0` = infer every frame; skipped frames reuse cached results in `post`) |
| `side` | int | `0` | `0`–`1` | live | Fallback hand side when no upstream `PoseEstimation` ROI meta is present (`0` = right, `1` = left) |
| `min-pose-score` | float | `0.35` | `0.0`–`1.0` | live | Minimum upstream wrist/elbow confidence when chaining with upstream `PoseEstimation` ROI metadata |
| `batches` | uint64 | `0` | `0`–`UINT64_MAX` | read-only | Total batches emitted by `pandorahand3dpreproc` |
| `egl-active` | boolean | `false` | `true` / `false` | read-only | Whether `Pandora::VisionEgl` headless EGL/GLES preprocessing is active |

### `pandorahand3dinfer`

| Property | Type | Default | Range | Applies | Meaning |
| --- | --- | --- | --- | --- | --- |
| `model` | string | `""` | path | at start | Path to the model folder containing `models.json` (required) |
| `precision` | string | `"w8a16"` | `w8a16` | at start | Model precision variant |
| `performance-mode` | string | `"burst"` | QNN modes | at start | QNN HTP performance mode (`burst`, `balanced`, `power_saver`, etc.) |
| `device-id` | uint | `0` | `0`–`UINT32_MAX` | at start | Target NPU device ID passed to Pandora Runtime |
| `batches` | uint64 | `0` | `0`–`UINT64_MAX` | read-only | Total batches executed on NPU |
| `last-inference-ms` | double | `0.0` | `>= 0.0` | read-only | Last native QNN NPU execution time in milliseconds |

### `pandorahand3dpost`

| Property | Type | Default | Range | Applies | Meaning |
| --- | --- | --- | --- | --- | --- |
| `score-threshold` | float | `0.0` | `-100.0`–`100.0` | live | Minimum joint confidence score to draw on `PandoraDrawing` metadata |
| `attach-meta` | boolean | `true` | `true` / `false` | live | Attach `GstVideoRegionOfInterestMeta`, `ObjectDetection`, and `PandoraDrawing` metadata for `pandoraoverlay` |
| `post-messages` | boolean | `false` | `true` / `false` | live | Post `pandora-hand3d` element messages on the `GstBus` |
| `frames` | uint64 | `0` | `0`–`UINT64_MAX` | read-only | Total frames emitted by `pandorahand3dpost` |

Properties marked **at start** are read on `NULL -> READY` / `READY -> PAUSED`; **live** properties take effect on the next frame; **read-only** properties expose runtime telemetry.

## Set properties

Pipeline description:

```text
pandorahand3dpreproc name=pre backend=auto interval=0 ! queue ! pandorahand3dinfer name=inf model=models precision=w8a16 device-id=0 ! queue ! pandorahand3dpost name=post score-threshold=0.0 post-messages=true
```

C (`g_object_set`):

```c
g_object_set(pre,  "backend", "auto", "interval", 0, NULL);
g_object_set(inf,  "model", "models", "precision", "w8a16", "device-id", 0, NULL);
g_object_set(post, "attach-meta", TRUE, "post-messages", TRUE, NULL);
```

Python (`set_property`):

```python
pre.set_property("backend", "auto")
pre.set_property("interval", 0)
inf.set_property("model", "models")
inf.set_property("precision", "w8a16")
post.set_property("post-messages", True)
```

## Keypoints

`pandorahand3dpost` outputs 21 hand keypoints per hand (`right_hand` class-id `0`, `left_hand` class-id `1`), ordered from thumb tip (`0`) through pinky base (`19`) and wrist (`20`), matching `HAND_JOINT_NAMES` in [Python API](../sdk/PYTHON_API.md).

## Outputs

- **Buffer metadata**: Each output frame carries `GstPandoraHand3DMeta` (up to 8 hands with 21×2 2D pixel coordinates, 21×3 wrist-relative 3D metric coordinates in meters, and 21 scores) plus `GstVideoRegionOfInterestMeta` (`ObjectDetection` + `PandoraDrawing` parameters) when `attach-meta=true`.
- **Bus messages**: When `post-messages=true`, `pandorahand3dpost` posts an element message named `pandora-hand3d` with fields `stream-id` (`uint`), `mode` (`string`: `standalone` or `pose-chain`), `pts` (`uint64`), `num-hands` (`uint`), `inference-ms` (`double`), and `hands-json` (`string`).
- Complete Python and C readers are in [examples/04_read_results/](examples/04_read_results/).

## How it works

- **Three-stage pipelined serial execution**: `pandorahand3dpreproc` (unified `Pandora::VisionEgl` DMA-BUF NV12 GPU preprocessing with automatic CPU NEON fallback) `-> queue ->` `pandorahand3dinfer` (QNN NPU inference) `-> queue ->` `pandorahand3dpost` (stateless metadata attachment, caching for skipped `interval` frames, and `src_%u` demux).
- **100% frame-to-skeleton synchronization**: Every original `GstBuffer` rides inside the batch envelope through all three stages and leaves `post.src_%u` with its exact matching keypoints.
- **Live stream stability**: Insert `queue max-size-buffers=1 leaky=downstream` before `pandorahand3dpreproc` for live RTSP inputs and adjust `interval` when scaling stream count.

## `pandoraoverlay`

`gstreamer/plugins/libgstpandoraoverlay.so` ships the `pandoraoverlay` element from `pandora-gstreamer`, which draws the 21-keypoint hand skeletons and bounding boxes directly on NV12 frames from `GstVideoRegionOfInterestMeta` + `PandoraDrawing`.

## Errors and limits

| Situation | What happens |
| --- | --- |
| No valid device license | `pandorahand3dinfer` refuses `NULL -> READY` and posts an authorization error |
| Invalid `device-id` | Pandora Runtime rejects the unavailable NPU device ID and `pandorahand3dinfer` fails to start |
| Missing `model` or target mismatch | `pandorahand3dinfer` fails `NULL -> READY` with the detected SoC and available targets |

Measured single-stream NPU execution latency on QCS8550 (`w8a16`, `burst`) is ~1.7 ms per hand crop. Board-level decoder/encoder notes shared by all Demos are in [basics/README.md](basics/README.md).
