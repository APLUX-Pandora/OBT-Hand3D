#include "pandora_obt_hand3d.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    const char *model_dir = (argc > 1) ? argv[1] : "models";
    phand3d_side_t side = PHAND3D_SIDE_RIGHT;
    if (argc > 2 && strcmp(argv[2], "left") == 0) {
        side = PHAND3D_SIDE_LEFT;
    }

    phand3d_model_t *model = NULL;
    int rc = phand3d_open(model_dir, NULL, NULL, &model);
    if (rc != PHAND3D_OK) {
        fprintf(stderr, "phand3d_open failed (%d): %s\n", rc, phand3d_last_error());
        return 1;
    }

    phand3d_model_info_t info;
    if (phand3d_model_info(model, &info) == PHAND3D_OK) {
        printf("Model: %s (%s, %s), input %ux%u, joints %u\n",
               info.name ? info.name : "unknown",
               info.target ? info.target : "unknown",
               info.precision ? info.precision : "unknown",
               info.input_width, info.input_height, info.num_joints);
    }

    const uint32_t width = 140;
    const uint32_t height = 140;
    uint8_t *rgb = (uint8_t *)calloc((size_t)width * height * 3u, 1u);
    if (!rgb) {
        phand3d_close(model);
        return 1;
    }
    for (uint32_t y = 0; y < height; ++y) {
        for (uint32_t x = 0; x < width; ++x) {
            size_t idx = ((size_t)y * width + x) * 3u;
            rgb[idx + 0] = (uint8_t)((x * 255u) / width);
            rgb[idx + 1] = (uint8_t)((y * 255u) / height);
            rgb[idx + 2] = 128u;
        }
    }

    phand3d_image_t image;
    memset(&image, 0, sizeof(image));
    image.format = PHAND3D_FORMAT_RGB;
    image.width = width;
    image.height = height;
    image.data = rgb;
    image.stride = width * 3u;

    phand3d_hand3d_t hand;
    rc = phand3d_estimate(model, &image, NULL, side, &hand);
    free(rgb);
    if (rc != PHAND3D_OK) {
        fprintf(stderr, "phand3d_estimate failed (%d): %s\n", rc, phand3d_last_error());
        phand3d_close(model);
        return 1;
    }

    printf("Inference: %.2f ms (side=%s)\n",
           phand3d_last_inference_ms(),
           side == PHAND3D_SIDE_LEFT ? "left" : "right");
    const uint32_t sample_joints[2] = {0u, 20u};
    for (size_t i = 0; i < 2; ++i) {
        uint32_t j = sample_joints[i];
        printf("  [%2u] %-12s 2D=(%.1f, %.1f) 3D=(%.4f, %.4f, %.4f) score=%.2f\n",
               j, phand3d_joint_name(j),
               hand.joints_2d[j * 2u], hand.joints_2d[j * 2u + 1u],
               hand.joints_3d[j * 3u], hand.joints_3d[j * 3u + 1u], hand.joints_3d[j * 3u + 2u],
               hand.scores[j]);
    }

    phand3d_close(model);
    return 0;
}
