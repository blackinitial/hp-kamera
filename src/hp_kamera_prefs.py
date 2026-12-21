"""Preferensi pengguna HP Kamera (tema & bahasa) + terjemahan ringan ID/EN.

Modul ini murni Python (tanpa GTK) agar bisa dipakai aplikasi, backend
presentasi (hp_kamera_ctl), dan diuji terpisah. Berkas disimpan di
~/.config/hp-kamera/prefs.json — jalur yang sama dibaca ekstensi GNOME.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

DEFAULT_PREFS = {"theme": "dark", "lang": "id"}
THEMES = ("dark", "light")
LANGS = ("id", "en")


def prefs_path() -> Path:
    # Sama seperti autostart: jangan ikuti XDG_CONFIG_HOME shell yang bisa
    # berbeda dari sesi desktop pengguna.
    return Path.home() / ".config" / "hp-kamera" / "prefs.json"


def load_prefs(path: Optional[Path] = None) -> dict[str, str]:
    target = path or prefs_path()
    data = dict(DEFAULT_PREFS)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return data
    if isinstance(raw, dict):
        if raw.get("theme") in THEMES:
            data["theme"] = str(raw["theme"])
        if raw.get("lang") in LANGS:
            data["lang"] = str(raw["lang"])
    return data


def save_prefs(
    theme: Optional[str] = None,
    lang: Optional[str] = None,
    path: Optional[Path] = None,
) -> dict[str, str]:
    target = path or prefs_path()
    data = load_prefs(target)
    if theme in THEMES:
        data["theme"] = theme
    if lang in LANGS:
        data["lang"] = lang
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(target)
    except OSError:
        pass
    return data


# Terjemahan Inggris untuk setiap teks UI (kunci = teks Indonesia asli).
EN: dict[str, str] = {
    # status / derive_state
    "Menunggu HP": "Waiting for phone",
    "Sambungkan HP lewat USB atau Wi-Fi.": "Connect your phone via USB or Wi-Fi.",
    "Sambungkan HP lewat USB atau Wi-Fi, lalu klik Mulai Kamera.": "Connect your phone via USB or Wi-Fi, then click Start Camera.",
    "Sambungkan HP lewat USB atau Wi-Fi (jaringan sama). Kamera aktif otomatis.": "Connect your phone via USB or Wi-Fi (same network). Camera starts automatically.",
    "HP terhubung": "Phone connected",
    "Kamera siap dinyalakan.": "Camera is ready to start.",
    "Kamera aktif": "Camera active",
    "{model} via {mode} — pilih 'HP_Kamera' di Zoom, Chrome, Meet, atau OBS.": "{model} via {mode} — choose 'HP_Kamera' in Zoom, Chrome, Meet, or OBS.",
    "{model} via {mode} — kamera akan aktif otomatis.": "{model} via {mode} — camera starts automatically.",
    "{model} via {mode} — klik Mulai Kamera untuk mengaktifkan.": "{model} via {mode} — click Start Camera to activate.",
    "Kamera dihentikan": "Camera stopped",
    "Mode otomatis dijeda.": "Auto mode is paused.",
    "Mode otomatis dijeda. Klik Mulai Kamera untuk mengaktifkan lagi.": "Auto mode is paused. Click Start Camera to resume.",
    "Layar HP terkunci": "Phone screen locked",
    "Buka kunci layar HP agar kamera bisa dipakai.": "Unlock the phone screen so the camera can be used.",
    "Buka kunci layar HP. Kamera akan disegarkan otomatis setelah terbuka.": "Unlock the phone screen. The camera refreshes automatically once unlocked.",
    "Izin debugging diperlukan": "Debugging permission needed",
    "Ketuk Izinkan pada dialog debugging di HP.": "Tap Allow on the debugging dialog on your phone.",
    "Buka layar HP lalu ketuk 'Izinkan' pada dialog debugging.": "Wake your phone and tap 'Allow' on the debugging dialog.",
    "Pratinjau tidak tersedia": "Preview unavailable",
    "Pasang GStreamer (gstreamer1.0-gtk3, gir1.2-gstreamer-1.0) untuk melihat pratinjau kamera.": "Install GStreamer (gstreamer1.0-gtk3, gir1.2-gstreamer-1.0) to see the camera preview.",
    "Terhubung, menunggu izin debugging": "Connected, waiting for debugging permission",
    "Tidak terdeteksi": "Not detected",
    "Mati": "Off",
    "Aktif": "On",
    "Aktif — dijeda (kamera dihentikan)": "On — paused (camera stopped)",
    "Aktif — layanan tidak berjalan": "On — service not running",
    "tidak diketahui": "unknown",
    # panel top bar / tray
    "Kamera menyala": "Camera on",
    "Kamera": "Camera",
    "Resolusi": "Resolution",
    "Mode otomatis (deteksi HP)": "Auto mode (detect phone)",
    "Panel Kontrol\u2026": "Control Panel\u2026",
    "Muat ulang status": "Reload status",
    "Keluar dari Panel": "Quit Panel",
    "Keluar": "Quit",
    # kamera
    "Depan (selfie)": "Front (selfie)",
    "Depan": "Front",
    "Belakang": "Back",
    # jendela
    "Menyiapkan panel\u2026": "Preparing panel\u2026",
    "Kamera aktif \u00b7 {model}": "Camera active \u00b7 {model}",
    "Menyambungkan pratinjau\u2026": "Connecting preview\u2026",
    "Membaca kamera virtual HP_Kamera": "Reading the HP_Kamera virtual camera",
    "{size} piksel": "{size} pixels",
    "LAYAR TERKUNCI": "SCREEN LOCKED",
    "TANPA PRATINJAU": "NO PREVIEW",
    "MENYAMBUNGKAN": "CONNECTING",
    # tombol & aksi
    "Mulai Kamera": "Start Camera",
    "Hentikan Kamera": "Stop Camera",
    "Menyalakan kamera": "Starting camera",
    "Menghentikan kamera": "Stopping camera",
    "Menerapkan kamera": "Applying camera",
    "Menyimpan pilihan": "Saving choice",
    "Mengaktifkan mode otomatis": "Enabling auto mode",
    "Mematikan mode otomatis": "Disabling auto mode",
    "Gagal membaca status backend.": "Failed to read backend status.",
    # panel samping
    "KAMERA": "CAMERA",
    "RESOLUSI": "RESOLUTION",
    "Mode otomatis": "Auto mode",
    "Aktifkan kamera begitu HP tersambung.": "Start the camera as soon as the phone connects.",
    "Jalankan saat login": "Run at login",
    "Ikon panel muncul otomatis setelah login.": "The panel pill appears automatically after login.",
    "Pakai di aplikasi": "Use in apps",
    "Pilih kamera HP_Kamera di Zoom, Meet, atau browser.": "Choose the HP_Kamera camera in Zoom, Meet, or your browser.",
    "Format {summary}": "Format {summary}",
    # tile informasi
    "KONEKSI": "CONNECTION",
    "LAYAR HP": "PHONE SCREEN",
    "KAMERA VIRTUAL": "VIRTUAL CAMERA",
    "Terkunci": "Locked",
    "Terbuka": "Unlocked",
    "Buka kunci layar HP": "Unlock the phone screen",
    "Siap dipakai": "Ready to use",
    "Butuh izin": "Needs permission",
    "Ketuk Izinkan di HP": "Tap Allow on phone",
    "Menunggu izin debugging": "Waiting for debugging permission",
    "Belum terhubung": "Not connected",
    "Belum dimuat": "Not loaded",
    # tooltip & tombol header
    "Mode terang": "Light mode",
    "Mode gelap": "Dark mode",
    "Bahasa: Indonesia (klik untuk English)": "Language: Indonesian (click for English)",
    "Language: English (click for Indonesian)": "Language: English (click for Indonesian)",
    "Keluar dari aplikasi": "Quit the application",
    # island extension
    "Siap": "Ready",
    "Periksa": "Check",
    "Mulai kamera": "Start camera",
    "Hentikan kamera": "Stop camera",
    "Menyalakan\u2026": "Starting\u2026",
    "Menghentikan\u2026": "Stopping\u2026",
    "Menerapkan\u2026": "Applying\u2026",
    "Menyimpan\u2026": "Saving\u2026",
    "Panel": "Panel",
    "Buka kunci layar HP untuk melanjutkan": "Unlock the phone screen to continue",
    "Ketuk Izinkan pada dialog di HP": "Tap Allow on the dialog on your phone",
    "siap dipakai": "ready to use",
    "Mode otomatis dijeda": "Auto mode paused",
    "Sambungkan HP lewat USB atau Wi-Fi": "Connect your phone via USB or Wi-Fi",
    "Izin debugging": "Debugging permission",
    "KUNCI": "LOCKED",
    "IZIN": "PERM",
    "SIAP": "READY",
    "JEDA": "PAUSED",
    "Keluar aplikasi": "Quit app",
    "English": "English",
    "Bahasa Indonesia": "Bahasa Indonesia",
    "Kamera depan": "Front camera",
    "Kamera belakang": "Back camera",
}


def translate(lang: str, text: str, **kwargs: Any) -> str:
    """Terjemahkan teks Indonesia ke bahasa terpilih; placeholder format opsional."""
    out = EN.get(text, text) if lang == "en" else text
    if kwargs:
        try:
            out = out.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            pass
    return out
