#!/usr/bin/env python3
"""GStreamer RTSP Web Demo for OBT-Hand3D (independent from demo/python/)."""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gst", "1.0")
gi.require_version("GstRtspServer", "1.0")
from gi.repository import GLib, Gst, GstRtspServer

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _gst_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def detect_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def pick_element(candidates) -> str:
    for name in candidates:
        if Gst.ElementFactory.find(name) is not None:
            return name
    raise RuntimeError(f"None of the GStreamer elements are available: {candidates}")


def _detect_fps(video_path: str) -> str:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=r_frame_rate",
                "-of",
                "default=nw=1:nk=1",
                video_path,
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if re.fullmatch(r"\d+/\d+", out) and out.split("/")[1] != "0":
            return out
    except (OSError, subprocess.SubprocessError):
        pass
    return "25/1"


class Hand3DRtspController:
    def __init__(self, model_dir: str, precision: str, video_path: str, rtsp_port: int) -> None:
        self.model_dir = model_dir
        self.precision = precision
        self.video_path = video_path
        self.rtsp_port = rtsp_port
        self.side = 0
        self.interval = 0
        self.mode = "standalone"
        self.running = False
        self.last_inference_ms = 0.0
        self.fps = 0.0
        self.num_hands = 0
        self._frame_times: list[float] = []
        self._lock = threading.Lock()
        self._pre_elem = None
        self._bus = None
        self._bus_handler_id: int | None = None
        self._loop_h264: Path | None = None
        self._loop_fps: str = _detect_fps(video_path)
        self._server: GstRtspServer.RTSPServer | None = None
        self._attach_id: int | None = None
        self._loop: GLib.MainLoop | None = None
        self._loop_thread: threading.Thread | None = None
        self._dec = pick_element(["qtic2vdec", "v4l2h264dec", "avdec_h264"])
        self._enc = pick_element(["qtic2venc", "v4l2h264enc", "x264enc"])
        self._pose_available = Gst.ElementFactory.find("pandorayolov8pose") is not None

    def _enc_opts(self) -> str:
        if self._enc == "qtic2venc":
            return "target-bitrate=2000000 b-frames=0"
        if self._enc == "v4l2h264enc":
            return 'extra-controls="controls,video_bitrate=2000000,video_b_frames=0"'
        return "bitrate=2000 tune=zerolatency bframes=0"

    def _dec_caps(self) -> str:
        if self._dec == "qtic2vdec":
            return "video/x-raw(memory:GBM),format=NV12"
        return "video/x-raw,format=NV12"

    def _ensure_loop_h264(self) -> Path | None:
        if self.video_path.lower().endswith((".h264", ".264")):
            return Path(self.video_path)
        if self._loop_h264 is not None and self._loop_h264.exists() and self._loop_h264.stat().st_size > 0:
            return self._loop_h264
        fd, tmp_name = tempfile.mkstemp(prefix="pandora_hand3d_loop_", suffix=".h264")
        os.close(fd)
        tmp_path = Path(tmp_name)
        desc = (
            f"filesrc location={_gst_quote(self.video_path)} ! qtdemux ! h264parse ! "
            f"video/x-h264,stream-format=byte-stream,alignment=au ! filesink location={_gst_quote(str(tmp_path))}"
        )
        pipe = Gst.parse_launch(desc)
        ok = False
        try:
            pipe.set_state(Gst.State.PLAYING)
            bus = pipe.get_bus()
            msg = bus.timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
            ok = msg is not None and msg.type == Gst.MessageType.EOS
        finally:
            pipe.set_state(Gst.State.NULL)
        if ok and tmp_path.exists() and tmp_path.stat().st_size > 0:
            self._loop_h264 = tmp_path
            return tmp_path
        tmp_path.unlink(missing_ok=True)
        return None

    def _cleanup_loop_h264(self) -> None:
        path = self._loop_h264
        self._loop_h264 = None
        if path is not None and str(path) != self.video_path:
            path.unlink(missing_ok=True)

    def _build_launch(self) -> str:
        pose_stage = ""
        if self.mode == "pose_chain" and self._pose_available:
            pose_model = str(Path(self.model_dir) / "yolov8s_pose")
            pose_stage = f"! queue ! pandorayolov8pose model={_gst_quote(pose_model)} precision=w8a8 "
        loop_path = self._ensure_loop_h264()
        if loop_path is not None:
            src_stage = (
                f"multifilesrc location={_gst_quote(str(loop_path))} loop=true "
                f'caps="video/x-h264,stream-format=byte-stream,framerate={self._loop_fps}" ! h264parse'
            )
        else:
            src_stage = f"filesrc location={_gst_quote(self.video_path)} ! qtdemux ! h264parse"
        return (
            f"( {src_stage} ! {self._dec} "
            f"! {self._dec_caps()} {pose_stage}! queue "
            f"! pandorahand3dpreproc name=pre backend=auto side={self.side} interval={self.interval} ! queue "
            f"! pandorahand3dinfer name=hand model={_gst_quote(self.model_dir)} precision={self.precision} ! queue "
            f"! pandorahand3dpost name=post attach-meta=true post-messages=true "
            f"! pandoraoverlay draw-boxes=true draw-lines=true draw-points=true "
            f"! queue ! {self._enc} {self._enc_opts()} ! h264parse config-interval=-1 "
            f"! rtph264pay name=pay0 pt=96 )"
        )

    def _detach_bus(self) -> None:
        with self._lock:
            bus = self._bus
            handler_id = self._bus_handler_id
            self._bus = None
            self._bus_handler_id = None
        if bus is not None and handler_id is not None:
            bus.disconnect(handler_id)
            bus.disable_sync_message_emission()

    def _on_media_unprepared(self, _media) -> None:
        self._detach_bus()
        with self._lock:
            self._pre_elem = None
            self._frame_times.clear()
            self.fps = 0.0

    def _on_media_prepared(self, media) -> None:
        element = media.get_element()
        pipeline = element.get_parent() if element is not None else None
        bus = pipeline.get_bus() if pipeline is not None else None
        if bus is None:
            return
        self._detach_bus()
        bus.enable_sync_message_emission()
        handler_id = bus.connect("sync-message::element", self._on_bus_message)
        with self._lock:
            self._bus = bus
            self._bus_handler_id = handler_id

    def _on_media_configure(self, _factory, media) -> None:
        element = media.get_element()
        pre = element.get_by_name("pre")
        with self._lock:
            self._pre_elem = pre
        media.connect("prepared", self._on_media_prepared)
        media.connect("unprepared", self._on_media_unprepared)

    def _on_bus_message(self, _bus, msg) -> None:
        st = msg.get_structure()
        if not st or st.get_name() != "pandora-hand3d":
            return
        now = time.monotonic()
        with self._lock:
            self.last_inference_ms = float(st.get_double("inference-ms")[1])
            self.num_hands = int(st.get_uint("num-hands")[1])
            self._frame_times.append(now)
            cutoff = now - 2.0
            self._frame_times = [t for t in self._frame_times if t >= cutoff]
            if len(self._frame_times) >= 2:
                dt = self._frame_times[-1] - self._frame_times[0]
                self.fps = (len(self._frame_times) - 1) / max(dt, 1e-3)

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            server = GstRtspServer.RTSPServer()
            server.set_address("0.0.0.0")
            server.set_service(str(self.rtsp_port))
            factory = GstRtspServer.RTSPMediaFactory()
            factory.set_launch(self._build_launch())
            factory.set_shared(True)
            factory.connect("media-configure", self._on_media_configure)
            server.get_mount_points().add_factory("/hand3d", factory)
            self._attach_id = server.attach(None)
            self._server = server
            self._loop = GLib.MainLoop()
            self._loop_thread = threading.Thread(target=self._loop.run, daemon=True)
            self._loop_thread.start()
            self.running = True

    def stop(self) -> None:
        self._detach_bus()
        with self._lock:
            if not self.running:
                self._cleanup_loop_h264()
                return
            attach_id = self._attach_id
            loop = self._loop
            loop_thread = self._loop_thread
            self._attach_id = None
            self._loop = None
            self._loop_thread = None
            self._server = None
            self._pre_elem = None
            self.running = False
            self.fps = 0.0
        if attach_id is not None:
            GLib.source_remove(attach_id)
        if loop is not None:
            loop.quit()
        if loop_thread is not None and loop_thread.is_alive():
            loop_thread.join(timeout=3.0)
        self._cleanup_loop_h264()

    def set_side(self, side: int) -> None:
        with self._lock:
            self.side = 1 if side == 1 else 0
            if self._pre_elem is not None:
                self._pre_elem.set_property("side", self.side)

    def set_interval(self, interval: int) -> None:
        if interval not in (0, 1, 2):
            raise ValueError("interval must be 0, 1, or 2")
        with self._lock:
            self.interval = interval
            if self._pre_elem is not None:
                self._pre_elem.set_property("interval", self.interval)

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self.running,
                "rtsp_url": f"rtsp://{detect_ip()}:{self.rtsp_port}/hand3d",
                "mode": self.mode,
                "side": "left" if self.side == 1 else "right",
                "interval": self.interval,
                "decoder": self._dec,
                "encoder": self._enc,
                "pose_chain_available": self._pose_available,
                "last_inference_ms": round(self.last_inference_ms, 2),
                "fps": round(self.fps, 1),
                "num_hands": self.num_hands,
            }


