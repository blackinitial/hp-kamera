# Riwayat Perubahan

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan versi mengikuti [Semantic Versioning](https://semver.org/lang/id/).

## [1.1.0] — 2026-12-20

### Ditambahkan

- **Pratinjau kamera langsung di jendela kontrol** (`src/hp_kamera_preview.py`):
  - membaca `HP_Kamera` (v4l2loopback) lewat GStreamer `v4l2src ! videorate ! videoscale ! videoconvert ! appsink` lalu menampilkan frame di `Gtk.Image`;
  - rasio aspek mengikuti format nyata perangkat, letterbox rapi, dan sudut membulat dengan Pillow (fallback `GdkPixbuf` bila Pillow tidak ada);
  - watchdog bus GStreamer + deteksi frame macet dengan restart otomatis, dan penghentian pipeline saat jendela disembunyikan ke tray;
  - degradasi anggun: tanpa GStreamer, area pratinjau menampilkan petunjuk pemasangan tanpa memutus fitur lain.
- **UI v2 yang lebih modern dan beranimasi** (`data/style.css`, `src/hp_kamera_app.py`):
  - tema gelap *deep slate* dengan aksen biru–cyan, panggung pratinjau sinematik, pil **LIVE** berdenyut, bar info model/kamera/resolusi/mode, dan placeholder per keadaan (menunggu, terhubung, dijeda, terkunci, butuh izin, tanpa pratinjau);
  - motion halus: crossfade `Gtk.Stack`, slide `Gtk.Revealer` untuk pil/bar info/bar error, transisi CSS pada tombol/chip/switch, spinner pada tombol utama;
  - **tanpa tombol duplikat**: headerbar kini hanya punya tombol tutup; tombol refresh dan "Sembunyikan ke Panel" dihapus karena polling dan tutup-ke-panel sudah otomatis;
  - kontrol kamera tersegmentasi (Depan/Belakang) dan chip resolusi 2×2 (720p/480p/960p/1080p) menggantikan dropdown, kartu tips mengisi ruang panel kanan, tiga tile info di kiri.
- **Data status lebih akurat**: backend `status --json` menambahkan `stream.active_camera` dan `stream.active_size` (nilai nyata dari proses scrcpy, termasuk hasil fallback); helper `SIZE_PRESETS`, `size_ratio`, `size_preset`, `parse_format_size`, `format_summary`, `state_key`, dan `camera_label` di `src/hp_kamera_ctl.py`.
- **Dokumentasi dependensi pratinjau**: `gir1.2-gstreamer-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-plugins-good`, `python3-pil` (opsional).

### Diubah

- Versi backend `hp-kamera` dan aplikasi menjadi **1.1.0**.
- Ukuran jendela default 900×524 (minimum 800×500) dengan panel kanan 292 px dan tata letak yang memanfaatkan seluruh ruang.
- `make syntax` ikut memeriksa `hp_kamera_preview.py`; `install.sh` memasang modul pratinjau dan memeriksa dependensi GStreamer/Pillow.
- Unit test bertambah menjadi 23 (metadata resolusi, helper format/rasio, `state_key`, label kamera, dan field stream aktif di `derive_state`).

### Diperbaiki

- **Startup kamera HP yang lambat**: batas tunggu `scrcpy` membuka sink v4l2 dinaikkan dari 6 detik menjadi 30 detik sehingga HP yang butuh 5–15 detik membuka kamera tidak lagi dianggap gagal dan dibunuh sebelum sempat streaming.
- **Server scrcpy yatim di HP**: sebelum memulai stream baru, backend kini membunuh proses `com.genymobile.scrcpy.Server` sisa sesi sebelumnya yang masih memegang kamera.

## [1.0.0] — 2026-12-20

Rilis pertama sebagai repositori aplikasi desktop mandiri.

### Ditambahkan

- **Aplikasi panel top bar** (`hp-kamera-app`, GTK 3 + AyatanaAppIndicator3):
  - ikon status simbolik dinamis (aktif, menunggu, mati, peringatan) di top bar GNOME;
  - menu cepat: status, nyala/hentikan kamera, pilih kamera depan/belakang, resolusi (1280×720, 640×480, 1280×960, 1920×1080), mode otomatis, buka panel kontrol, muat ulang, keluar;
  - jendela kontrol dengan kartu status, tombol Mulai/Hentikan, informasi perangkat/koneksi/layar/perangkat virtual, pemilih kamera & resolusi, switch mode otomatis, dan switch jalan saat login;
  - pemantauan status otomatis tiap 2 detik di thread latar, single instance via D-Bus (`id.hpkamera.Control`), opsi `--tray` dan `--version`.
- **Backend `hp-kamera` 1.0.0**:
  - deteksi otomatis HP Android apa pun via USB, alamat Wi-Fi tersimpan (hingga 5), mDNS `_adb`, dan pemindaian subnet port 5555;
  - perpindahan otomatis USB → ADB Wi-Fi saat satu subnet, `hp-kamera wifi on|off`, dan `hp-kamera pair` untuk Android 11+ tanpa kabel;
  - perintah `preset [depan|belakang] [LEBARxTINGGI]` dan `status [--json]` untuk integrasi aplikasi, serta `version`;
  - penanganan layar terkunci (menunggu lalu menyegarkan stream), penanda `paused` saat stream dihentikan manual, validasi PID aman, fallback resolusi, dan dukungan `HP_KAMERA_SERIAL`.
- **Pemasangan**: `install.sh`, `uninstall.sh` (opsi `--purge`), `Makefile` (`install`, `test`, `check`, `run`, `syntax`, `desktop-validate`, `clean`), launcher aplikasi, entri autostart, ikon aplikasi & ikon status simbolik, gaya jendela gelap.
- **Pengujian**: unit test `tests/test_ctl.py` untuk logika presentasi, wrapper backend, dan autostart.
- **Dokumentasi**: `README.md`, `docs/INSTALL.md`, `docs/USAGE.md`, `docs/ARCHITECTURE.md`, `docs/TROUBLESHOOTING.md`, `docs/DEVELOPMENT.md`.

### Catatan

- Membutuhkan scrcpy ≥ 2.0 (disarankan 5.1); paket Ubuntu 1.25 belum mendukung `--video-source=camera`.
- Memerlukan modul kernel `v4l2loopback` dengan perangkat `/dev/video10` berlabel `HP_Kamera`.
