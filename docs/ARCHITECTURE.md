# Arsitektur

HP Kamera terdiri dari tiga lapisan yang terpisah jelas:

```text
+--------------------------------+  CLI hp-kamera (subprocess)  +------------------------------+
| extension/ (GJS, GNOME Shell)  | ---------------------------> | hp-kamera (bash backend)     |
|  hp-kamera@local               |  status --json / start /     | - deteksi ADB (USB/Wi-Fi)    |
|  - pil island di top bar       |  stop / preset / auto        | - scrcpy -> v4l2loopback     |
|  - popup menu island           | <--------------------------- | - daemon systemd --user      |
+--------------------------------+      stdout / exit code       +------------------------------+
         | penanda cache (island-active / island-hidden)                  |
         v                                                               |
+--------------------------------+                                       |
| hp_kamera_app.py (GTK 3)       |  status/start/stop/preset/auto        |
|  - jendela kontrol + pratinjau | -------------------------------------+
|  - AppIndicator cadangan       |                                       |
|  - polling 2 dtk + cek penanda |                                       v
+--------------------------------+                            /dev/video10 "HP_Kamera"
         |                                                                ^   |
         | hp_kamera_ctl.py (tanpa GTK)                       Zoom / Chrome / OBS
         | BackendController / derive_state                           |   | v4l2src
         v                                                            |   v
   presentasi & pengujian                                   hp_kamera_preview.py
                                                            (GStreamer appsink -> Pillow/GdkPixbuf -> Gtk.Image)
```

Top bar hanya punya **satu** kontrol HP Kamera: ekstensi island bila aktif, atau AppIndicator cadangan bila ekstensi belum/tidak termuat. Ekstensi berkomunikasi ke backend lewat CLI `hp-kamera` (tanpa API D-Bus kustom) dan membuka jendela kontrol dengan menjalankan `hp-kamera-app`.

## 1. Backend: `bin/hp-kamera`

Skrip bash mandiri (tanpa dependensi Python kecuali untuk scanner LAN & keluaran JSON) yang menjadi satu-satunya pemilik logika perangkat.

### Tanggung jawab

