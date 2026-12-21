#!/usr/bin/env python3
"""Read 2D+3D hand pose results from pandorahand3dpost bus messages in Python.

Builds on basics/03_decode_file.sh by inserting the 3-element chain
(pandorahand3dpreproc -> pandorahand3dinfer -> pandorahand3dpost) right after
the board's hardware decoder discovered from basics/profile.sh.

Usage:
    source gstreamer/setup_env.sh
    /usr/bin/python3 gstreamer/examples/04_read_results/read_results.py \
        --video samples/videos/hand_demo.mp4 --model models --precision w8a16
"""
import argparse
import json
import os
import subprocess
import sys

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst


def detect_decoder(root: str) -> str:
    profile = os.path.join(root, "gstreamer", "basics", "profile.sh")
    out = subprocess.check_output(
        ["bash", "-c", f'source "{profile}" && printf "%s" "$H264_DEC"'],
        text=True,
    ).strip()
    return out or "avdec_h264"


def main() -> int:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    ap = argparse.ArgumentParser(description="Read pandora-hand3d bus messages from GStreamer.")
    ap.add_argument("--video", default=os.path.join(root, "samples", "videos", "hand_demo.mp4"))
    ap.add_argument("--model", default=os.path.join(root, "models"))
    ap.add_argument("--precision", default="w8a16")
    ap.add_argument("--backend", default="auto", choices=["auto", "egl", "cpu"])
    ap.add_argument("--max-frames", type=int, default=30)
    args = ap.parse_args()

    Gst.init(None)
    dec = detect_decoder(root)
    pipeline_str = (
        f'filesrc location="{args.video}" ! qtdemux ! h264parse ! {dec} ! '
        f'pandorahand3dpreproc backend={args.backend} ! queue ! '
        f'pandorahand3dinfer model="{args.model}" precision={args.precision} ! queue ! '
        f'pandorahand3dpost attach-meta=true post-messages=true ! fakesink sync=false'
    )
    pipeline = Gst.parse_launch(pipeline_str)
    bus = pipeline.get_bus()
    bus.add_signal_watch()
    loop = GLib.MainLoop()
    state = {"count": 0, "error": None}

    def on_message(_bus, msg):
        if msg.type == Gst.MessageType.ELEMENT:
            st = msg.get_structure()
            if st and st.get_name() == "pandora-hand3d":
                state["count"] += 1
                hands = json.loads(st.get_string("hands-json") or "[]")
                infer_ms = st.get_double("inference-ms")[1]
                print(
                    f"frame={state['count']:03d} mode={st.get_string('mode')} "
                    f"hands={len(hands)} infer={infer_ms:.2f}ms data={hands}"
                )
                if args.max_frames > 0 and state["count"] >= args.max_frames:
                    loop.quit()
        elif msg.type == Gst.MessageType.EOS:
            loop.quit()
        elif msg.type == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            state["error"] = f"{err} ({dbg})"
            loop.quit()

    bus.connect("message", on_message)
    pipeline.set_state(Gst.State.PLAYING)
    try:
        loop.run()
    finally:
        pipeline.set_state(Gst.State.NULL)

    if state["error"]:
        print(f"ERROR: {state['error']}", file=sys.stderr)
        return 1
    print(f"Total frames received: {state['count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
