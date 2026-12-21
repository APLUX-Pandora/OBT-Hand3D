# OBT-Hand3D SDK

Loads the encrypted OBT-Hand3D AIDEM model on Qualcomm NPU and produces 21-keypoint 2D pixel and wrist-relative 3D metric hand poses.

## What's included

| Path | Content |
| --- | --- |
| `pandora_obt_hand3d/` | Python package (`from pandora_obt_hand3d import Hand3DModel`) |
| `include/` | C header |
| `lib/` | Prebuilt native library with its QNN runtime |
| `SHA256SUMS` | Checksums of the shipped files |

## Install

In your application's activated Python 3.10–3.12 environment, from the Demo root:

```bash
python -m pip install sdk/wheels/pandora_runtime-*.whl
python -m pip install ./sdk
```

The device must pass `sudo lms check`. The SDK does not install LMS or drivers and does not download models; see [Get the model](../README.md#2-get-the-model).

## Usage

### a) Pure single-hand estimation (no upstream detector)

```python
import cv2
from pandora_obt_hand3d import Hand3DModel

with Hand3DModel.from_pretrained("models", precision="w8a16") as model:
    img = cv2.imread("examples/assets/hand_right.jpg")
    res = model.estimate(img, side="right")
    print(res.joints_2d.shape, res.joints_3d.shape, res.scores.shape)
    print(f"NPU: {res.inference_ms:.2f} ms")
```

### b) Optional: chained with upstream YOLOv8s-Pose (`w8a8`)

Optional. Requires installing the `pandora_yolov8_pose` SDK from [APLUX-Pandora/YOLOv8-Pose](https://github.com/APLUX-Pandora/YOLOv8-Pose) and downloading the `models/yolov8s_pose` model (see [Get the model](../README.md#2-get-the-model)).

```python
import cv2
from pandora_yolov8_pose import PoseEstimationModel
from pandora_obt_hand3d import Hand3DModel, hand_boxes_from_pose

with PoseEstimationModel.from_pretrained("models/yolov8s_pose", precision="w8a8") as pose_model, \
     Hand3DModel.from_pretrained("models", precision="w8a16") as hand_model:
    frame_bgr = cv2.imread("examples/assets/person_hands.jpg")
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pose_res = pose_model(frame_rgb, score_threshold=0.5)
    bboxes, sides = hand_boxes_from_pose(pose_res.keypoints, pose_res.scores)
    hands = hand_model.estimate_batch(frame_bgr, bboxes=bboxes, sides=sides)
```

## Documentation

- [Python API](PYTHON_API.md)
- [Runtime](RUNTIME_API.md)
- [C ABI](../docs/C_ABI.md)
- [Examples](../examples/README.md)
- [Licensing](../LICENSING.md)
