# Web Demos

This repository ships two independent Web Demos with separate launchers and zero cross-coupling:

| Web Demo | Launch command | Responsibility |
| --- | --- | --- |
| [Python single-image Web Demo](python/) | `bash demo/python/run.sh --port 7860` | Pure Python SDK (`pandora_obt_hand3d`) single-image 2D/3D hand pose estimation with 21-joint 3D coordinates and pure NPU latency (`inference_ms`). Zero GStreamer dependency. |
| [GStreamer RTSP Web Demo](gstreamer/) | `bash demo/gstreamer/run.sh --port 7861` | GStreamer video pipeline (`pandorahand3d` + `pandoraoverlay`) serving a live hardware-encoded RTSP stream (`rtsp://<device-ip>:8554/hand3d`) with real-time controls and telemetry. |

Run only one Web Demo at a time so they do not contend for the NPU.
