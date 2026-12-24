# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ctypes
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ._runtime import Runtime
from ._runtime import load_library as _load_runtime_library

PHAND3D_NUM_JOINTS = 21
PHAND3D_MAX_BATCH = 32
PHAND3D_FORMAT_RGB = 0
PHAND3D_FORMAT_BGR = 1
PHAND3D_FORMAT_NV12 = 2
PHAND3D_SIDE_RIGHT = 0
PHAND3D_SIDE_LEFT = 1

HAND_JOINT_NAMES: tuple[str, ...] = (
    "thumb_tip", "thumb_ip", "thumb_mcp", "thumb_cmc",
    "index_tip", "index_dip", "index_pip", "index_mcp",
    "middle_tip", "middle_dip", "middle_pip", "middle_mcp",
    "ring_tip", "ring_dip", "ring_pip", "ring_mcp",
    "pinky_tip", "pinky_dip", "pinky_pip", "pinky_mcp",
    "wrist",
)

# 20 bone connections: each finger tip->dip->pip->mcp->wrist
HAND_EDGES: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 20),
    (4, 5), (5, 6), (6, 7), (7, 20),
    (8, 9), (9, 10), (10, 11), (11, 20),
    (12, 13), (13, 14), (14, 15), (15, 20),
    (16, 17), (17, 18), (18, 19), (19, 20),
)


class Hand3DError(RuntimeError):
    """Raised when the native OBT-Hand3D SDK reports an error."""


class _Phand3dImage(ctypes.Structure):
    _fields_ = [
        ("format", ctypes.c_int),
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("data", ctypes.c_void_p),
        ("stride", ctypes.c_uint32),
        ("uv", ctypes.c_void_p),
        ("uv_stride", ctypes.c_uint32),
        ("color", ctypes.c_int),
    ]


class _Phand3dBbox(ctypes.Structure):
    _fields_ = [
        ("x1", ctypes.c_float),
        ("y1", ctypes.c_float),
        ("x2", ctypes.c_float),
        ("y2", ctypes.c_float),
    ]


class _Phand3dHand3d(ctypes.Structure):
    _fields_ = [
        ("joints_2d", ctypes.c_float * (PHAND3D_NUM_JOINTS * 2)),
        ("scores", ctypes.c_float * PHAND3D_NUM_JOINTS),
        ("joints_3d", ctypes.c_float * (PHAND3D_NUM_JOINTS * 3)),
        ("crop_box", ctypes.c_float * 4),
        ("side", ctypes.c_int),
    ]


class _Phand3dModelInfo(ctypes.Structure):
    _fields_ = [
        ("input_width", ctypes.c_uint32),
        ("input_height", ctypes.c_uint32),
        ("num_joints", ctypes.c_uint32),
        ("context_scale", ctypes.c_float),
        ("name", ctypes.c_char_p),
        ("precision", ctypes.c_char_p),
        ("target", ctypes.c_char_p),
    ]


@dataclass
class ModelInfo:
    input_width: int
    input_height: int
    num_joints: int
    context_scale: float
    name: str
    precision: str
    target: str


@dataclass
class Hand3DResult:
    joints_2d: np.ndarray   # (21, 2) float32 in source-image pixels
    scores: np.ndarray      # (21,) float32
    joints_3d: np.ndarray   # (21, 3) float32 wrist-relative meters
    crop_box: np.ndarray    # (4,) float32 [x1, y1, x2, y2]
    side: str               # "right" or "left"
    inference_ms: float


_LIB: ctypes.CDLL | None = None


def _configure_lib(lib: ctypes.CDLL) -> None:
    lib.phand3d_version.argtypes = []
    lib.phand3d_version.restype = ctypes.c_char_p
    lib.phand3d_last_error.argtypes = []
    lib.phand3d_last_error.restype = ctypes.c_char_p
    lib.phand3d_last_inference_ms.argtypes = []
    lib.phand3d_last_inference_ms.restype = ctypes.c_double
    lib.phand3d_open.argtypes = [
        ctypes.c_char_p,
        ctypes.c_char_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    lib.phand3d_open.restype = ctypes.c_int
    lib.phand3d_model_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Phand3dModelInfo)]
    lib.phand3d_model_info.restype = ctypes.c_int
    lib.phand3d_joint_name.argtypes = [ctypes.c_uint32]
    lib.phand3d_joint_name.restype = ctypes.c_char_p
    lib.phand3d_estimate.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_Phand3dImage),
        ctypes.POINTER(_Phand3dBbox),
        ctypes.c_int,
        ctypes.POINTER(_Phand3dHand3d),
    ]
    lib.phand3d_estimate.restype = ctypes.c_int
    lib.phand3d_estimate_batch.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_Phand3dImage),
        ctypes.POINTER(_Phand3dBbox),
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_size_t,
        ctypes.POINTER(_Phand3dHand3d),
    ]
    lib.phand3d_estimate_batch.restype = ctypes.c_int
    lib.phand3d_estimate_images_batch.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(_Phand3dImage),
        ctypes.POINTER(_Phand3dBbox),
        ctypes.POINTER(ctypes.c_int),
        ctypes.c_size_t,
        ctypes.POINTER(_Phand3dHand3d),
    ]
    lib.phand3d_estimate_images_batch.restype = ctypes.c_int
    lib.phand3d_close.argtypes = [ctypes.c_void_p]
    lib.phand3d_close.restype = None


