#!/usr/bin/env python3
"""Pure single-hand 2D+3D keypoint estimation example (no upstream detector).

Run from the Demo root without arguments:
    python examples/python/estimate.py
"""
import argparse
import time
from pathlib import Path

import cv2
import numpy as np
from pandora_obt_hand3d import HAND_EDGES, HAND_JOINT_NAMES, Hand3DModel

FINGER_COLORS = [
    (0, 165, 255),   # thumb (orange)
    (0, 255, 0),     # index (green)
    (255, 200, 0),   # middle (cyan)
    (255, 0, 255),   # ring (magenta)
    (0, 0, 255),     # pinky (red)
]


def draw_hand(img: np.ndarray, res) -> np.ndarray:
    vis = img.copy()
    pts = res.joints_2d.astype(int)
    for idx, (a, b) in enumerate(HAND_EDGES):
        color = FINGER_COLORS[idx // 4]
        cv2.line(vis, tuple(pts[a]), tuple(pts[b]), color, 2, cv2.LINE_AA)
    for k, (x, y) in enumerate(pts):
        color = (255, 255, 255) if k == 20 else FINGER_COLORS[k // 4]
        cv2.circle(vis, (int(x), int(y)), 3, color, -1, cv2.LINE_AA)
    return vis


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description="Single-hand 2D+3D keypoint estimation")
    ap.add_argument("--model", default=str(root / "models"),
                    help="Path to OBT-Hand3D model directory")
    ap.add_argument("--image", default=str(root / "examples/assets/hand_right.jpg"),
                    help="Path to a single-hand image")
    ap.add_argument("--side", default="right", choices=["right", "left"])
    ap.add_argument("--bbox", type=float, nargs=4, default=None,
                    help="Optional hand bbox: x1 y1 x2 y2")
    ap.add_argument("--precision", default="w8a16")
    ap.add_argument("--output", default=None, help="Optional output visualization image path")
    ap.add_argument("--iters", type=int, default=10, help="Benchmark iterations")
    args = ap.parse_args()

    img = cv2.imread(args.image)
    if img is None:
        raise SystemExit(f"Failed to read image: {args.image}")

    with Hand3DModel.from_pretrained(args.model, precision=args.precision) as model:
        info = model.info()
        print(f"Loaded {info.name} ({info.precision} @ {info.target}), input={info.input_width}x{info.input_height}")

        # Warmup
        res = model.estimate(img, bbox=args.bbox, side=args.side, color_format="bgr")
        t0 = time.perf_counter()
        npu_ms = []
        for _ in range(args.iters):
            res = model.estimate(img, bbox=args.bbox, side=args.side, color_format="bgr")
            npu_ms.append(res.inference_ms)
        e2e_ms = (time.perf_counter() - t0) * 1000.0 / max(args.iters, 1)

        print(f"NPU avg={np.mean(npu_ms):.2f} ms (min={np.min(npu_ms):.2f} ms), E2E avg={e2e_ms:.2f} ms")
        print(f"Hand side={res.side}, mean score={res.scores.mean():.2f}, crop_box={np.round(res.crop_box, 1).tolist()}")
        for k in (0, 4, 8, 12, 16, 20):
            x2, y2 = res.joints_2d[k]
            x3, y3, z3 = res.joints_3d[k] * 1000.0
            print(f"  {HAND_JOINT_NAMES[k]:10s}: 2D=({x2:6.1f}, {y2:6.1f}) px | 3D=({x3:+6.1f}, {y3:+6.1f}, {z3:+6.1f}) mm | score={res.scores[k]:.2f}")

        if args.output:
            vis = draw_hand(img, res)
            cv2.imwrite(args.output, vis)
            print(f"Saved visualization to {args.output}")


if __name__ == "__main__":
    main()
