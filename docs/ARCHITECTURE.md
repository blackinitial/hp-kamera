# Arsitektur

HP Kamera terdiri dari dua lapisan yang terpisah jelas:

```text
+------------------------------+     subprocess (CLI)      +------------------------------+
|  hp_kamera_app.py (GTK 3)    |  ---------------------->  |  hp-kamera (bash backend)     |
|  - AppIndicator top bar      |  status --json / start /  |  - deteksi ADB (USB/Wi-Fi)    |
|  - Jendela kontrol           |  stop / preset / auto     |  - scrcpy -> v4l2loopback     |
|  - Polling status 2 detik    |  <----------------------  |  - daemon systemd --user      |
+------------------------------+     stdout / exit code    +------------------------------+
              |                                                       |
      hp_kamera_ctl.py (tanpa GTK)                          /dev/video10 "HP_Kamera"
      - BackendController                                          ^
      - derive_state / mode_label / auto_status_text               |
      - autostart helpers                              Zoom / Chrome / OBS / SSCASN
```

## 1. Backend: `bin/hp-kamera`

Skrip bash mandiri (tanpa dependensi Python kecuali untuk scanner LAN & keluaran JSON) yang menjadi satu-satunya pemilik logika perangkat.

### Tanggung jawab

- **Konfigurasi**: `VERSION`, `DEV` (`HP_KAMERA_DEV`, default `/dev/video10`), `STATE_DIR` (`${XDG_STATE_HOME:-~/.local/state}/hp-kamera`), `SCRCPY` (`HP_KAMERA_SCRCPY` → `~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy` → `PATH`).
- **Deteksi HP** (`pick_serial` / `adb_online`): ADB USB, daftar alamat Wi-Fi tersimpan (`wifi_addr`, maksimal 5), mDNS `_adb-tls-connect`, lalu pemindaian subnet port 5555 (scanner Python ber-thread dengan fallback bash). Bisa memilih perangkat lewat `HP_KAMERA_SERIAL`.
- **Pindah otomatis ke Wi-Fi**: bila perangkat USB melaporkan IP `wlan0`/`wlan`/`swlan` yang satu subnet dengan PC, backend menjalankan `adb connect ip:5555` lalu memakai jalur nirkabel (kecuali `prefer_wifi`/`no_auto_wifi` dimatikan lewat `hp-kamera wifi off`).
- **Streaming**: menjalankan `scrcpy -s <serial> --video-source=camera --camera-id=... --camera-size=... --camera-fps=30 --v4l2-sink=$DEV --no-audio --no-control ...` di latar, menyimpan PID ke `scrcpy.pid` dan log ke `scrcpy.log`. Bitrate Wi-Fi 4M, kabel mengikuti bawaan scrcpy.
- **Penanganan keadaan**: menunggu layar terkunci (`UNLOCK_WAIT`) dan menandai `started_locked` agar daemon menyegarkan stream setelah layar dibuka; memaksa berhenti aplikasi kamera bawaan yang berebut kamera; menekan tombol HOME; fallback ukuran 640×480/1280×720 bila ukuran tidak didukung; validasi PID lewat `/proc/$pid/cmdline` agar tidak membunuh proses lain.
- **Mode otomatis**: `hp-kamera auto on` menulis `~/.config/systemd/user/hp-kamera-auto.service` (menjalankan `hp-kamera daemon`), lalu enable + restart. Daemon mengulang deteksi dan menyalakan stream bila belum aktif; `paused` mencegahnya menyalakan ulang setelah `hp-kamera stop`.
- **Antarmuka mesin**: `hp-kamera status --json` mengeluarkan satu objek JSON untuk aplikasi.

### Perintah

`start`, `stop`, `auto`, `wifi`, `pair`, `preset`, `status [--json]`, `version`, `daemon` (internal).

### Berkas state (`~/.local/state/hp-kamera/`)

| Berkas | Isi |
|---|---|
| `last_args` | `"kamera ukuran"` pilihan terakhir, mis. `depan 1280x720` |
| `wifi_addr` | Daftar alamat ADB nirkabel yang dikenal |
| `prefer_wifi`, `no_auto_wifi` | Penanda perilaku perpindahan USB ↔ Wi-Fi |
| `paused` | Ada berarti daemon tidak boleh menyalakan stream |
| `orig_timeout` | Nilai `screen_off_timeout` asli HP sebelum diubah |
| `started_locked` | Penanda stream dimulai saat layar terkunci |
| `scrcpy.pid`, `scrcpy.log` | PID dan log proses scrcpy |
| `daemon.log` | Log daemon mode otomatis |

### Format `hp-kamera status --json`

```json
{
  "version": "1.0.0",
  "device": {
    "path": "/dev/video10",
    "label": "HP_Kamera",
    "exists": true,
    "format": "1280/720,'YU12'"
  },
  "adb": {
    "connected": true,
    "unauthorized": false,
    "serial": "192.168.43.129:5555",
    "mode": "wifi",
    "model": "Infinix X6853",
    "locked": false,
    "known_wifi": ["192.168.43.129:5555"]
  },
  "stream": {
    "active": true,
    "pids": ["12345"],
    "camera": "depan",
    "size": "1280x720"
  },
  "auto": {
    "service": "hp-kamera-auto.service",
    "enabled": true,
    "active": true,
    "paused": false
  },
  "state_dir": "/home/user/.local/state/hp-kamera",
  "log_file": "/home/user/.local/state/hp-kamera/scrcpy.log"
}
```