def _load_library() -> ctypes.CDLL:
    global _LIB
    if _LIB is not None:
        return _LIB

    # Ensure libpandora_runtime.so.5 from the installed wheel is loaded first.
    _load_runtime_library()

    candidates: list[Path] = []
    env_lib = os.environ.get("PANDORA_OBT_HAND3D_LIB")
    if env_lib:
        candidates.append(Path(env_lib))

    prefix_lib = Path(sys.prefix) / "pandora_obt_hand3d_native/lib/libpandora_obt_hand3d.so"
    if prefix_lib.exists():
        candidates.append(prefix_lib)

    here = Path(__file__).resolve()
    for parent in here.parents:
        p = parent / "lib/libpandora_obt_hand3d.so"
        if p.exists():
            candidates.append(p)
        p2 = parent / "sdk/lib/libpandora_obt_hand3d.so"
        if p2.exists():
            candidates.append(p2)

    cwd_lib = Path.cwd() / "sdk/lib/libpandora_obt_hand3d.so"
    if cwd_lib.exists():
        candidates.append(cwd_lib)

    last_err: OSError | None = None
    for cand in candidates:
        if cand.exists():
            try:
                lib = ctypes.CDLL(str(cand))
                _configure_lib(lib)
                _LIB = lib
                return lib
            except OSError as exc:
                last_err = exc
    try:
        lib = ctypes.CDLL("libpandora_obt_hand3d.so")
        _configure_lib(lib)
        _LIB = lib
        return lib
    except OSError as exc:
        raise Hand3DError(
            f"Failed to load libpandora_obt_hand3d.so (last={last_err}): {exc}"
        ) from exc


def version() -> str:
    lib = _load_library()
    raw = lib.phand3d_version()
    return raw.decode("utf-8") if raw else ""


def _parse_side(side: str | int) -> int:
    if isinstance(side, bool):
        raise TypeError("side must be 'right', 'left', 0, or 1 (bool is not accepted)")
    if isinstance(side, int):
        if side in (PHAND3D_SIDE_RIGHT, PHAND3D_SIDE_LEFT):
            return side
        raise ValueError(f"Invalid side integer: {side!r}; expected 0 ('right') or 1 ('left')")
    if isinstance(side, str):
        s = side.strip().lower()
        if s == "right":
            return PHAND3D_SIDE_RIGHT
        if s == "left":
            return PHAND3D_SIDE_LEFT
    raise ValueError(f"Invalid side: {side!r}; expected 'right' or 'left'")


def _validate_bbox(bbox: Sequence[float]) -> _Phand3dBbox:
    if len(bbox) != 4:
        raise ValueError(f"bbox must have 4 elements (x1, y1, x2, y2), got {len(bbox)}")
    vals = [float(v) for v in bbox]
    if not all(math.isfinite(v) for v in vals):
        raise ValueError(f"bbox values must be finite, got {vals}")
    if vals[2] <= vals[0] or vals[3] <= vals[1]:
        raise ValueError(f"bbox must satisfy x2 > x1 and y2 > y1, got {vals}")
    return _Phand3dBbox(*vals)


