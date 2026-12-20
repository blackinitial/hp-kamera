"""Pratinjau langsung kamera virtual (v4l2loopback) untuk jendela HP Kamera.

Modul ini membaca frame dari perangkat loopback (default /dev/video10) memakai
GStreamer + appsink, lalu menampilkannya di Gtk.Image. Pemrosesan frame
(penskalalan + sudut membulat) memakai Pillow bila ada, dengan fallback ke
GdkPixbuf biasa. Jika GStreamer tidak tersedia, modul tetap bisa diimpor dan
melaporkan `unavailable` sehingga jendela menampilkan petunjuk pemasangan.
"""
from __future__ import annotations

import time
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk  # noqa: E402

import hp_kamera_ctl as ctl  # noqa: E402

try:
    from PIL import Image, ImageDraw  # type: ignore[import-not-found]

    _PIL_READY = True
except Exception:  # pragma: no cover - Pillow opsional
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    _PIL_READY = False

try:
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst  # noqa: E402

    Gst.init(None)
    _GST_READY = True
except Exception:  # pragma: no cover - tergantung paket sistem
    Gst = None  # type: ignore[assignment]
    _GST_READY = False

PREVIEW_WIDTH = 640
PREVIEW_HEIGHT = 360
PREVIEW_FPS = 15
STALL_SECONDS = 2.4
RETRY_MS = 700
WATCH_MS = 350
CORNER_RADIUS = 18
_FRAME_BYTES = PREVIEW_WIDTH * PREVIEW_HEIGHT * 3
_BG = (9, 11, 16)


def preview_available() -> bool:
    """True bila GStreamer siap dipakai untuk pratinjau."""
    return _GST_READY


