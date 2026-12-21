"""Standalone Python SDK Web Demo for OBT-Hand3D (zero GStreamer dependency)."""
from __future__ import annotations

import base64
import os
import threading
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pandora_obt_hand3d import (
    HAND_EDGES,
    HAND_JOINT_NAMES,
    Hand3DModel,
    hand_boxes_from_pose,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEMO_ROOT = Path(os.environ.get("PHAND3D_DEMO_ROOT", Path(__file__).resolve().parents[2]))
MODEL_DIR = os.environ.get("PHAND3D_MODEL_DIR", str(DEMO_ROOT / "models"))
PRECISION = os.environ.get("PHAND3D_PRECISION", "w8a16")
POSE_MODEL_DIR = os.environ.get("PHAND3D_POSE_MODEL_DIR", str(DEMO_ROOT / "models/yolov8s_pose"))

FINGER_COLORS = [
    (0, 165, 255),
    (0, 255, 0),
    (255, 200, 0),
    (255, 0, 255),
    (0, 0, 255),
]

app = FastAPI(title="OBT-Hand3D Python Web Demo")

_OPT_FILE = File(default=None)
_OPT_SAMPLE = Form(default=None)
_OPT_SIDE = Form(default="right")
_OPT_MODE = Form(default="single")

_lock = threading.Lock()
_hand_model: Hand3DModel | None = None
_pose_model: Any = None


def _get_hand_model() -> Hand3DModel:
    global _hand_model
    if _hand_model is None:
        _hand_model = Hand3DModel.from_pretrained(MODEL_DIR, precision=PRECISION)
    return _hand_model


def _get_pose_model():
    global _pose_model
    if _pose_model is not None:
        return _pose_model
    if not Path(POSE_MODEL_DIR).is_dir():
        return None
    try:
        from pandora_yolov8_pose import PoseEstimationModel
        _pose_model = PoseEstimationModel.from_pretrained(POSE_MODEL_DIR, precision="w8a8")
        return _pose_model
    except (ImportError, OSError, RuntimeError):
        return None


def _draw_hands(img_bgr: np.ndarray, hands: list[Any]) -> np.ndarray:
    vis = img_bgr.copy()
    for res in hands:
        pts = res.joints_2d.astype(int)
        for idx, (a, b) in enumerate(HAND_EDGES):
            cv2.line(vis, tuple(pts[a]), tuple(pts[b]), FINGER_COLORS[idx // 4], 2, cv2.LINE_AA)
        for k, (x, y) in enumerate(pts):
            color = (255, 255, 255) if k == 20 else FINGER_COLORS[k // 4]
            cv2.circle(vis, (int(x), int(y)), 3, color, -1, cv2.LINE_AA)
        x1, y1, x2, y2 = [int(v) for v in res.crop_box]
        box_color = (0, 255, 255) if res.side == "right" else (255, 180, 0)
        cv2.rectangle(vis, (x1, y1), (x2, y2), box_color, 1)
    return vis


def _list_samples() -> list[str]:
    assets = DEMO_ROOT / "examples/assets"
    if not assets.is_dir():
        return []
    return sorted(p.name for p in assets.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})


@app.on_event("shutdown")
def _shutdown() -> None:
    global _hand_model, _pose_model
    with _lock:
        if _hand_model is not None:
            _hand_model.close()
            _hand_model = None
        if _pose_model is not None:
            _pose_model.close()
            _pose_model = None


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
def status() -> JSONResponse:
    with _lock:
        model = _get_hand_model()
        info = model.info()
        pose_available = _get_pose_model() is not None
    return JSONResponse({
        "model": info.name,
        "precision": info.precision,
        "target": info.target,
        "input_size": [info.input_width, info.input_height],
        "num_joints": info.num_joints,
        "pose_chain_available": pose_available,
        "samples": _list_samples(),
    })


@app.post("/api/estimate")
async def estimate(
    file: UploadFile | None = _OPT_FILE,
    sample: str | None = _OPT_SAMPLE,
    side: str = _OPT_SIDE,
    mode: str = _OPT_MODE,
) -> JSONResponse:
    if side not in ("right", "left"):
        raise HTTPException(status_code=400, detail="side must be 'right' or 'left'")
    if mode not in ("single", "pose_chain"):
        raise HTTPException(status_code=400, detail="mode must be 'single' or 'pose_chain'")

    if file is not None:
        raw = await file.read()
        arr = np.frombuffer(raw, dtype=np.uint8)
        img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    elif sample:
        sample_path = (DEMO_ROOT / "examples/assets" / Path(sample).name).resolve()
        if not sample_path.is_file():
            raise HTTPException(status_code=404, detail=f"Sample not found: {sample}")
        img_bgr = cv2.imread(str(sample_path))
    else:
        raise HTTPException(status_code=400, detail="Provide either an image file or sample name")

    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Failed to decode input image")

    t0 = time.perf_counter()
    with _lock:
        model = _get_hand_model()
        if mode == "pose_chain":
            pose_model = _get_pose_model()
            if pose_model is None:
                raise HTTPException(
                    status_code=400,
                    detail="Upstream YOLOv8s-Pose SDK or model is not installed in this environment",
                )
            frame_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
            pose_res = pose_model(frame_rgb, score_threshold=0.5)
            bboxes, sides = hand_boxes_from_pose(pose_res.keypoints, pose_res.scores)
            hands = model.estimate_batch(img_bgr, bboxes=bboxes, sides=sides, color_format="bgr")
        else:
            hands = [model.estimate(img_bgr, side=side, color_format="bgr")]
    e2e_ms = (time.perf_counter() - t0) * 1000.0

    vis = _draw_hands(img_bgr, hands)
    ok, enc = cv2.imencode(".jpg", vis, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to encode overlay image")

    total_npu_ms = sum(float(h.inference_ms) for h in hands)
    hands_payload: list[dict[str, Any]] = []
    for h in hands:
        joints = []
        for idx, name in enumerate(HAND_JOINT_NAMES):
            joints.append({
                "name": name,
                "x2d": round(float(h.joints_2d[idx, 0]), 1),
                "y2d": round(float(h.joints_2d[idx, 1]), 1),
                "x3d_mm": round(float(h.joints_3d[idx, 0] * 1000.0), 1),
                "y3d_mm": round(float(h.joints_3d[idx, 1] * 1000.0), 1),
                "z3d_mm": round(float(h.joints_3d[idx, 2] * 1000.0), 1),
                "score": round(float(h.scores[idx]), 3),
            })
        hands_payload.append({
            "side": h.side,
            "inference_ms": round(float(h.inference_ms), 2),
            "mean_score": round(float(h.scores.mean()), 3),
            "crop_box": [round(float(v), 1) for v in h.crop_box],
            "joints": joints,
        })

    return JSONResponse({
        "mode": mode,
        "num_hands": len(hands),
        "inference_ms": round(total_npu_ms, 2),
        "e2e_ms": round(e2e_ms, 2),
        "image_b64": base64.b64encode(enc.tobytes()).decode("ascii"),
        "hands": hands_payload,
    })