- `adb.mode`: `usb`, `wifi`, atau `none`.
- `adb.locked`: `true`/`false` saat terhubung, `null` bila tidak terhubung.
- `device.exists` dan `device.format` berasal dari `v4l2-ctl -d $DEV --get-fmt-video`.
- `stream.active` dihitung dari PID scrcpy yang benar-benar hidup.

## 2. Lapisan kontrol aplikasi: `src/hp_kamera_ctl.py`

Modul Python murni (tanpa `gi`) agar mudah diuji dan dipakai ulang:

- `BackendController` — memanggil biner backend lewat `subprocess.run`, menerjemahkan semua kegagalan (tidak ditemukan, timeout, exit code ≠ 0, JSON rusak) menjadi `BackendError` berpesan bahasa Indonesia. Method: `get_status`, `start`, `stop`, `preset`, `set_auto`, `pair`.
- `find_backend()` — mencari `HP_KAMERA_BIN`, lalu `shutil.which("hp-kamera")`, lalu `~/.local/bin/hp-kamera`.
- `derive_state(status)` — mengubah JSON mentah menjadi model tampilan: `level` (`active`/`idle`/`warning`/`off`), nama ikon, judul, subjudul, bendera, kamera, ukuran, dan label perangkat.
- `mode_label`, `auto_status_text`, `device_summary` — helper teks.
- `autostart_path()`, `autostart_enabled()`, `set_autostart()` — membaca/menulis `~/.config/autostart/hp-kamera-app.desktop`.

Prioritas tampilan `derive_state`:

1. stream aktif + layar terkunci → peringatan `Layar HP terkunci`
2. stream aktif → `Kamera aktif`
3. perangkat ADB belum diizinkan → peringatan `Izin debugging diperlukan`
4. terhubung + terkunci → peringatan
5. terhubung → `HP terhubung` (teks menyesuaikan mode otomatis)
6. dijeda → `Kamera dihentikan`
7. selain itu → `Menunggu HP`

## 3. Aplikasi desktop: `src/hp_kamera_app.py`

- `HPKameraApplication(Gtk.Application)` dengan `application_id="id.hpkamera.Control"` — **single instance**; menjalankan ulang tanpa `--tray` memunculkan jendela yang sudah ada.
- Opsi: `--tray` (mulai tanpa menampilkan jendela; dipakai autostart) dan `--version`.
- `hold()` dipanggil saat startup agar aplikasi tetap hidup ketika jendela disembunyikan. `delete-event` jendela diubah menjadi `hide()`.
- **AppIndicator** (`AyatanaAppIndicator3.Indicator`, id `hp-kamera`) memakai ikon simbolik dari `data/icons/hicolor/scalable/status/` yang ditambahkan ke `Gtk.IconTheme` lewat `append_search_path`. Menu dibangun dari `Gtk.Menu` (item status nonaktif, check item stream, radio item kamera & resolusi, check item mode otomatis, aksi panel/refresh/keluar).
- **Jendela kontrol**: headerbar, kartu status, tombol utama, kartu informasi, kartu preferensi, footer. Gaya diatur `data/style.css` dengan tema gelap yang serasi Yaru Dark.
- **Threading**: semua panggilan CLI dan polling berjalan di thread daemon; hasil kembali ke main loop lewat `GLib.idle_add`. Polling tiap 2 detik dilewati selama aksi (`busy`) berlangsung. Guard `_updating` mencegah sinyal `toggled`/`changed` dari pembaruan UI memicu aksi balik.
- **Aksi pengguna**:
  - Stream: `controller.start(camera, size)` / `controller.stop()`.
  - Ganti kamera/resolusi: `controller.preset(camera, size)`, lalu bila stream aktif `controller.start(camera, size)`.
  - Mode otomatis: `controller.set_auto(enabled)`.
  - Autostart: `ctl.set_autostart(enabled)` langsung di proses.
- **Presenter ikon top bar**: `IconName`, `Title`, `IconAccessibleDesc` diperbarui setiap polling melalui `set_icon_full` / `set_title`; ikon aktif/menunggu/mati/peringatan dipilih oleh `derive_state`.

## 4. Pemasangan dan integrasi desktop

`install.sh` menyalin backend, kode aplikasi (flat di `~/.local/lib/hp-kamera/` karena `hp_kamera_app.py` mengimpor `hp_kamera_ctl` dari direktori yang sama dan mencari `data/` di direktorinya), `style.css`, ikon, launcher `.desktop` dengan `Exec` absolut, serta berkas autostart. Wrapper `hp-kamera-app` memanggil `/usr/bin/python3` agar tidak bergantung pada `PATH` sesi desktop.

Karena memakai AppIndicator (StatusNotifierItem), ikon muncul di top bar melalui ekstensi `ubuntu-appindicators@ubuntu.com` dan `org.kde.StatusNotifierWatcher` milik GNOME Shell — tanpa perlu ekstensi GNOME kustom atau restart shell.
