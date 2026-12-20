# Riwayat Perubahan

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan versi mengikuti [Semantic Versioning](https://semver.org/lang/id/).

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
