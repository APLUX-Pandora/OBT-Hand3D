# Examples

## Overview

| Example | What it shows |
| --- | --- |
| [python/estimate.py](python/estimate.py) | Pure single-hand 2D+3D estimation on a hand image (`bbox=None`, no upstream detector) |
| [python/estimate_yolov8_pose_combo.py](python/estimate_yolov8_pose_combo.py) | Optional: decoupled multi-hand chaining with upstream `YOLOv8s-Pose` (`w8a8`, requires `APLUX-Pandora/YOLOv8-Pose` SDK) |
| [c/hand3d_c_example.c](c/hand3d_c_example.c) | Minimal C ABI single-hand 2D+3D estimation example |

Bundled sample assets live in `examples/assets/` (`hand_right.jpg`, `person_hands.jpg`).

## Before you run

Complete [Install](../README.md#1-install) and [Get the model](../README.md#2-get-the-model). Run every command from the Demo root in the activated environment. Stop the Web Demo first; examples and the Web Demo share the NPU.

## Python examples

### estimate.py

Runs 2D+3D hand keypoint estimation directly on `examples/assets/hand_right.jpg` without any upstream detector.

```bash
python examples/python/estimate.py
```

| Option | Default | Purpose |
| --- | --- | --- |
| `--model` | `models` | Path to OBT-Hand3D model folder |
| `--image` | `examples/assets/hand_right.jpg` | Input image path |
| `--side` | `right` | Handedness (`right` or `left`) |
| `--bbox` | `None` | Optional hand box `x1 y1 x2 y2` |
| `--output` | `None` | Optional path to save 2D skeleton overlay image |

Output:

```text
Loaded obt_hand_v052_small (w8a16), input=140x140
Hand side=right, mean score=17.99, crop_box=[0.0, 0.0, 320.0, 320.0]
  thumb_tip : 2D=( 243.4,  126.9) px | 3D=( +63.3,  -92.1,  -12.7) mm | score=19.02
  index_tip : 2D=( 176.0,   65.1) px | 3D=(  +6.0, -141.3,  -14.3) mm | score=14.66
  middle_tip: 2D=( 148.6,   65.1) px | 3D=( -17.2, -145.2,   -6.2) mm | score=14.11
  ring_tip  : 2D=( 118.9,   76.6) px | 3D=( -39.5, -130.1,  -12.0) mm | score=15.55
  pinky_tip : 2D=(  85.7,  125.7) px | 3D=( -67.5,  -93.0,  -40.1) mm | score=18.58
  wrist     : 2D=( 168.0,  246.9) px | 3D=(  +0.0,   +0.0,   +0.0) mm | score=14.41
```

### estimate_yolov8_pose_combo.py (Optional)

Optional: composes the independent `YOLOv8-Pose` SDK (`yolov8s_pose`, `w8a8`) with `OBT-Hand3D` (`w8a16`) via `hand_boxes_from_pose` on `examples/assets/person_hands.jpg` or an MP4 video. Requires installing the `pandora_yolov8_pose` SDK from [APLUX-Pandora/YOLOv8-Pose](https://github.com/APLUX-Pandora/YOLOv8-Pose) and downloading the `models/yolov8s_pose` model (see [Get the model](../README.md#2-get-the-model)).

```bash
python examples/python/estimate_yolov8_pose_combo.py
```

| Option | Default | Purpose |
| --- | --- | --- |
| `--hand-model` | `models` | Path to OBT-Hand3D model folder |
| `--pose-model` | `models/yolov8s_pose` | Path to upstream YOLOv8s-Pose model folder |
| `--pose-precision` | `w8a8` | Upstream pose model precision |
| `--input` | `examples/assets/person_hands.jpg` | Input image or video path |
| `--output` | `None` | Optional visualization output path |

## C example

### hand3d_c_example.c

Minimal C99 example using `sdk/include/pandora_obt_hand3d.h` and `sdk/lib/libpandora_obt_hand3d.so`.

Build against the headers and prebuilt library in `sdk/`:

```bash
runtime_dir=$(python -c "import pathlib,pandora_runtime; print(pathlib.Path(pandora_runtime.__file__).parent)")
cc -std=c99 -I sdk/include examples/c/hand3d_c_example.c -L sdk/lib -L"$runtime_dir" -Wl,--no-as-needed -l:libpandora_runtime.so.5 -Wl,--as-needed -Wl,-rpath,"$runtime_dir" -lpandora_obt_hand3d -Wl,-rpath,'$ORIGIN/sdk/lib' -o hand3d_c_example
./hand3d_c_example models right
```

See [C ABI](../docs/C_ABI.md) for ownership and error handling.
