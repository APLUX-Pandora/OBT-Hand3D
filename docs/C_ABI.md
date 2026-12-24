# C ABI

`sdk/include/pandora_obt_hand3d.h` · `sdk/lib/libpandora_obt_hand3d.so` · Native C11 API for 2D+3D 21-keypoint hand pose estimation on Qualcomm NPU.

## Build and link

First install the Runtime wheel into your environment (`python -m pip install sdk/wheels/pandora_runtime-*.whl`).

From the Demo root, compile against the shipped header and library; the library carries its QNN runtime:

```bash
runtime_dir=$(python -c "import pathlib,pandora_runtime; print(pathlib.Path(pandora_runtime.__file__).parent)")
cc -std=c99 -I sdk/include your_app.c -L sdk/lib -L"$runtime_dir" -Wl,--no-as-needed -l:libpandora_runtime.so.5 -Wl,--as-needed -Wl,-rpath,"$runtime_dir" -lpandora_obt_hand3d -Wl,-rpath,'$ORIGIN/sdk/lib' -o your_app
```

## Lifecycle

```text
[pandora_runtime_create_v6] -> phand3d_open -> phand3d_model_info -> phand3d_estimate / phand3d_estimate_batch / phand3d_estimate_images_batch ... -> phand3d_close -> [pandora_runtime_destroy]
```

Passing `NULL` as `runtime` to `phand3d_open` creates and owns a default Runtime automatically. If `phand3d_open` fails, `*out` is set to `NULL` and no `phand3d_close` is needed.

## Functions

| Function | Purpose | Returns |
| --- | --- | --- |
| `phand3d_version()` | Query SDK version string | `const char *` |
| `phand3d_last_error()` | Thread-local error message from the last failed call | `const char *` |
| `phand3d_last_inference_ms()` | Thread-local QNN NPU execution time (ms) from the last inference | `double` |
| `phand3d_joint_name(index)` | Name of hand joint `0..20`, or `NULL` if out of range | `const char *` |
| `phand3d_open(model_dir, precision, runtime, out)` | Load encrypted model for the detected SoC | `PHAND3D_OK` or error code |
| `phand3d_model_info(model, info)` | Fill `phand3d_model_info_t` with model metadata | `PHAND3D_OK` or error code |
| `phand3d_estimate(model, image, bbox, side, out_hand)` | Estimate 2D+3D hand keypoints (`bbox == NULL` uses full image) | `PHAND3D_OK` or error code |
| `phand3d_estimate_batch(model, image, bboxes, sides, count, out_hands)` | Estimate 2D+3D hand keypoints for `count` hands in one image (batched up to `PHAND3D_MAX_BATCH = 32` per NPU call) | `PHAND3D_OK` or error code |
| `phand3d_estimate_images_batch(model, images, bboxes, sides, count, out_hands)` | Estimate 2D+3D hand keypoints across `count` independent images/crops (auto-chunked by `PHAND3D_MAX_BATCH = 32`) | `PHAND3D_OK` or error code |
| `phand3d_close(model)` | Release model resources (`NULL` safe) | `void` |

## Error codes

| Code | Meaning | What the caller should do |
| --- | --- | --- |
| `PHAND3D_OK` (`0`) | Success | Read output structs |
| `PHAND3D_INVALID_ARGUMENT` (`-1`) | Null pointer, bad image format/size, or invalid bbox | Fix caller arguments |
| `PHAND3D_MODEL_ERROR` (`-2`) | Missing model file, unsupported SoC, or LMS authorization failure | Check `phand3d_last_error()`, model folder, and `sudo lms check` |
| `PHAND3D_BACKEND_ERROR` (`-3`) | QNN runtime or HTP execution failure | Inspect `phand3d_last_error()` |
| `PHAND3D_STATE_ERROR` (`-4`) | Invalid model state | Re-open model |
| `PHAND3D_INTERNAL_ERROR` (`-5`) | Unexpected internal failure | Inspect `phand3d_last_error()` |

## Threads and ownership

- Input buffers (`phand3d_image_t.data`, `uv`) are borrowed only for the duration of `phand3d_estimate` / `phand3d_estimate_batch` / `phand3d_estimate_images_batch`.
- Output structs (`phand3d_hand3d_t`) are caller-allocated and self-contained.
- String pointers returned by `phand3d_model_info` remain valid until `phand3d_close(model)`.
- Concurrent calls on the same `phand3d_model_t *` are serialized internally by a mutex; `phand3d_close` must be called only after all in-flight calls return.

## Example

A complete program is in [examples/c/hand3d_c_example.c](../examples/c/hand3d_c_example.c).
