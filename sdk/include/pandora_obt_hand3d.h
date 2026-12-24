#ifndef PANDORA_OBT_HAND3D_H
#define PANDORA_OBT_HAND3D_H

#include <stddef.h>
#include <stdint.h>

#include "pandora_runtime.h"

#ifdef __cplusplus
extern "C" {
#endif

#define PHAND3D_API __attribute__((visibility("default")))
#define PHAND3D_VERSION "1.0.0"

#define PHAND3D_NUM_JOINTS 21u
#define PHAND3D_MAX_BATCH 32u

typedef struct phand3d_model phand3d_model_t;

enum {
    PHAND3D_OK = 0,
    PHAND3D_INVALID_ARGUMENT = -1,
    PHAND3D_MODEL_ERROR = -2,
    PHAND3D_BACKEND_ERROR = -3,
    PHAND3D_STATE_ERROR = -4,
    PHAND3D_INTERNAL_ERROR = -5
};

typedef enum {
    PHAND3D_FORMAT_RGB = 0,
    PHAND3D_FORMAT_BGR = 1,
    PHAND3D_FORMAT_NV12 = 2
} phand3d_format_t;

typedef enum {
    PHAND3D_COLOR_BT601 = 0,
    PHAND3D_COLOR_BT709 = 1
} phand3d_color_t;

typedef enum {
    PHAND3D_SIDE_RIGHT = 0,
    PHAND3D_SIDE_LEFT = 1
} phand3d_side_t;

typedef struct {
    phand3d_format_t format;
    uint32_t width;
    uint32_t height;
    const uint8_t *data;
    uint32_t stride;
    const uint8_t *uv;
    uint32_t uv_stride;
    phand3d_color_t color;
} phand3d_image_t;

typedef struct {
    float x1;
    float y1;
    float x2;
    float y2;
} phand3d_bbox_t;

/* Output 2D + wrist-relative metric 3D hand keypoints (21 joints). */
typedef struct {
    float joints_2d[PHAND3D_NUM_JOINTS * 2];  /* (21, 2) source-image pixel coords [x, y] */
    float scores[PHAND3D_NUM_JOINTS];         /* (21,) SimCC peak confidence logits */
    float joints_3d[PHAND3D_NUM_JOINTS * 3];  /* (21, 3) wrist-relative 3D coords in meters */
    float crop_box[4];                        /* [x1, y1, x2, y2] effective square crop in source image */
    phand3d_side_t side;                      /* right (0) or left (1) hand */
} phand3d_hand3d_t;

typedef struct {
    uint32_t input_width;
    uint32_t input_height;
    uint32_t num_joints;
    float context_scale;
    const char *name;
    const char *precision;
    const char *target;
} phand3d_model_info_t;

PHAND3D_API const char *phand3d_version(void);
PHAND3D_API const char *phand3d_last_error(void);
PHAND3D_API double phand3d_last_inference_ms(void);

PHAND3D_API int phand3d_open(const char *model_dir, const char *precision,
                             const pandora_runtime_t *runtime, phand3d_model_t **out);
PHAND3D_API int phand3d_model_info(const phand3d_model_t *model, phand3d_model_info_t *info);
PHAND3D_API const char *phand3d_joint_name(uint32_t index);

/* Estimate 2D+3D hand keypoints. If bbox is NULL, resizes the full image directly to 140x140. */
PHAND3D_API int phand3d_estimate(phand3d_model_t *model, const phand3d_image_t *image,
                                 const phand3d_bbox_t *bbox, phand3d_side_t side,
                                 phand3d_hand3d_t *out_hand);

/* Estimate 2D+3D hand keypoints for multiple hands in one frame. */
PHAND3D_API int phand3d_estimate_batch(phand3d_model_t *model, const phand3d_image_t *image,
                                       const phand3d_bbox_t *bboxes, const phand3d_side_t *sides,
                                       size_t count, phand3d_hand3d_t *out_hands);

/* Estimate 2D+3D hand keypoints across multiple independent images/crops in one batch.
 * bboxes may be NULL (uses each full image); sides may be NULL (defaults to PHAND3D_SIDE_RIGHT).
 * Counts exceeding PHAND3D_MAX_BATCH are chunked automatically. */
PHAND3D_API int phand3d_estimate_images_batch(phand3d_model_t *model,
                                              const phand3d_image_t *images,
                                              const phand3d_bbox_t *bboxes,
                                              const phand3d_side_t *sides,
                                              size_t count,
                                              phand3d_hand3d_t *out_hands);

PHAND3D_API void phand3d_close(phand3d_model_t *model);

#ifdef __cplusplus
}
#endif

#endif /* PANDORA_OBT_HAND3D_H */
