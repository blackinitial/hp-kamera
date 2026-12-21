"""Backend control and presentation helpers for the HP Kamera app.

This module has no GTK dependency so it can be used from tests and CLI tools.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

import hp_kamera_prefs as prefs

APP_ID = "id.hpkamera.Control"
GNOME_EXTENSION_UUID = "hp-kamera@local"
APP_NAME = "HP Kamera"
APP_VERSION = "1.3.1"
AUTOSTART_FILENAME = "hp-kamera-app.desktop"

# (nilai backend, label di UI)
CAMERAS = [
    ("depan", "Depan (selfie)"),
    ("belakang", "Belakang"),
]
SIZES = ["1280x720", "640x480", "1280x960", "1920x1080"]
# Label ringkas untuk chip resolusi di jendela kontrol + rasio aspek frame.
SIZE_PRESETS = {
    "1280x720": {"name": "720p", "tag": "HD · 16:9", "ratio": 16 / 9},
    "640x480": {"name": "480p", "tag": "VGA · 4:3", "ratio": 4 / 3},
    "1280x960": {"name": "960p", "tag": "4:3", "ratio": 4 / 3},
    "1920x1080": {"name": "1080p", "tag": "FHD · 16:9", "ratio": 16 / 9},
}
CAMERA_SHORT = {"depan": "Depan", "belakang": "Belakang"}
CAMERA_LONG = {"depan": "Depan (selfie)", "belakang": "Belakang"}

ICON_ACTIVE = "hp-kamera-active-symbolic"
ICON_IDLE = "hp-kamera-symbolic"
ICON_OFF = "hp-kamera-off-symbolic"
ICON_WARNING = "hp-kamera-warning-symbolic"


class BackendError(RuntimeError):
    """Raised when the hp-kamera backend cannot be located or fails."""


def find_backend() -> str:
    env = os.environ.get("HP_KAMERA_BIN", "").strip()
    if env:
        return env
    found = shutil.which("hp-kamera")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "hp-kamera"
    if local.exists():
        return str(local)
    raise BackendError(
        "Backend 'hp-kamera' tidak ditemukan. Pasang dulu dengan ./install.sh "
        "atau atur variabel HP_KAMERA_BIN."
    )


def autostart_path() -> Path:
    # GNOME membaca autostart dari ~/.config/autostart; jangan ikuti XDG_CONFIG_HOME
    # shell (mis. diarahkan ke ~/.local/share) karena sesi desktop tidak memakainya.
    return Path.home() / ".config" / "autostart" / AUTOSTART_FILENAME


def autostart_enabled() -> bool:
    path = autostart_path()
    if not path.exists():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "X-GNOME-Autostart-enabled":
            return value.strip().lower() not in ("false", "0", "no")
    return True


def _autostart_exec() -> str:
    found = shutil.which("hp-kamera-app")
    if found:
        return f"{shlex.quote(found)} --tray"
    script = Path(__file__).resolve().parent / "hp_kamera_app.py"
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} --tray"


def autostart_contents() -> str:
    return "\n".join(
        [
            "[Desktop Entry]",
            "Type=Application",
            "Name=HP Kamera (Panel)",
            "Comment=Panel kontrol kamera HP di top bar",
            f"Exec={_autostart_exec()}",
            "Icon=hp-kamera",
            "Terminal=false",
            "X-GNOME-Autostart-enabled=true",
            "NoDisplay=true",
            "",
        ]
    )


def set_autostart(enabled: bool) -> None:
    path = autostart_path()
    try:
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(autostart_contents(), encoding="utf-8")
        elif path.exists():
            path.unlink()
    except OSError as exc:
        raise BackendError(f"Gagal mengubah autostart: {exc}") from exc


class BackendController:
    """Thin wrapper around the `hp-kamera` CLI."""

    def __init__(self, binary: Optional[str] = None) -> None:
        self._binary = binary or os.environ.get("HP_KAMERA_BIN", "").strip() or None

    @property
    def binary(self) -> str:
        if not self._binary:
            self._binary = find_backend()
        return self._binary

    def _run(self, args: list[str], timeout: float = 30) -> str:
        try:
            proc = subprocess.run(
                [self.binary, *args],
                text=True,
                capture_output=True,
                timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise BackendError(f"Backend tidak ditemukan: {self.binary}") from exc
        except PermissionError as exc:
            raise BackendError(f"Backend tidak bisa dijalankan: {self.binary}") from exc
        except subprocess.TimeoutExpired as exc:
            raise BackendError("Perintah backend terlalu lama (timeout).") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            raise BackendError(detail or f"Backend gagal (kode {proc.returncode}).")
        return proc.stdout

    def get_status(self) -> dict[str, Any]:
        out = self._run(["status", "--json"], timeout=15)
        try:
            data = json.loads(out)
        except json.JSONDecodeError as exc:
            raise BackendError("Keluaran status backend bukan JSON yang valid.") from exc
        if not isinstance(data, dict):
            raise BackendError("Keluaran status backend tidak dikenali.")
        return data

    def start(self, camera: Optional[str] = None, size: Optional[str] = None) -> str:
        args = ["start"]
        if camera:
            args.append(camera)
        if size:
            args.append(size)
        return self._run(args, timeout=120)

    def stop(self) -> str:
        return self._run(["stop"], timeout=30)

    def preset(self, camera: str, size: str) -> str:
        return self._run(["preset", camera, size], timeout=10)

    def set_auto(self, enabled: bool) -> str:
        return self._run(["auto", "on" if enabled else "off"], timeout=30)

    def pair(self, host: Optional[str], code: str) -> str:
        args = ["pair"]
        if host:
            args.append(host)
        if code:
            args.append(code)
        return self._run(args, timeout=45)


# ---------- presentasi (murni, mudah dites) ----------

def mode_label(mode: Optional[str]) -> str:
    return {"usb": "USB", "wifi": "Wi-Fi"}.get(mode or "", "-")


def auto_status_text(status: dict[str, Any], lang: str = "id") -> str:
    auto = status.get("auto") or {}
    if not auto.get("enabled"):
        return prefs.translate(lang, "Mati")
    if auto.get("paused"):
        return prefs.translate(lang, "Aktif — dijeda (kamera dihentikan)")
    if not auto.get("active"):
        return prefs.translate(lang, "Aktif — layanan tidak berjalan")
    return prefs.translate(lang, "Aktif")


def _split_size(size: Optional[str]) -> Optional[tuple[int, int]]:
    if not size:
        return None
    match = re.match(r"^\s*(\d+)\s*[xX]\s*(\d+)\s*$", size)
    if not match:
        return None
    w, h = int(match.group(1)), int(match.group(2))
    return (w, h) if w > 0 and h > 0 else None


def size_ratio(size: Optional[str]) -> float:
    """Rasio lebar/tinggi untuk ukuran 'LEBARxTINGGI' (default 16:9)."""
    preset = SIZE_PRESETS.get(size or "")
    if preset:
        return float(preset["ratio"])
    dims = _split_size(size)
    if dims:
        return dims[0] / dims[1]
    return 16 / 9


def parse_format_size(fmt: Optional[str]) -> Optional[tuple[int, int]]:
    """Ambil (lebar, tinggi) dari format v4l2 seperti "640/480,'YU12' ..."."""
    if not fmt:
        return None
    match = re.search(r"(\d+)\s*/\s*(\d+)", fmt)
    if not match:
        return None
    w, h = int(match.group(1)), int(match.group(2))
    return (w, h) if w > 0 and h > 0 else None


def format_summary(fmt: Optional[str], lang: str = "id") -> str:
    """Ringkas format v4l2: "640/480,'YU12' (...)" -> "640×480 · YU12"."""
    if not fmt or fmt == "-":
        return prefs.translate(lang, "tidak diketahui")
    match = re.search(r"(\d+)\s*/\s*(\d+)(?:,\s*'([^']+)')?", fmt)
    if not match:
        return fmt.strip()
    text = f"{match.group(1)}×{match.group(2)}"
    if match.group(3):
        text += f" · {match.group(3)}"
    return text


def size_preset(size: Optional[str]) -> dict[str, Any]:
    if size in SIZE_PRESETS:
        return SIZE_PRESETS[size]
    return {"name": size or "-", "tag": "", "ratio": size_ratio(size)}


def camera_label(
    camera: Optional[str], short: bool = False, lang: str = "id"
) -> str:
    table = CAMERA_SHORT if short else CAMERA_LONG
    label = table.get(camera or "", camera or "Depan")
    return prefs.translate(lang, label)


def state_key(view: dict[str, Any]) -> str:
    """Kunci halaman placeholder pratinjau saat kamera tidak aktif."""
    if view.get("active"):
        return "active"
    if view.get("unauthorized"):
        return "unauthorized"
    if view.get("connected") and view.get("locked"):
        return "locked"
    if view.get("connected"):
        return "idle"
    if view.get("paused"):
        return "paused"
    return "waiting"


def device_summary(status: dict[str, Any], lang: str = "id") -> str:
    adb = status.get("adb") or {}
    if adb.get("connected"):
        model = adb.get("model") or "Android"
        serial = adb.get("serial") or ""
        return f"{model} ({serial})" if serial else model
    if adb.get("unauthorized"):
        return prefs.translate(lang, "Terhubung, menunggu izin debugging")
    return prefs.translate(lang, "Tidak terdeteksi")


def derive_state(status: dict[str, Any], lang: str = "id") -> dict[str, Any]:
    """Ubah status JSON backend menjadi state tampilan untuk tray & jendela."""
    adb = status.get("adb") or {}
    stream = status.get("stream") or {}
    auto = status.get("auto") or {}
    device = status.get("device") or {}

    def tr(text: str, **kwargs: Any) -> str:
        return prefs.translate(lang, text, **kwargs)

    connected = bool(adb.get("connected"))
    unauthorized = bool(adb.get("unauthorized"))
    locked = adb.get("locked")
    active = bool(stream.get("active"))
    paused = bool(auto.get("paused"))
    auto_on = bool(auto.get("enabled")) and not paused
    model = adb.get("model") or "HP"
    mode = mode_label(adb.get("mode"))

    if active and locked:
        level, icon = "warning", ICON_WARNING
        title = tr("Layar HP terkunci")
        subtitle = tr(
            "Buka kunci layar HP. Kamera akan disegarkan otomatis setelah terbuka."
        )
    elif active:
        level, icon = "active", ICON_ACTIVE
        title = tr("Kamera aktif")
        subtitle = tr(
            "{model} via {mode} — pilih 'HP_Kamera' di Zoom, Chrome, Meet, atau OBS.",
            model=model,
            mode=mode,
        )
    elif unauthorized:
        level, icon = "warning", ICON_WARNING
        title = tr("Izin debugging diperlukan")
        subtitle = tr("Buka layar HP lalu ketuk 'Izinkan' pada dialog debugging.")
    elif connected and locked:
        level, icon = "warning", ICON_WARNING
        title = tr("Layar HP terkunci")
        subtitle = tr("Buka kunci layar HP agar kamera bisa dipakai.")
    elif connected:
        level, icon = "idle", ICON_IDLE
        title = tr("HP terhubung")
        if auto_on:
            subtitle = tr("{model} via {mode} — kamera akan aktif otomatis.", model=model, mode=mode)
        else:
            subtitle = tr(
                "{model} via {mode} — klik Mulai Kamera untuk mengaktifkan.",
                model=model,
                mode=mode,
            )
    elif paused:
        level, icon = "off", ICON_OFF
        title = tr("Kamera dihentikan")
        subtitle = tr(
            "Mode otomatis dijeda. Klik Mulai Kamera untuk mengaktifkan lagi."
        )
    else:
        level, icon = "off", ICON_OFF
        title = tr("Menunggu HP")
        if auto_on:
            subtitle = tr(
                "Sambungkan HP lewat USB atau Wi-Fi (jaringan sama). Kamera aktif otomatis."
            )
        else:
            subtitle = tr(
                "Sambungkan HP lewat USB atau Wi-Fi, lalu klik Mulai Kamera."
            )

    fmt = device.get("format") or "-"
    active_camera = stream.get("active_camera") or stream.get("camera") or "depan"
    active_size = stream.get("active_size") or stream.get("size") or "1280x720"
    fmt_dims = parse_format_size(fmt)
    if fmt_dims:
        frame_ratio = fmt_dims[0] / fmt_dims[1]
    else:
        frame_ratio = size_ratio(active_size)
    return {
        "level": level,
        "icon": icon,
        "title": title,
        "subtitle": subtitle,
        "active": active,
        "connected": connected,
        "unauthorized": unauthorized,
        "locked": locked,
        "paused": paused,
        "auto_enabled": bool(auto.get("enabled")),
        "auto_active": bool(auto.get("active")),
        "camera": stream.get("camera") or "depan",
        "size": stream.get("size") or "1280x720",
        "active_camera": active_camera,
        "active_size": active_size,
        "frame_ratio": frame_ratio,
        "format": fmt,
        "device_path": device.get("path") or "-",
        "device_exists": bool(device.get("exists")),
        "device_label": device.get("label") or "HP_Kamera",
        "mode": mode,
        "model": model,
        "serial": adb.get("serial") or "",
        "known_wifi": adb.get("known_wifi") or [],
    }