- **Konfigurasi**: `VERSION`, `DEV` (`HP_KAMERA_DEV`, default `/dev/video10`), `STATE_DIR` (`${XDG_STATE_HOME:-~/.local/state}/hp-kamera`), `SCRCPY` (`HP_KAMERA_SCRCPY` → `~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy` → `PATH`).
- **Deteksi HP** (`pick_serial` / `adb_online`): ADB USB, daftar alamat Wi-Fi tersimpan (`wifi_addr`, maksimal 5), mDNS `_adb-tls-connect`, lalu pemindaian subnet port 5555 (scanner Python ber-thread dengan fallback bash). Bisa memilih perangkat lewat `HP_KAMERA_SERIAL`.
- **Pindah otomatis ke Wi-Fi**: bila perangkat USB melaporkan IP `wlan0`/`wlan`/`swlan` yang satu subnet dengan PC, backend menjalankan `adb connect ip:5555` lalu memakai jalur nirkabel (kecuali `prefer_wifi`/`no_auto_wifi` dimatikan lewat `hp-kamera wifi off`).
- **Streaming**: menjalankan `stdbuf -oL -eL scrcpy -s <serial> --video-source=camera --camera-id=... --camera-size=... --camera-fps=30 --v4l2-sink=$DEV --no-window --no-audio --no-control ...` di latar, menyimpan PID ke `scrcpy.pid` dan log ke `scrcpy.log`. `--no-window --no-audio` mencegah jendela scrcpy muncul di desktop, sedangkan `stdbuf -oL -eL` membuat log baris-per-baris terbaca benar sehingga backend tidak salah mengira sink gagal dan tidak mematikan-menyalakan kamera berulang. Bitrate Wi-Fi 4M, kabel mengikuti bawaan scrcpy. Backend menunggu hingga **30 detik** (150 × 0,2 dtk) sampai `scrcpy` benar-benar membuka sink v4l2, karena membuka kamera HP bisa memakan 5–15 detik terutama lewat Wi-Fi. `stop` menunggu proses berhenti maksimal 1 dtk sebelum `SIGKILL`.
- **Persiapan bangunkan HP cepat**: `phone_wake_prep` menggabungkan `settings put global stay_on_while_plugged_in 7`, pemeriksaan status wake, dan `wm dismiss-keyguard` dalam satu putaran ADB; `stay_awake_on`/`stay_awake_off` masing-masing menulis setting sekali. Sebelum `scrcpy` dimulai, `free_phone_camera` hanya mereset aplikasi kamera bawaan bila kamera belum dipegang proses milik backend.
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
  "version": "1.3.1",
  "device": {
    "path": "/dev/video10",
    "label": "HP_Kamera",
    "exists": true,
    "format": "1280/720,'YU12'"
  },
  "adb": {
    "connected": true,
    "unauthorized": false,
    "serial": "192.168.1.50:5555",
    "mode": "wifi",
    "model": "Pixel 7",
    "locked": false,
    "known_wifi": ["192.168.1.50:5555"]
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
- `BackendController.start(camera, size)` selalu memanggil `hp-kamera start [kamera] [ukuran]` dalam satu proses; `cmd_start` di backend sudah menulis `last_args`, jadi pemanggil tidak perlu `preset` terpisah saat stream aktif.

### Preferensi bersama: `src/hp_kamera_prefs.py`

Modul murni tanpa `gi` yang dipakai aplikasi dan unit test (ekstensi GNOME membaca/menulis berkas JSON yang sama lewat GJS):

- `prefs_path()` — selalu `~/.config/hp-kamera/prefs.json` (tidak terpengaruh `XDG_CONFIG_HOME`).
- `load_prefs()` / `save_prefs(theme=..., lang=...)` — membaca dengan fallback aman (`dark`, `id`) bila berkas belum ada/rusak/nilai tidak valid; menulis atomik via berkas sementara + `os.replace`.
- `EN` — kamus terjemahan Indonesia → Inggris untuk label, status, tooltip, dan menu.
- `translate(lang, text, **kwargs)` — mengembalikan teks Indonesia (`id`) atau terjemahan `EN` (`en`), mendukung placeholder format (`{size}`, `{model}`, dst.).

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
- Opsi: `--tray` (mulai tanpa menampilkan jendela; dipakai autostart), `--version`, dan `--quit` (menghentikan instance yang berjalan; dipakai tombol keluar di island/tray). Opsi `--quit` ditangani di `do_command_line` sebelum menampilkan jendela.
- `hold()` dipanggil saat startup agar aplikasi tetap hidup ketika jendela disembunyikan. `delete-event` jendela diubah menjadi `hide()`.
- **Identitas proses**: `main()` memanggil `GLib.set_prgname("hp-kamera")`, `GLib.set_application_name("HP Kamera")`, dan `Gdk.set_program_class("hp-kamera")`; launcher memakai `StartupWMClass=hp-kamera` sehingga app_id Wayland/WM_CLASS X11 cocok dengan `hp-kamera.desktop` dan dock menampilkan ikon/nama **HP Kamera**.
- **Panel top bar (satu kontrol)**: `_build_indicator()` selalu membangun `Gtk.Menu`, lalu `_ensure_indicator()` membuat `AyatanaAppIndicator3.Indicator` (id `hp-kamera`) **hanya bila** `_shell_extension_enabled()` false. Fungsi itu memeriksa mtime `~/.cache/hp-kamera/island-active` (heartbeat dari ekstensi tiap polling; dianggap aktif bila umur ≤ 8 dtk); `_poll_tick()` memanggil `_ensure_indicator()` tiap 2 detik sehingga saat island muncul ikon AppIndicator di-`PASSIVE`-kan (disembunyikan oleh ekstensi Ubuntu AppIndicators), dan saat island hilang/penanda basi objek yang sama di-`ACTIVE`-kan lagi tanpa membuat item duplikat. Tidak perlu logout untuk berpindah mode setelah keduanya berjalan.
- **AppIndicator cadangan** memakai ikon simbolik dari `data/icons/hicolor/scalable/status/` yang ditambahkan ke `Gtk.IconTheme` lewat `append_search_path`. Menu dibangun dari `Gtk.Menu` (item status nonaktif, check item stream, radio item kamera & resolusi, check item mode otomatis, aksi panel/refresh/keluar).
- **Jendela kontrol (UI v2.1)**: tema gelap *deep slate* + varian terang (`window.hp-window.light`), sudut membulat penuh di keempat sisi lewat node `decoration` (`border-radius: 18px`; node `window` sengaja tidak diberi radius agar tidak muncul celah hitam di bawah headerbar), headerbar `18px 18px 0 0` dengan judul dua baris dan tombol **Keluar aplikasi** (ikon daya), **Bahasa** (`ID`/`EN`), **Tema** (matahari/bulan), serta **tutup** (`×` → sembunyikan ke panel). Kolom kiri berisi `Gtk.Box.preview-stage` (bergaya latar gradien gelap, border, dan radius) yang membungkus `Gtk.Overlay` berisi `Gtk.Stack` crossfade placeholder ↔ menyambungkan ↔ video, pil status LIVE/warning, bar info model/kamera/resolusi/mode, satu tombol utama Mulai/Hentikan (dengan spinner), dan tiga tile info. Kolom kanan berisi kontrol tersegmentasi kamera, chip resolusi 2×2, switch mode otomatis & autostart, kartu tips yang mengisi ruang secara fleksibel, serta footer format & versi. Tidak ada tombol refresh/hide duplikat — polling berjalan otomatis tiap 2 detik dan menutup jendela = menyembunyikan ke panel.
- **Preferensi tema & bahasa di aplikasi**: `self.theme` (`dark`/`light`) dan `self.lang` (`id`/`en`) dimuat dari `prefs.load_prefs()` saat startup. `_apply_theme()` menambah/menghapus kelas `.light` di jendela dan mengganti ikon/tooltip tombol tema; `_apply_language()` mendaftar ulang semua label/tooltip statis lewat `_tr()`/`_tip()`, memperbarui tombol kamera, item tray, placeholder, dan tombol `ID`/`EN`. `_poll_tick()` memanggil `_sync_prefs_from_disk()` yang membandingkan mtime `prefs.json` sehingga perubahan dari island ikut diterapkan tanpa restart. Tombol tema/bahasa di aplikasi menyimpan prefs lewat `prefs.save_prefs()`.
- **Motion**: crossfade `Gtk.Stack`, `Gtk.Revealer` slide untuk pil/bar info/bar error, titik LIVE berdenyut via `GLib.timeout_add(55 ms)`, transisi CSS untuk hover/checked/switch, dan spinner pada tombol utama.
- **Sinkronisasi pratinjau**: `_apply_preview()` hanya menyalakan `CameraFeed` saat stream aktif **dan** jendela terlihat; menyembunyikan jendela menghentikan pipeline agar `/dev/video10` tidak terus dibaca saat di tray.
- **Threading**: semua panggilan CLI dan polling berjalan di thread daemon; hasil kembali ke main loop lewat `GLib.idle_add`. Polling tiap 2 detik dilewati selama aksi (`busy`) berlangsung. Guard `_updating` mencegah sinyal `toggled`/`changed` dari pembaruan UI memicu aksi balik.
- **Aksi pengguna**:
  - Stream: `controller.start(camera, size)` / `controller.stop()`.
  - Ganti kamera/resolusi: bila stream aktif langsung `controller.start(camera, size)` (satu perintah, tanpa `preset` terpisah); bila tidak aktif cukup `controller.preset(camera, size)`.
  - Mode otomatis: `controller.set_auto(enabled)`.
  - Autostart: `ctl.set_autostart(enabled)` langsung di proses.
  - Keluar: `quit_app()` menulis penanda `island-hidden`, menghentikan `CameraFeed`, melepas ikon panel, lalu `self.quit()`. `do_command_line` tanpa `--quit` menghapus penanda itu sehingga island tampil lagi saat aplikasi dibuka.
- **Presenter ikon panel cadangan**: `IconName`, `Title`, `IconAccessibleDesc` diperbarui setiap polling melalui `set_icon_full` / `set_title`; ikon aktif/menunggu/mati/peringatan dipilih oleh `derive_state`. Jika island sudah aktif sejak awal, `self.indicator` tetap `None` sehingga pembaruan ikon dilewati; bila indikator pernah dibuat, objek yang sama hanya diubah ke status PASSIVE.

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

## 5. Ekstensi island GNOME Shell: `extension/`

Ekstensi GJS (`uuid: hp-kamera@local`, `shell-version: 46–50`) yang menjadi UI top bar utama:

- `metadata.json` — identitas ekstensi.
- `extension.js` — `HPKameraIsland` membangun `PanelMenu.Button` berisi pil (`St.BoxLayout`) dengan ikon `camera-web-symbolic`, label status, dan titik denyut; popup menu `PopupMenu.PopupMenu` berisi header status (dengan tombol tema), tombol aksi, segmen kamera, grid chip resolusi, switch mode otomatis, serta footer berisi tombol bahasa dan **Keluar aplikasi** (`hp-kamera-app --quit`).
- `stylesheet.css` — tema gelap dan terang ala Isle (`.hp-kamera-panel.light`, `.hp-kamera-menu.light`): permukaan kaca, radius 20 px, garis tipis, aksen biru–cyan, gradien tombol utama/stop, animasi CSS transition; inset konten seragam 6 px dan aturan padding item menu dibatasi ke `.hp-kamera-menu` agar presisi; label pil dan badge diberi `min-width` agar tidak terpotong saat top bar sempit.
- **Data & aksi** — polling `hp-kamera status --json` tiap 2,5 dtk dan saat menu dibuka lewat `Gio.Subprocess`; aksi `start <kamera> <ukuran>`, `stop`, `preset <kamera> <ukuran>` (hanya saat stream tidak aktif), dan `auto on|off`; saat aktif, ganti kamera/resolusi langsung satu perintah `start`; tombol **Panel** menjalankan `hp-kamera-app`.
- **Pilihan optimistis & antrean** — `_desiredCamera`/`_desiredSize` menyimpan pilihan pengguna, `_queued` mengantrikan klik yang masuk saat aksi masih berjalan, dan `_activeOverride` mencegah hasil polling lama menimpa pilihan baru selama stream dimulai ulang. `_finishBusy()` memproses antrean sebelum polling konfirmasi, sehingga memilih kamera belakang lalu resolusi tidak pernah melompat kembali ke kamera depan.
- **Tema & bahasa di island** — tombol tema di header menu dan tombol bahasa di footer membaca/menulis `~/.config/hp-kamera/prefs.json` (format sama dengan aplikasi) lalu menerapkan kelas `.light` dan menerjemahkan ulang label lewat tabel `EN` di `extension.js`. Polling berkala juga membaca perubahan prefs dari aplikasi sehingga island dan jendela tetap sinkron. Tombol **Keluar aplikasi**/`Quit app` menulis `~/.cache/hp-kamera/island-hidden`, menyembunyikan tombol panel, lalu menjalankan `hp-kamera-app --quit`; polling membaca penanda itu sehingga tombol daya header/tray/CLI ikut menyembunyikan pil, dan menghapusnya kembali saat aplikasi dibuka.
- **Status ringkas** — label pil dan warna mengikuti `derive_state` versi JS: `LIVE` (aktif), `Siap`/`Ready` (terhubung), `Periksa`/`Check` (terkunci/izin), `Kamera` (menunggu/jeda); badge header memakai `LIVE`/`SIAP`/`KUNCI`/`IZIN`/`JEDA`/`OFF` (bahasa Inggris: `LIVE`/`READY`/`LOCKED`/`PERM`/`PAUSED`/`OFF`).
- **Penanda aktif** — `enable()` menulis `~/.cache/hp-kamera/island-active` dan tiap polling memperbarui mtime-nya (heartbeat); `disable()` menghapusnya. Aplikasi GTK memakai penanda ini untuk memilih island vs AppIndicator. Penanda `~/.cache/hp-kamera/island-hidden` menyembunyikan pil (`button.visible = false`) selama aplikasi ditutup lewat aksi keluar dan pil muncul lagi saat penanda dihapus.
- Tanpa API D-Bus kustom; kegagalan CLI ditangani lewat `try/catch` + `logError` tanpa mematikan Shell.

## 6. Pemasangan dan integrasi desktop

`install.sh` menyalin backend, kode aplikasi (`hp_kamera_app.py`, `hp_kamera_ctl.py`, `hp_kamera_prefs.py`, `hp_kamera_preview.py` — flat di `~/.local/lib/hp-kamera/` karena saling mengimpor dari direktori yang sama dan mencari `data/` di direktori itu), `style.css`, ikon, satu launcher `.desktop` dengan `Exec` absolut dan `StartupWMClass=hp-kamera`, berkas autostart, serta ekstensi ke `~/.local/share/gnome-shell/extensions/hp-kamera@local`. Launcher lama `hp-kamera-start.desktop` / `hp-kamera-stop.desktop` dihapus. Wrapper `hp-kamera-app` memanggil `/usr/bin/python3` agar tidak bergantung pada `PATH` sesi desktop. Skrip juga memeriksa ketersediaan GStreamer + plugin dan Pillow sebagai peringatan (bukan kegagalan).

Karena GNOME Shell yang sedang berjalan tidak memindai folder ekstensi baru, `install.sh` mendaftarkan `hp-kamera@local` langsung ke `org.gnome.shell enabled-extensions` (lalu mencoba `gnome-extensions enable`) dan mengingatkan untuk logout/login sekali. Sebelum login berikutnya, aplikasi tetap memakai AppIndicator cadangan; setelahnya island termuat dan AppIndicator otomatis di-PASSIVE-kan (tersembunyi). `uninstall.sh` menonaktifkan/menghapus ekstensi, menghapus UUID dari daftar enabled, dan membersihkan penanda cache.
