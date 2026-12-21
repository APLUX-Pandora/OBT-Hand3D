# SPDX-License-Identifier: Apache-2.0
"""Lightweight geometric helpers for deriving hand crops from COCO-17 body poses."""
from __future__ import annotations

import numpy as np

# COCO-17 arm keypoint indices
_L_ELBOW = 7
_R_ELBOW = 8
_L_WRIST = 9
_R_WRIST = 10


def hand_boxes_from_pose(
    keypoints: np.ndarray,
    scores: np.ndarray,
    *,
    min_conf: float = 0.35,
    min_forearm_px: float = 12.0,
) -> tuple[list[list[float]], list[str]]:
    """Derive square hand bboxes ``[x1, y1, x2, y2]`` and sides from COCO-17 pose keypoints.

    Accepts either multi-person ``keypoints (N, K, 2)`` & ``scores (N, K)``
    (matching ``pandora_yolov8_pose.PoseEstimationModel`` outputs) or single-person
    ``(K, 2)`` & ``(K,)`` arrays with ``K >= 11``.
    """
    kpts = np.asarray(keypoints, dtype=np.float32)
    sc = np.asarray(scores, dtype=np.float32)

    if kpts.ndim == 2 and sc.ndim == 1:
        kpts = kpts[None, ...]
        sc = sc[None, ...]
    elif kpts.ndim != 3 or sc.ndim != 2:
        raise ValueError(
            f"Expected keypoints (N, K, 2) and scores (N, K), got {kpts.shape} and {sc.shape}"
        )

    if kpts.shape[0] != sc.shape[0] or kpts.shape[1] != sc.shape[1] or kpts.shape[2] != 2:
        raise ValueError(
            f"Mismatched keypoints {kpts.shape} and scores {sc.shape}"
        )

    if kpts.shape[0] == 0 or kpts.shape[1] <= _R_WRIST:
        return [], []

    bboxes: list[list[float]] = []
    sides: list[str] = []

    for person_idx in range(kpts.shape[0]):
        pk = kpts[person_idx]
        ps = sc[person_idx]
        for side, elbow_idx, wrist_idx in (
            ("right", _R_ELBOW, _R_WRIST),
            ("left", _L_ELBOW, _L_WRIST),
        ):
            if float(ps[wrist_idx]) < min_conf or float(ps[elbow_idx]) < min_conf:
                continue
            elbow = pk[elbow_idx]
            wrist = pk[wrist_idx]
            if not (np.isfinite(elbow).all() and np.isfinite(wrist).all()):
                continue
            forearm = wrist - elbow
            forearm_len = float(np.linalg.norm(forearm))
            if forearm_len < min_forearm_px:
                continue
            center = wrist + 0.35 * forearm
            half = max(0.45 * forearm_len, 24.0)
            bboxes.append([
                float(center[0] - half),
                float(center[1] - half),
                float(center[0] + half),
                float(center[1] + half),
            ])
            sides.append(side)

    return bboxes, sides
