# Python API

`pandora_obt_hand3d` · 2D pixel and wrist-relative 3D metric 21-keypoint hand pose estimation on Qualcomm NPU.

## Quick start

```python
import cv2
from pandora_obt_hand3d import Hand3DModel

with Hand3DModel.from_pretrained("models", precision="w8a16") as model:
    img = cv2.imread("examples/assets/hand_right.jpg")
    res = model.estimate(img, side="right")
    print(res.joints_2d.shape, res.joints_3d.shape, res.scores.shape)
    print(f"NPU: {res.inference_ms:.2f} ms")
```

## API overview

| Name | Signature | Returns | Purpose |
| --- | --- | --- | --- |
| `Hand3DModel.from_pretrained` | `(model_dir, *, precision="w8a16", runtime=None)` | `Hand3DModel` | Load a local OBT-Hand3D model folder |
| `Hand3DModel` | `(model_dir, precision="w8a16", *, runtime=None)` | `Hand3DModel` | Direct constructor equivalent to `from_pretrained` |
| `Hand3DModel.info` | `()` | `ModelInfo` | Return model metadata (`input_width`, `input_height`, `num_joints`, `context_scale`, `name`, `precision`, `target`) |
| `Hand3DModel.estimate` | `(image, bbox=None, side="right", color_format="bgr")` | `Hand3DResult` | Estimate 21-joint 2D+3D keypoints for one hand |
| `Hand3DModel.estimate_batch` | `(image, bboxes, sides, color_format="bgr")` | `list[Hand3DResult]` | Estimate 21-joint 2D+3D keypoints for multiple hands in one frame in a single batched NPU pass |
| `Hand3DModel.estimate_images_batch` | `(images, bboxes=None, sides=None, color_format="bgr")` | `list[Hand3DResult]` | Estimate 21-joint 2D+3D keypoints across multiple independent images/crops in a single batched NPU pass |
| `Hand3DModel.close` | `()` | `None` | Release native resources; safe to call twice |
| `Hand3DModel.closed` | property | `bool` | Whether the model has been closed |
| `hand_boxes_from_pose` | `(keypoints, scores, *, min_conf=0.35, min_forearm_px=12.0)` | `(list[list[float]], list[str])` | Derive square hand bounding boxes and `"right"`/`"left"` sides from COCO-17 elbow/wrist keypoints |
| `version` | `()` | `str` | Native SDK version string |
| `HAND_JOINT_NAMES` | `tuple[str, ...]` | 21 joint names | Ordered 21 hand joint names (`thumb_tip` .. `wrist`) |
| `HAND_EDGES` | `tuple[tuple[int, int], ...]` | 20 bone edges | Skeleton connectivity pairs `(a, b)` |

## Parameters

### `Hand3DModel.from_pretrained`

| Parameter | Type | Default | Range / unit | Meaning |
| --- | --- | --- | --- | --- |
| `model_dir` | `str \| Path` | required | local directory | Directory containing `models.json` and `targets/<soc>_qnn248/*.bin.aidem` |
| `precision` | `str` | `"w8a16"` | listed in `models.json` | Quantization precision; unsupported values raise `Hand3DError` |
| `runtime` | `Runtime \| None` | `None` | `Runtime` instance | Optional shared hardware settings; see [Runtime API](RUNTIME_API.md) |

### `Hand3DModel.estimate`

| Parameter | Type | Default | Range / unit | Meaning |
| --- | --- | --- | --- | --- |
| `image` | `numpy.ndarray` | required | `H x W x 3`, `uint8` | Input frame in BGR or RGB layout |
| `bbox` | `Sequence[float] \| None` | `None` | `(x1, y1, x2, y2)` with `x2 > x1`, `y2 > y1` | Hand bounding box in pixels; `None` runs on the full image as a single-hand crop |
| `side` | `str \| int` | `"right"` | `"right"`, `"left"`, `0`, `1` | Handedness; `"left"` is horizontally mirrored natively before NPU execution and restored on decode. Invalid values raise `ValueError` |
| `color_format` | `str` | `"bgr"` | `"bgr"` or `"rgb"` | Channel order of `image`; invalid values raise `ValueError` |

### `Hand3DModel.estimate_batch`

