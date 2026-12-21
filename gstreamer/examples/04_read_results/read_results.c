/* Read pandora-hand3d bus messages and ROI metadata from C.
 * Usage:
 *   source gstreamer/setup_env.sh
 *   source gstreamer/basics/profile.sh
 *   ./gstreamer/examples/04_read_results/read_results samples/videos/hand_demo.mp4 models w8a16
 */
#include <gst/gst.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    gst_init(&argc, &argv);
    const char *video = (argc > 1) ? argv[1] : "samples/videos/hand_demo.mp4";
    const char *model = (argc > 2) ? argv[2] : "models";
    const char *prec  = (argc > 3) ? argv[3] : "w8a16";
    const char *dec   = getenv("H264_DEC");
    if (!dec || dec[0] == '\0') dec = "decodebin";

    gchar *desc = g_strdup_printf(
        "filesrc location=\"%s\" ! qtdemux ! h264parse ! %s ! "
        "pandorahand3dpreproc backend=auto ! queue ! "
        "pandorahand3dinfer model=\"%s\" precision=%s ! queue ! "
        "pandorahand3dpost attach-meta=true post-messages=true ! fakesink sync=false",
        video, dec, model, prec);

    GError *err = NULL;
    GstElement *pipe = gst_parse_launch(desc, &err);
    g_free(desc);
    if (!pipe) {
        fprintf(stderr, "Failed to create pipeline: %s\n", err ? err->message : "unknown");
        if (err) g_error_free(err);
        return 1;
    }

    int exit_code = 0;
    if (gst_element_set_state(pipe, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) {
        fprintf(stderr, "Failed to start pipeline\n");
        gst_element_set_state(pipe, GST_STATE_NULL);
        gst_object_unref(pipe);
        return 1;
    }
    GstBus *bus = gst_element_get_bus(pipe);
    int frames = 0;
    gboolean running = TRUE;
    while (running) {
        GstMessage *msg = gst_bus_timed_pop_filtered(
            bus, 5 * GST_SECOND,
            (GstMessageType)(GST_MESSAGE_ELEMENT | GST_MESSAGE_EOS | GST_MESSAGE_ERROR));
        if (!msg) break;
        switch (GST_MESSAGE_TYPE(msg)) {
        case GST_MESSAGE_ELEMENT: {
            const GstStructure *st = gst_message_get_structure(msg);
            if (st && gst_structure_has_name(st, "pandora-hand3d")) {
                guint n = 0;
                gdouble ms = 0.0;
                gst_structure_get_uint(st, "num-hands", &n);
                gst_structure_get_double(st, "inference-ms", &ms);
                const gchar *hands = gst_structure_get_string(st, "hands-json");
                printf("frame=%03d hands=%u infer=%.2fms data=%s\n",
                       ++frames, n, ms, hands ? hands : "[]");
                if (frames >= 30) running = FALSE;
            }
            break;
        }
        case GST_MESSAGE_EOS:
            running = FALSE;
            break;
        case GST_MESSAGE_ERROR: {
            GError *e = NULL;
            gchar *dbg = NULL;
            gst_message_parse_error(msg, &e, &dbg);
            fprintf(stderr, "ERROR: %s (%s)\n", e ? e->message : "", dbg ? dbg : "");
            if (e) g_error_free(e);
            g_free(dbg);
            exit_code = 1;
            running = FALSE;
            break;
        }
        default:
            break;
        }
        gst_message_unref(msg);
    }

    gst_object_unref(bus);
    gst_element_set_state(pipe, GST_STATE_NULL);
    gst_object_unref(pipe);
    printf("Total frames received: %d\n", frames);
    return exit_code;
}
