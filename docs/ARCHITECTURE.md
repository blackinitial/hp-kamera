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
              |                                                       |
      hp_kamera_ctl.py (tanpa GTK)                          /dev/video10 "HP_Kamera"
      - BackendController                                          ^   |
      - derive_state / SIZE_PRESETS / format helpers               |   | v4l2src
      - autostart helpers                              Zoom / Chrome /   v
                                                       OBS / SSCASN   hp_kamera_preview.py
                                                                      (GStreamer appsink ->
                                                                       Pillow/GdkPixbuf ->
                                                                       Gtk.Image)
```

## 1. Backend: `bin/hp-kamera`

Skrip bash mandiri (tanpa dependensi Python kecuali untuk scanner LAN & keluaran JSON) yang menjadi satu-satunya pemilik logika perangkat.

### Tanggung jawab

- **Konfigurasi**: `VERSION`, `DEV` (`HP_KAMERA_DEV`, default `/dev/video10`), `STATE_DIR` (`${XDG_STATE_HOME:-~/.local/state}/hp-kamera`), `SCRCPY` (`HP_KAMERA_SCRCPY` → `~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy` → `PATH`).
- **Deteksi HP** (`pick_serial` / `adb_online`): ADB USB, daftar alamat Wi-Fi tersimpan (`wifi_addr`, maksimal 5), mDNS `_adb-tls-connect`, lalu pemindaian subnet port 5555 (scanner Python ber-thread dengan fallback bash). Bisa memilih perangkat lewat `HP_KAMERA_SERIAL`.
- **Pindah otomatis ke Wi-Fi**: bila perangkat USB melaporkan IP `wlan0`/`wlan`/`swlan` yang satu subnet dengan PC, backend menjalankan `adb connect ip:5555` lalu memakai jalur nirkabel (kecuali `prefer_wifi`/`no_auto_wifi` dimatikan lewat `hp-kamera wifi off`).
- **Streaming**: menjalankan `scrcpy -s <serial> --video-source=camera --camera-id=... --camera-size=... --camera-fps=30 --v4l2-sink=$DEV --no-audio --no-control ...` di latar, menyimpan PID ke `scrcpy.pid` dan log ke `scrcpy.log`. Bitrate Wi-Fi 4M, kabel mengikuti bawaan scrcpy. Backend menunggu hingga **30 detik** (150 × 0,2 dtk) sampai `scrcpy` benar-benar membuka sink v4l2, karena membuka kamera HP bisa memakan 5–15 detik terutama lewat Wi-Fi.
- **Penanganan keadaan**: menunggu layar terkunci (`UNLOCK_WAIT`) dan menandai `started_locked` agar daemon menyegarkan stream setelah layar dibuka; memaksa berhenti aplikasi kamera bawaan yang berebut kamera; **membunuh server `com.genymobile.scrcpy.Server` yatim** di HP yang masih memegang kamera dari sesi sebelumnya; menekan tombol HOME; fallback ukuran 640×480/1280×720 bila ukuran tidak didukung; validasi PID lewat `/proc/$pid/cmdline` agar tidak membunuh proses lain.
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
  "version": "1.1.0",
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
    "pids": [12345],
    "camera": "depan",
    "size": "1280x720",
    "active_camera": "depan",
    "active_size": "640x480"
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
- `stream.camera` / `stream.size` adalah pilihan tersimpan; `stream.active_camera` / `stream.active_size` adalah nilai nyata dari command line proses scrcpy yang sedang berjalan (bisa berbeda bila terjadi fallback ukuran).

## 2. Lapisan kontrol aplikasi: `src/hp_kamera_ctl.py`

Modul Python murni (tanpa `gi`) agar mudah diuji dan dipakai ulang:

- `BackendController` — memanggil biner backend lewat `subprocess.run`, menerjemahkan semua kegagalan (tidak ditemukan, timeout, exit code ≠ 0, JSON rusak) menjadi `BackendError` berpesan bahasa Indonesia. Method: `get_status`, `start`, `stop`, `preset`, `set_auto`, `pair`.
- `find_backend()` — mencari `HP_KAMERA_BIN`, lalu `shutil.which("hp-kamera")`, lalu `~/.local/bin/hp-kamera`.
- `derive_state(status)` — mengubah JSON mentah menjadi model tampilan: `level` (`active`/`idle`/`warning`/`off`), nama ikon, judul, subjudul, bendera, kamera, ukuran, `active_camera`, `active_size`, `frame_ratio` (dari format v4l2 nyata bila ada), dan label perangkat.
- `SIZE_PRESETS`, `size_ratio()`, `size_preset()` — metadata chip resolusi (nama, tag, rasio aspek).
- `parse_format_size()`, `format_summary()` — membaca format v4l2 (`640/480,'YU12' ...`) menjadi dimensi dan teks ringkas `640×480 · YU12`.
- `state_key()`, `camera_label()` — kunci halaman placeholder pratinjau dan label kamera pendek/panjang.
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
- **Jendela kontrol (UI v2)**: tema gelap *deep slate* (`data/style.css`), headerbar dengan judul dua baris dan **hanya tombol tutup** (`decoration_layout ":close"`). Kolom kiri berisi `Gtk.Overlay` panggung pratinjau (`Gtk.Stack` crossfade placeholder ↔ menyambungkan ↔ video), pil status LIVE/warning, bar info model/kamera/resolusi/mode, satu tombol utama Mulai/Hentikan (dengan spinner), dan tiga tile info. Kolom kanan berisi kontrol tersegmentasi kamera, chip resolusi 2×2, switch mode otomatis & autostart, kartu tips yang mengisi ruang secara fleksibel, serta footer format & versi. Tidak ada tombol refresh/hide duplikat — polling berjalan otomatis tiap 2 detik dan menutup jendela = menyembunyikan ke panel.
- **Motion**: crossfade `Gtk.Stack`, `Gtk.Revealer` slide untuk pil/bar info/bar error, titik LIVE berdenyut via `GLib.timeout_add(55 ms)`, transisi CSS untuk hover/checked/switch, dan spinner pada tombol utama.
- **Sinkronisasi pratinjau**: `_apply_preview()` hanya menyalakan `CameraFeed` saat stream aktif **dan** jendela terlihat; menyembunyikan jendela menghentikan pipeline agar `/dev/video10` tidak terus dibaca saat di tray.
- **Threading**: semua panggilan CLI dan polling berjalan di thread daemon; hasil kembali ke main loop lewat `GLib.idle_add`. Polling tiap 2 detik dilewati selama aksi (`busy`) berlangsung. Guard `_updating` mencegah sinyal `toggled`/`changed` dari pembaruan UI memicu aksi balik.
- **Aksi pengguna**:
  - Stream: `controller.start(camera, size)` / `controller.stop()`.
  - Ganti kamera/resolusi: `controller.preset(camera, size)`, lalu bila stream aktif `controller.start(camera, size)`.
  - Mode otomatis: `controller.set_auto(enabled)`.
  - Autostart: `ctl.set_autostart(enabled)` langsung di proses.
- **Presenter ikon top bar**: `IconName`, `Title`, `IconAccessibleDesc` diperbarui setiap polling melalui `set_icon_full` / `set_title`; ikon aktif/menunggu/mati/peringatan dipilih oleh `derive_state`.

## 4. Modul pratinjau: `src/hp_kamera_preview.py`

- `CameraFeed(Gtk.Image)` membaca perangkat loopback lewat pipeline GStreamer:

  ```text
  v4l2src device=/dev/video10 ! videorate ! video/x-raw,framerate=15/1
    ! videoscale ! videoconvert ! video/x-raw,format=RGB,width=640,height=360,pixel-aspect-ratio=1/1
    ! appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false
  ```

- `new-sample` berjalan di thread streaming GStreamer; data frame disalin lalu dijadwalkan ke main thread lewat `GLib.idle_add` dengan nomor sesi (frame dari pipeline lama diabaikan).
- Di main thread frame diproses menjadi `GdkPixbuf` ukuran alokasi widget: dengan Pillow (`python3-pil`) frame di-*letterbox* sesuai rasio format sumber dan diberi sudut membulat; tanpa Pillow memakai `GdkPixbuf.scale_simple` biasa. Cache mask sudut dibatasi 8 ukuran.
- **Watchdog**: tiap 350 ms memeriksa bus GStreamer (`ERROR`/`EOS`) dan mendeteksi frame macet > 2,4 dtk; pipeline dihentikan dan dijadwalkan ulang tiap 700 ms selama stream aktif. Ini menangani saat `scrcpy` memulai ulang kamera setelah ganti resolusi/kamera.
- **Status**: `idle` → `connecting` → `live`; `unavailable` bila modul GStreamer tidak bisa diimpor. Perubahan state memicu callback yang memperbarui pil dan halaman pratinjau.
- **Degradasi anggun**: impor `gi`/GStreamer dibungkus `try`; jika tidak tersedia, modul tetap bisa diimpor dan jendela menampilkan petunjuk paket. Tidak memerlukan `python3-gi-cairo` karena tidak ada gambar Cairo kustom dari Python.

## 5. Pemasangan dan integrasi desktop

`install.sh` menyalin backend, kode aplikasi (`hp_kamera_app.py`, `hp_kamera_ctl.py`, `hp_kamera_preview.py` — flat di `~/.local/lib/hp-kamera/` karena saling mengimpor dari direktori yang sama dan mencari `data/` di direktorinya), `style.css`, ikon, launcher `.desktop` dengan `Exec` absolut, serta berkas autostart. Wrapper `hp-kamera-app` memanggil `/usr/bin/python3` agar tidak bergantung pada `PATH` sesi desktop. Skrip juga memeriksa ketersediaan GStreamer + plugin dan Pillow sebagai peringatan (bukan kegagalan).

Karena memakai AppIndicator (StatusNotifierItem), ikon muncul di top bar melalui ekstensi `ubuntu-appindicators@ubuntu.com` dan `org.kde.StatusNotifierWatcher` milik GNOME Shell — tanpa perlu ekstensi GNOME kustom atau restart shell.