def make_handler(ctrl: Hand3DRtspController):
    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, payload: dict[str, Any], code: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/" or self.path == "/index.html":
                html = (STATIC_DIR / "index.html").read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if self.path == "/api/status":
                self._send_json(ctrl.status())
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                body = {}
            if self.path == "/api/start":
                if body.get("mode") in ("standalone", "pose_chain"):
                    ctrl.mode = body["mode"]
                ctrl.start()
                self._send_json(ctrl.status())
                return
            if self.path == "/api/stop":
                ctrl.stop()
                self._send_json(ctrl.status())
                return
            if self.path == "/api/side":
                side = 1 if body.get("side") == "left" else 0
                ctrl.set_side(side)
                self._send_json(ctrl.status())
                return
            if self.path == "/api/interval":
                try:
                    interval = int(body.get("interval", 0))
                    ctrl.set_interval(interval)
                except (TypeError, ValueError) as exc:
                    self._send_json({"error": str(exc)}, code=400)
                    return
                self._send_json(ctrl.status())
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def log_message(self, fmt: str, *args) -> None:
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="OBT-Hand3D GStreamer RTSP Web Demo")
    ap.add_argument("--port", type=int, default=7861)
    ap.add_argument("--rtsp-port", type=int, default=8554)
    ap.add_argument("--model", required=True)
    ap.add_argument("--precision", default="w8a16")
    ap.add_argument("--video", required=True)
    args = ap.parse_args()

    Gst.init(None)
    ctrl = Hand3DRtspController(args.model, args.precision, args.video, args.rtsp_port)
    ctrl.start()

    httpd = ThreadingHTTPServer(("0.0.0.0", args.port), make_handler(ctrl))
    signal.signal(
        signal.SIGTERM,
        lambda *_: threading.Thread(target=httpd.shutdown, daemon=True).start(),
    )
    print(f"OBT-Hand3D GStreamer Web Demo: http://{detect_ip()}:{args.port}/")
    print(f"RTSP stream: {ctrl.status()['rtsp_url']}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        ctrl.stop()
        httpd.server_close()


if __name__ == "__main__":
    main()