class CameraFeed(Gtk.Image):
    """Widget video yang memutar frame /dev/video10 secara langsung.

    `on_state(state)` dipanggil di main thread dengan salah satu nilai:
    "idle", "connecting", "live", "unavailable".
    """

    def __init__(
        self,
        on_state: Optional[Callable[[str], None]] = None,
        device: str = "/dev/video10",
    ) -> None:
        super().__init__()
        self._on_state = on_state
        self._device = device
        self._want_active = False
        self._state = "idle"
        self._aspect = 16 / 9
        self._pipeline = None
        self._sink = None
        self._session = 0
        self._raw: Optional[bytes] = None
        self._last_frame = 0.0
        self._started_at = 0.0
        self._retry_source = 0
        self._watch_source = 0
        self._alloc = (0, 0)
        self._mask_cache: dict[tuple[int, int], object] = {}

        self.set_halign(Gtk.Align.FILL)
        self.set_valign(Gtk.Align.FILL)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.connect("size-allocate", self._on_allocate)
        self.connect("destroy", self._on_destroy)
        self.show()

    # ---------- API publik ----------

    @property
    def state(self) -> str:
        return self._state

    def set_stream(
        self,
        active: bool,
        device: Optional[str] = None,
        size: Optional[str] = None,
        ratio: Optional[float] = None,
    ) -> None:
        """Nyalakan/hentikan pratinjau mengikuti status stream backend."""
        device_changed = bool(device and device != self._device)
        if device:
            self._device = device
        if ratio:
            new_aspect = float(ratio)
        elif size:
            new_aspect = ctl.size_ratio(size)
        else:
            new_aspect = self._aspect
        aspect_changed = abs(new_aspect - self._aspect) > 1e-6
        self._aspect = new_aspect

        if not active:
            self._want_active = False
            self._session += 1
            self._cancel_retry()
            self._stop_watchdog()
            self._stop_pipeline()
            self._clear_frame()
            self._set_state("idle")
            return

        if not _GST_READY:
            self._set_state("unavailable")
            return

        self._want_active = True
        self._ensure_watchdog()
        if device_changed or (aspect_changed and self._raw is not None):
            self._restart_pipeline()
            return
        if self._pipeline is None and not self._retry_source:
            self._start_pipeline()

    def stop(self) -> None:
        self._want_active = False
        self._session += 1
        self._cancel_retry()
        self._stop_watchdog()
        self._stop_pipeline()
        self._clear_frame()
        self._set_state("idle")

    def _clear_frame(self) -> None:
        self._raw = None
        self.set_from_pixbuf(None)

    # ---------- pipeline GStreamer ----------

    def _start_pipeline(self) -> None:
        self._cancel_retry()
        if not self._want_active or self._pipeline is not None:
            return
        self._session += 1
        self._started_at = time.monotonic()
        self._last_frame = 0.0
        self._set_state("connecting")

        desc = (
            f"v4l2src device={self._device} ! videorate ! "
            f"video/x-raw,framerate={PREVIEW_FPS}/1 ! videoscale ! videoconvert ! "
            f"video/x-raw,format=RGB,width={PREVIEW_WIDTH},height={PREVIEW_HEIGHT},"
            "pixel-aspect-ratio=1/1 ! "
            "appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false"
        )
        try:
            pipeline = Gst.parse_launch(desc)
        except GLib.Error:
            self._schedule_retry()
            return
        sink = pipeline.get_by_name("sink")
        if sink is None:
            self._schedule_retry()
            return
        sink.connect("new-sample", self._on_new_sample)
        self._pipeline = pipeline
        self._sink = sink
        pipeline.set_state(Gst.State.PLAYING)

    def _stop_pipeline(self) -> None:
        pipeline, self._pipeline = self._pipeline, None
        sink, self._sink = self._sink, None
        if sink is not None:
            try:
                sink.disconnect_by_func(self._on_new_sample)
            except (TypeError, RuntimeError):
                pass
        if pipeline is not None:
            try:
                pipeline.set_state(Gst.State.NULL)
            except Exception:  # pragma: no cover - GStreamer sudah dibersihkan
                pass

    def _on_new_sample(self, sink) -> "Gst.FlowReturn":
        # Dipanggil dari thread streaming GStreamer.
        try:
            sample = sink.emit("pull-sample")
            if sample is None:
                return Gst.FlowReturn.OK
            buf = sample.get_buffer()
            ok, info = buf.map(Gst.MapFlags.READ)
            if not ok:
                return Gst.FlowReturn.OK
            try:
                data = bytes(info.data)
            finally:
                buf.unmap(info)
        except Exception:
            return Gst.FlowReturn.OK
        if len(data) == _FRAME_BYTES and self._want_active:
            GLib.idle_add(self._apply_frame, self._session, data)
        return Gst.FlowReturn.OK

    def _apply_frame(self, session: int, data: bytes) -> bool:
        if session != self._session or not self._want_active:
            return False
        self._raw = data
        self._last_frame = time.monotonic()
        self._render()
        self._set_state("live")
        return False

    # ---------- pemantauan & retry ----------

    def _ensure_watchdog(self) -> None:
        if not self._watch_source:
            self._watch_source = GLib.timeout_add(WATCH_MS, self._watchdog)

    def _stop_watchdog(self) -> None:
        if self._watch_source:
            GLib.source_remove(self._watch_source)
            self._watch_source = 0

    def _watchdog(self) -> bool:
        if not self._want_active:
            self._watch_source = 0
            return False
        if self._pipeline is not None:
            bus = self._pipeline.get_bus()
            if bus is not None:
                msg = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
                if msg is not None:
                    self._restart_pipeline()
                    return True
            now = time.monotonic()
            reference = self._last_frame if self._last_frame else self._started_at
            limit = STALL_SECONDS + (0.0 if self._state == "live" else 0.6)
            if now - reference > limit:
                self._restart_pipeline()
        return True

    def _restart_pipeline(self) -> None:
        if not self._want_active:
            return
        self._session += 1
        self._stop_pipeline()
        self._clear_frame()
        self._set_state("connecting")
        self._schedule_retry()

    def _schedule_retry(self) -> None:
        if self._retry_source or not self._want_active:
            return
        self._retry_source = GLib.timeout_add(RETRY_MS, self._retry_cb)

    def _cancel_retry(self) -> None:
        if self._retry_source:
            GLib.source_remove(self._retry_source)
            self._retry_source = 0

    def _retry_cb(self) -> bool:
        self._retry_source = 0
        if self._want_active and self._pipeline is None:
            self._start_pipeline()
        return False

    def _set_state(self, state: str) -> None:
        if state == self._state:
            return
        self._state = state
        if self._on_state is not None:
            try:
                self._on_state(state)
            except Exception:  # pragma: no cover - jangan sampai mematikan pipeline
                pass

    def _on_destroy(self, *_args) -> None:
        self.stop()

    # ---------- penggambaran ----------

    def _on_allocate(self, _widget, allocation) -> None:
        size = (allocation.width, allocation.height)
        if size == self._alloc:
            return
        self._alloc = size
        if self._raw is not None:
            self._render()

    def _corner_mask(self, width: int, height: int):
        key = (width, height)
        mask = self._mask_cache.get(key)
        if mask is None:
            radius = max(0, min(CORNER_RADIUS, width // 2 - 1, height // 2 - 1))
            mask = Image.new("L", (width, height), 255)
            if radius > 0:
                mask = Image.new("L", (width, height), 0)
                ImageDraw.Draw(mask).rounded_rectangle(
                    [0, 0, width - 1, height - 1], radius=radius, fill=255
                )
            if len(self._mask_cache) > 8:
                self._mask_cache.clear()
            self._mask_cache[key] = mask
        return mask

    def _render(self) -> None:
        raw = self._raw
        width, height = self._alloc
        if raw is None or width < 2 or height < 2:
            return
        aspect = self._aspect if self._aspect > 0 else 16 / 9

        if width / height > aspect:
            dest_h = float(height)
            dest_w = dest_h * aspect
        else:
            dest_w = float(width)
            dest_h = dest_w / aspect
        dw = max(1, int(round(dest_w)))
        dh = max(1, int(round(dest_h)))
        ox = (width - dw) // 2
        oy = (height - dh) // 2

        if _PIL_READY:
            src = Image.frombuffer(
                "RGB", (PREVIEW_WIDTH, PREVIEW_HEIGHT), raw, "raw", "RGB", 0, 1
            )
            canvas = Image.new("RGBA", (width, height), (*_BG, 255))
            resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
            frame = src.resize((dw, dh), resample)
            canvas.paste(frame, (ox, oy))
            canvas.putalpha(self._corner_mask(width, height))
            data = canvas.tobytes()
            stride = width * 4
            has_alpha = True
        else:
            pix = GdkPixbuf.Pixbuf.new_from_bytes(
                GLib.Bytes.new(raw),
                GdkPixbuf.Colorspace.RGB,
                False,
                8,
                PREVIEW_WIDTH,
                PREVIEW_HEIGHT,
                PREVIEW_WIDTH * 3,
            )
            scaled = pix.scale_simple(dw, dh, GdkPixbuf.InterpType.BILINEAR)
            if scaled is None:
                return
            data = bytes(scaled.get_pixels())
            stride = scaled.get_rowstride()
            has_alpha = scaled.get_has_alpha()
            width, height = dw, dh

        pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(
            GLib.Bytes.new(data),
            GdkPixbuf.Colorspace.RGB,
            has_alpha,
            8,
            width,
            height,
            stride,
        )
        self.set_from_pixbuf(pixbuf)
