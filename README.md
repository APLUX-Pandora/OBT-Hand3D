# OBT-Hand3D

<p align="center">
  <a href="https://huggingface.co/APLUX-Pandora/OBT-Hand3D"><img src="https://img.shields.io/badge/Hugging%20Face-OBT--Hand3D-E3B800?style=for-the-badge&amp;logo=huggingface&amp;logoColor=FFD21E&amp;labelColor=555555" alt="Hugging Face: OBT-Hand3D"></a>
  <a href="https://github.com/APLUX-Pandora/OBT-Hand3D"><img src="https://img.shields.io/badge/GitHub-OBT--Hand3D-000000?style=for-the-badge&amp;logo=github&amp;logoColor=white&amp;labelColor=555555" alt="GitHub: OBT-Hand3D"></a>
</p>

2D pixel and wrist-relative 3D metric 21-keypoint hand pose estimation on Qualcomm NPU.

Based on [open-body-tracker](https://github.com/yuru-lab/open-body-tracker).

**Demo recording:** reserved for a post-release recording.

## 1. Install

Clone the Demo and enter its root directory:

```bash
git clone https://github.com/APLUX-Pandora/OBT-Hand3D.git
cd OBT-Hand3D
```

### Prepare the device

Use a compatible Linux device with Aidlux LMS and the required drivers, DSP firmware and BSP/FastRPC support. The SDK includes its QNN runtime libraries; no separate QNN installation or path configuration is required.

Check the activation:

```bash
sudo lms check
```

Continue only when it returns true.

Install the system packages the Demo needs:

```bash
sudo apt install python3-venv
```

Optional: for GStreamer RTSP examples and the GStreamer Web Demo, run `gstreamer/basics/01_check_env.sh` to verify the board's GStreamer plugins (see the [GStreamer guide](gstreamer/README.md) for details).

### Install the Demo and SDK

Use Python 3.10–3.12. Create and activate the Demo environment, then install:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

This installs the SDK, the Web Demo and the Hugging Face CLI. To use only the SDK in your own application, see the [SDK installation](sdk/README.md#install).

## 2. Get the model

Download the shared files and one device target. The commands below use QCS8550; for another device, use the folder in the [targets table](docs/MODEL_SETUP.md#targets).

For a private model, run `hf auth login` first.

```bash
hf download APLUX-Pandora/OBT-Hand3D --local-dir models --exclude "targets/*" --exclude "media/*" --exclude README.md --exclude .gitattributes
hf download APLUX-Pandora/OBT-Hand3D --local-dir models --include "targets/qcs8550_qnn248/*"
```

Optional: to run the chained multi-hand examples, also download the upstream `yolov8s_pose` (`w8a8`) model from [APLUX-Pandora/YOLOv8-Pose](https://huggingface.co/APLUX-Pandora/YOLOv8-Pose):

```bash
hf download APLUX-Pandora/YOLOv8-Pose --local-dir models/yolov8s_pose --include "models.json" --include "targets/qcs8550_qnn248/*"
```

## 3. Run the Web Demo

This Demo provides two independent Web Demos: single-image 2D/3D estimation (`demo/python/`) and GStreamer RTSP streaming (`demo/gstreamer/`).

```bash
bash demo/python/run.sh --port 7860
bash demo/gstreamer/run.sh --port 7861
```

Open `http://<device-ip>:7860/` to run single-image 2D/3D hand estimation, or `http://<device-ip>:7861/` to control the GStreamer RTSP stream. Stop either with `Ctrl+C`. See the [Web Demo guide](demo/README.md).

## 4. Python Usage

In the same environment, from the Demo root:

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

### b) Optional: Multi-hand with upstream YOLOv8s-Pose (`w8a8`)

Optional: requires installing the `pandora_yolov8_pose` SDK from [APLUX-Pandora/YOLOv8-Pose](https://github.com/APLUX-Pandora/YOLOv8-Pose) and downloading the `models/yolov8s_pose` model (see section 2).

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

More in the [Python API](sdk/PYTHON_API.md) and [examples](examples/README.md).

## 5. GStreamer

`pandorahand3dpreproc`, `pandorahand3dinfer`, and `pandorahand3dpost` add 2D and 3D hand pose estimation to video pipelines built from the board's hardware elements. Serve the sample video as an annotated RTSP stream:

```bash
source gstreamer/setup_env.sh
gstreamer/examples/01_quick_start.sh   # prints rtsp://<device-ip>:8554/hand3d
```

Open the printed `rtsp://` address in VLC or ffplay on your computer. More in the [GStreamer guide](gstreamer/README.md): the pipeline, the GStreamer basics and advanced examples.

## Documentation

- [Model setup](docs/MODEL_SETUP.md): device requirements, targets, download and folder layout
- [Python API](sdk/PYTHON_API.md): every public class, method and parameter
- [C ABI](docs/C_ABI.md): native integration
- [Examples](examples/README.md): runnable Python and C examples
- [GStreamer guide](gstreamer/README.md): hardware-accelerated video pipelines and examples
- [GStreamer plugin API](gstreamer/PLUGIN_API.md): pads, properties, keypoints, outputs and limits

## License

See [LICENSING.md](LICENSING.md), [NOTICE](NOTICE) and [LICENSES](LICENSES/).