def _to_c_image(image: np.ndarray, color_format: str = "bgr") -> tuple[_Phand3dImage, np.ndarray]:
    if not isinstance(image, np.ndarray):
        raise TypeError(f"Expected numpy.ndarray image, got {type(image).__name__}")
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError(
            f"Expected HxWx3 uint8 image, got shape={image.shape}, dtype={image.dtype}"
        )
    if image.shape[0] <= 0 or image.shape[1] <= 0:
        raise ValueError(f"Image dimensions must be positive, got {image.shape[:2]}")
    cf = color_format.strip().lower()
    if cf == "bgr":
        fmt = PHAND3D_FORMAT_BGR
    elif cf == "rgb":
        fmt = PHAND3D_FORMAT_RGB
    else:
        raise ValueError(f"Unsupported color_format {color_format!r}; expected 'bgr' or 'rgb'")
    arr = np.ascontiguousarray(image)
    c_img = _Phand3dImage(
        format=fmt,
        width=arr.shape[1],
        height=arr.shape[0],
        data=arr.ctypes.data,
        stride=arr.strides[0],
        uv=None,
        uv_stride=0,
        color=0,
    )
    return c_img, arr


def _from_c_result(c_res: _Phand3dHand3d, infer_ms: float) -> Hand3DResult:
    return Hand3DResult(
        joints_2d=np.ctypeslib.as_array(c_res.joints_2d).reshape(PHAND3D_NUM_JOINTS, 2).copy(),
        scores=np.ctypeslib.as_array(c_res.scores).copy(),
        joints_3d=np.ctypeslib.as_array(c_res.joints_3d).reshape(PHAND3D_NUM_JOINTS, 3).copy(),
        crop_box=np.ctypeslib.as_array(c_res.crop_box).copy(),
        side="left" if c_res.side == PHAND3D_SIDE_LEFT else "right",
        inference_ms=float(infer_ms),
    )