| Parameter | Type | Default | Range / unit | Meaning |
| --- | --- | --- | --- | --- |
| `image` | `numpy.ndarray` | required | `H x W x 3`, `uint8` | Shared input frame |
| `bboxes` | `Sequence[Sequence[float]]` | required | `N` boxes | List of `(x1, y1, x2, y2)` hand boxes; empty list returns `[]` |
| `sides` | `Sequence[str \| int]` | required | length `N` | Handedness per box; length mismatch with `bboxes` raises `ValueError` |
| `color_format` | `str` | `"bgr"` | `"bgr"` or `"rgb"` | Channel order of `image` |

### `Hand3DModel.estimate_images_batch`

| Parameter | Type | Default | Range / unit | Meaning |
| --- | --- | --- | --- | --- |
| `images` | `Sequence[numpy.ndarray]` | required | `N` images (`H x W x 3`, `uint8`) | Independent input frames or hand crops; empty list returns `[]` |
| `bboxes` | `Sequence[Sequence[float]] \| Sequence[None] \| None` | `None` | `None`, length `N` all `None`, or `N` boxes | Optional per-image hand boxes: must be `None`, a sequence of `N` `None`s (runs on each full image), or a sequence of `N` 4-element `(x1, y1, x2, y2)` boxes; mixing `None` and boxes or a length mismatch with `images` raises `ValueError` |
| `sides` | `Sequence[str \| int] \| None` | `None` | `None` or length `N` | Optional handedness per image (`"right"`/`"left"`); `None` defaults all to `"right"` |
| `color_format` | `str` | `"bgr"` | `"bgr"` or `"rgb"` | Channel order of all input images |

Batches larger than 32 are chunked automatically in native code; `Hand3DResult.inference_ms` reports the average NPU execution time per item in the batch.

## Results and cleanup

### `Hand3DResult`

| Field | Type | Meaning |
| --- | --- | --- |
| `joints_2d` | `np.ndarray` `(21, 2)` `float32` | 21 hand keypoints `(x, y)` in source-image pixel coordinates |
| `scores` | `np.ndarray` `(21,)` `float32` | Per-joint SimCC peak confidence scores |
| `joints_3d` | `np.ndarray` `(21, 3)` `float32` | Wrist-relative 3D coordinates `(x, y, z)` in meters (`wrist` near `(0, 0, 0)`) |
| `crop_box` | `np.ndarray` `(4,)` `float32` | Effective square crop `[x1, y1, x2, y2]` in source-image pixels (`x2 > x1`, `y2 > y1`) |
| `side` | `str` | `"right"` or `"left"` |
| `inference_ms` | `float` | Native QNN HTP execution time in milliseconds (excluding pre/post-processing) |

### `ModelInfo`

| Field | Type | Meaning |
| --- | --- | --- |
| `input_width`, `input_height` | `int` | Model crop input dimensions (`140`, `140`) |
| `num_joints` | `int` | Number of output hand joints (`21`) |
| `context_scale` | `float` | Crop expansion factor around `bbox` (`2.0`) |
| `name`, `precision`, `target` | `str` | Model name, active precision, and resolved SoC target folder |

### Errors

| Exception | When |
| --- | --- |
| `ValueError` | Invalid `side`, `bbox`, `color_format`, image shape/dtype, or mismatched `bboxes`/`sides` lengths |
| `TypeError` | Non-ndarray `image` or invalid `runtime` object type |
| `Hand3DError` | Missing model files, unsupported SoC, LMS authorization failure, QNN backend failure, or calling a closed model |
| `RuntimeNativeError` | Rejected hardware settings when creating `Runtime` |

### Lifecycle

Use `Hand3DModel` as a context manager (`with Hand3DModel.from_pretrained(...) as model:`) or call `model.close()` explicitly. `close()` is idempotent and safe to call multiple times. Calling `estimate()`, `estimate_batch()`, or `info()` after `close()` raises `Hand3DError`. All NumPy arrays inside `Hand3DResult` are owned copies and remain valid after subsequent calls or `close()`.

## Advanced

For CPU affinity, QNN performance modes, priority, and multi-NPU device selection, see [Runtime API](RUNTIME_API.md). For decoupled multi-hand tracking with upstream `YOLOv8s-Pose`, see [Examples](../examples/README.md).
