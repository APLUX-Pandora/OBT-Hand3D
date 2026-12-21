#!/usr/bin/env python3
"""Chained example: upstream YOLOv8s-Pose (w8a8) -> hand_boxes_from_pose -> OBT-Hand3D (w8a16).

Demonstrates decoupled composition of two independent Pandora Demo SDKs on an image or video.

Run from the Demo root without arguments (requires pandora-yolov8-pose and models/yolov8s_pose):
    python examples/python/estimate_yolov8_pose_combo.py
"""
import argparse
import time
from pathlib import Path

import cv2
import numpy as np
from pandora_obt_hand3d import HAND_EDGES, Hand3DModel, hand_boxes_from_pose

FINGER_COLORS = [
    (0, 165, 255),
    (0, 255, 0),
    (255, 200, 0),
    (255, 0, 255),
    (0, 0, 255),
]


def draw_hand(img: np.ndarray, res) -> None:
    pts = res.joints_2d.astype(int)
    for idx, (a, b) in enumerate(HAND_EDGES):
        cv2.line(img, tuple(pts[a]), tuple(pts[b]), FINGER_COLORS[idx // 4], 2, cv2.LINE_AA)
    for k, (x, y) in enumerate(pts):
        color = (255, 255, 255) if k == 20 else FINGER_COLORS[k // 4]
        cv2.circle(img, (int(x), int(y)), 3, color, -1, cv2.LINE_AA)
    x1, y1, x2, y2 = [int(v) for v in res.crop_box]
    cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 255) if res.side == "right" else (255, 180, 0), 1)
    cv2.putText(img, f"{res.side} ({res.inference_ms:.1f}ms)", (x1, max(y1 - 4, 12)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description="Chained YOLOv8s-Pose (w8a8) + OBT-Hand3D (w8a16)")
    ap.add_argument("--hand-model", default=str(root / "models"),
                    help="Path to OBT-Hand3D model directory")
    ap.add_argument("--pose-model", default=str(root / "models/yolov8s_pose"),
                    help="Path to upstream YOLOv8s-Pose model directory")
    ap.add_argument("--pose-precision", default="w8a8")
    ap.add_argument("--hand-precision", default="w8a16")
    ap.add_argument("--score-threshold", type=float, default=0.5)
    ap.add_argument("--input", default=str(root / "examples/assets/person_hands.jpg"),
                    help="Input image or video path")
    ap.add_argument("--output", default=None, help="Optional output image/video path")
    ap.add_argument("--max-frames", type=int, default=60)
    args = ap.parse_args()

    try:
        from pandora_yolov8_pose import PoseEstimationModel
    except ImportError as exc:
        raise SystemExit(
            "Upstream SDK 'pandora_yolov8_pose' is not installed in this environment.\n"
            "Install the YOLOv8-Pose SDK from https://github.com/APLUX-Pandora/YOLOv8-Pose "
            "and download yolov8s_pose (w8a8) from APLUX-Pandora/YOLOv8-Pose."
        ) from exc

    with PoseEstimationModel.from_pretrained(args.pose_model, precision=args.pose_precision) as pose_model, \
         Hand3DModel.from_pretrained(args.hand_model, precision=args.hand_precision) as hand_model:
        inp = Path(args.input)
        is_video = inp.suffix.lower() in {".mp4", ".avi", ".mov", ".mkv"}
        if not is_video:
            frame_bgr = cv2.imread(str(inp))
            if frame_bgr is None:
                raise SystemExit(f"Failed to read {inp}")
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            pose_res = pose_model(frame_rgb, score_threshold=args.score_threshold)
            bboxes, sides = hand_boxes_from_pose(pose_res.keypoints, pose_res.scores)
            hands = hand_model.estimate_batch(frame_bgr, bboxes=bboxes, sides=sides, color_format="bgr")
            print(f"Detected {len(pose_res)} person(s), {len(hands)} hand(s)")
            for h in hands:
                draw_hand(frame_bgr, h)
                print(f"  {h.side:5s}: npu={h.inference_ms:.2f}ms, mean_score={h.scores.mean():.2f}")
            if args.output:
                cv2.imwrite(args.output, frame_bgr)
                print(f"Saved {args.output}")
            return

        cap = cv2.VideoCapture(str(inp))
        writer = None
        if args.output:
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            writer = cv2.VideoWriter(args.output, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

        n_frames = 0
        total_hands = 0
        hand_npu_ms = []
        t0 = time.perf_counter()
        while n_frames < args.max_frames:
            ok, frame_bgr = cap.read()
            if not ok:
                break
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            pose_res = pose_model(frame_rgb, score_threshold=args.score_threshold)
            bboxes, sides = hand_boxes_from_pose(pose_res.keypoints, pose_res.scores)
            hands = hand_model.estimate_batch(frame_bgr, bboxes=bboxes, sides=sides, color_format="bgr")
            total_hands += len(hands)
            for h_res in hands:
                hand_npu_ms.append(h_res.inference_ms)
                draw_hand(frame_bgr, h_res)
            if writer:
                writer.write(frame_bgr)
            n_frames += 1
        elapsed = time.perf_counter() - t0
        cap.release()
        if writer:
            writer.release()
        avg_hand_ms = float(np.mean(hand_npu_ms)) if hand_npu_ms else 0.0
        print(f"Processed {n_frames} frames ({n_frames/max(elapsed,1e-6):.1f} FPS), total hands={total_hands}, avg hand NPU={avg_hand_ms:.2f} ms")


if __name__ == "__main__":
    main()