class Hand3DModel:
    """2D + 3D 21-keypoint hand pose estimator running on Qualcomm NPU."""

    def __init__(
        self,
        model_dir: str | Path,
        precision: str = "w8a16",
        *,
        runtime: Runtime | None = None,
    ) -> None:
        if runtime is not None and not isinstance(runtime, Runtime):
            raise TypeError(f"runtime must be Runtime or None, got {type(runtime).__name__}")
        self._lib = _load_library()
        self._handle = ctypes.c_void_p()
        self._runtime: Runtime | None = None
        self._pid = os.getpid()
        self._closed = False

        model_dir_b = os.fspath(model_dir).encode("utf-8")
        precision_b = precision.encode("utf-8") if precision else b""

        if runtime is not None:
            with runtime.borrow_handle() as rt_handle:
                rc = self._lib.phand3d_open(
                    model_dir_b,
                    precision_b,
                    rt_handle,
                    ctypes.byref(self._handle),
                )
            self._runtime = runtime
        else:
            rc = self._lib.phand3d_open(
                model_dir_b,
                precision_b,
                None,
                ctypes.byref(self._handle),
            )

        if rc != 0:
            self._runtime = None
            err = (self._lib.phand3d_last_error() or b"").decode("utf-8", errors="replace")
            raise Hand3DError(f"phand3d_open failed ({rc}): {err}")

    @classmethod
    def from_pretrained(
        cls,
        model_dir: str | Path,
        *,
        precision: str = "w8a16",
        runtime: Runtime | None = None,
    ) -> Hand3DModel:
        """Load an OBT-Hand3D model directory from local disk."""
        return cls(model_dir, precision=precision, runtime=runtime)

    @property
    def closed(self) -> bool:
        return self._closed or not bool(self._handle.value)

    def _require_open(self) -> None:
        if os.getpid() != self._pid:
            raise Hand3DError("Hand3DModel cannot be used across fork(); reload in child process")
        if self._closed or not self._handle.value:
            raise Hand3DError("Hand3DModel is closed")

    def info(self) -> ModelInfo:
        self._require_open()
        ci = _Phand3dModelInfo()
        rc = self._lib.phand3d_model_info(self._handle, ctypes.byref(ci))
        if rc != 0:
            err = (self._lib.phand3d_last_error() or b"").decode("utf-8", errors="replace")
            raise Hand3DError(f"phand3d_model_info failed ({rc}): {err}")
        return ModelInfo(
            input_width=ci.input_width,
            input_height=ci.input_height,
            num_joints=ci.num_joints,
            context_scale=ci.context_scale,
            name=ci.name.decode("utf-8") if ci.name else "",
            precision=ci.precision.decode("utf-8") if ci.precision else "",
            target=ci.target.decode("utf-8") if ci.target else "",
        )

    def estimate(
        self,
        image: np.ndarray,
        bbox: Sequence[float] | None = None,
        side: str | int = "right",
        color_format: str = "bgr",
    ) -> Hand3DResult:
        self._require_open()
        c_img, _keep = _to_c_image(image, color_format=color_format)
        c_bbox = _validate_bbox(bbox) if bbox is not None else None
        c_side = _parse_side(side)
        c_out = _Phand3dHand3d()
        rc = self._lib.phand3d_estimate(
            self._handle,
            ctypes.byref(c_img),
            ctypes.byref(c_bbox) if c_bbox is not None else None,
            c_side,
            ctypes.byref(c_out),
        )
        if rc != 0:
            err = (self._lib.phand3d_last_error() or b"").decode("utf-8", errors="replace")
            raise Hand3DError(f"phand3d_estimate failed ({rc}): {err}")
        return _from_c_result(c_out, self._lib.phand3d_last_inference_ms())

    def estimate_batch(
        self,
        image: np.ndarray,
        bboxes: Sequence[Sequence[float]],
        sides: Sequence[str | int],
        color_format: str = "bgr",
    ) -> list[Hand3DResult]:
        self._require_open()
        n = len(bboxes)
        if len(sides) != n:
            raise ValueError("bboxes and sides must have the same length")
        if n == 0:
            return []
        c_img, _keep = _to_c_image(image, color_format=color_format)
        c_bboxes = (_Phand3dBbox * n)(*[_validate_bbox(b) for b in bboxes])
        c_sides = (ctypes.c_int * n)(*[_parse_side(s) for s in sides])
        c_outs = (_Phand3dHand3d * n)()
        rc = self._lib.phand3d_estimate_batch(
            self._handle, ctypes.byref(c_img), c_bboxes, c_sides, n, c_outs
        )
        if rc != 0:
            err = (self._lib.phand3d_last_error() or b"").decode("utf-8", errors="replace")
            raise Hand3DError(f"phand3d_estimate_batch failed ({rc}): {err}")
        total_ms = float(self._lib.phand3d_last_inference_ms())
        per_ms = total_ms / n
        return [_from_c_result(c_outs[i], per_ms) for i in range(n)]

    def estimate_images_batch(
        self,
        images: Sequence[np.ndarray],
        bboxes: Sequence[Sequence[float] | None] | None = None,
        sides: Sequence[str | int] | None = None,
        color_format: str = "bgr",
    ) -> list[Hand3DResult]:
        self._require_open()
        n = len(images)
        if bboxes is not None and len(bboxes) != n:
            raise ValueError("bboxes and images must have the same length")
        if sides is not None and len(sides) != n:
            raise ValueError("sides and images must have the same length")
        if n == 0:
            return []

        c_img_list: list[_Phand3dImage] = []
        keep_bufs: list[np.ndarray] = []
        for img in images:
            c_img, keep = _to_c_image(img, color_format=color_format)
            c_img_list.append(c_img)
            keep_bufs.append(keep)
        c_images = (_Phand3dImage * n)(*c_img_list)

        c_bboxes = None
        if bboxes is not None:
            has_none = any(b is None for b in bboxes)
            has_box = any(b is not None for b in bboxes)
            if has_none and has_box:
                raise ValueError("bboxes must be all None or all 4-element (x1, y1, x2, y2) boxes")
            if has_box:
                c_bboxes = (_Phand3dBbox * n)(*[_validate_bbox(b) for b in bboxes])  # type: ignore[arg-type]

        c_sides = None
        if sides is not None:
            c_sides = (ctypes.c_int * n)(*[_parse_side(s) for s in sides])

        c_outs = (_Phand3dHand3d * n)()
        rc = self._lib.phand3d_estimate_images_batch(
            self._handle,
            c_images,
            c_bboxes,
            c_sides,
            n,
            c_outs,
        )
        del keep_bufs
        if rc != 0:
            err = (self._lib.phand3d_last_error() or b"").decode("utf-8", errors="replace")
            raise Hand3DError(f"phand3d_estimate_images_batch failed ({rc}): {err}")
        total_ms = float(self._lib.phand3d_last_inference_ms())
        per_ms = total_ms / n
        return [_from_c_result(c_outs[i], per_ms) for i in range(n)]

    def close(self) -> None:
        if getattr(self, "_closed", True):
            return
        self._closed = True
        handle = getattr(self, "_handle", None)
        if handle and handle.value and os.getpid() == getattr(self, "_pid", -1):
            self._lib.phand3d_close(handle)
        self._handle = ctypes.c_void_p()
        self._runtime = None

    def __enter__(self) -> Hand3DModel:  # noqa: PYI034
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except (OSError, RuntimeError):
            pass
