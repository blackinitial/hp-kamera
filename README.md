# HP Kamera

[![Versi](https://img.shields.io/badge/versi-1.3.1-2563eb.svg)](CHANGELOG.md)
[![Platform](https://img.shields.io/badge/platform-Ubuntu%2024.04-e95420.svg)](#kompatibilitas)
[![GNOME Shell](https://img.shields.io/badge/GNOME%20Shell-46--50-4f46e5.svg)](#kompatibilitas)
[![Lisensi](https://img.shields.io/badge/lisensi-MIT-16a34a.svg)](LICENSE)

HP Kamera mengubah HP Android menjadi **kamera eksternal (webcam)** di Ubuntu lewat USB atau Wi-Fi. Video dari kamera HP dikirim dengan `scrcpy` ke perangkat virtual `v4l2loopback` bernama **`HP_Kamera`**, lalu dikendalikan dari **island kamera modern di panel top bar GNOME** dan jendela kontrol GTK yang ringkas.

Dirancang agar terasa seperti aplikasi desktop sungguhan: satu launcher, satu kontrol di top bar, status langsung, tema terang/gelap, bahasa Indonesia/English, dan dukungan situs yang meminta kamera depan seperti **SSCASN BKN**.

## Fitur utama

- **Deteksi otomatis HP apa pun** — mencari lewat USB, alamat Wi-Fi tersimpan, mDNS, dan pemindaian port ADB `5555`. Bisa berganti-ganti HP tanpa mengikat merek atau serial.
- **USB atau nirkabel** — otomatis pindah ke ADB Wi-Fi bila HP dan PC satu jaringan, atau pasangkan tanpa kabel lewat `hp-kamera pair` (Android 11+).
- **Island di top bar GNOME** — pil kaca dengan status HP/kamera, titik `LIVE` berdenyut, menu cepat (mulai/hentikan kamera, kamera depan/belakang, resolusi, mode otomatis), tombol tema, bahasa, buka Panel Kontrol, dan keluar aplikasi.
- **Jendela kontrol modern** — pratinjau langsung `HP_Kamera`, placeholder informatif saat kamera belum aktif, kontrol kamera/resolusi, switch mode otomatis & autostart, serta sudut membulat di tema gelap maupun terang.
- **Mode otomatis (systemd user)** — begitu HP terdeteksi, kamera langsung dinyalakan dan disegarkan sendiri setelah layar HP dibuka.
- **Ganti kamera/resolusi cepat** — pilihan dikirim dalam satu perintah sehingga tidak kembali ke kamera sebelumnya; jendela `scrcpy` tidak muncul di desktop.
- **Satu kontrol, satu launcher** — ekstensi island menggantikan ikon AppIndicator saat aktif (tanpa ikon ganda), dan hanya ada satu entri **HP Kamera** di menu aplikasi.

## Kompatibilitas

- Diuji di **Ubuntu 24.04 (GNOME 46 Wayland)**. Ekstensi island menargetkan **GNOME Shell 46–50**.
- Kamera virtual `HP_Kamera` dikenali Zoom, Google Chrome/Chromium, Firefox, Google Meet, OBS Studio, dan situs yang memakai `getUserMedia`.
- Bila ekstensi island belum/tidak aktif, aplikasi otomatis memakai **AppIndicator** sebagai cadangan (butuh ekstensi *AppIndicator and KStatusNotifierItem Support*).

## Prasyarat

```bash
sudo apt update
sudo apt install -y \
  python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  python3-pil \
  android-tools-adb v4l2loopback-dkms v4l2loopback-utils \
  xdg-utils
```

- **`scrcpy` ≥ 2.0** (disarankan 5.1). Paket `scrcpy` 1.25 di Ubuntu 24.04 belum mendukung `--video-source=camera`.
- Modul kernel **`v4l2loopback`** dengan perangkat `/dev/video10` berlabel `HP_Kamera`.
- Tidak wajib logout untuk memakai backend; ekstensi island baru dimuat GNOME Shell setelah logout/login pertama kali.

Panduan lengkap dependensi, `scrcpy`, dan konfigurasi `v4l2loopback`: [docs/INSTALL.md](docs/INSTALL.md).

## Instalasi

Pastikan prasyarat di atas — termasuk `scrcpy` dan perangkat `/dev/video10` — sudah siap (langkah lengkapnya di [docs/INSTALL.md](docs/INSTALL.md)), lalu pasang untuk pengguna saat ini:

```bash
git clone https://github.com/blackinitial/hp-kamera.git
cd hp-kamera
./install.sh
```

Skrip memasang untuk pengguna saat ini (tanpa sudo):

| Komponen | Lokasi |
|---|---|
| Backend CLI | `~/.local/bin/hp-kamera` |
| Aplikasi panel | `~/.local/bin/hp-kamera-app` dan `~/.local/lib/hp-kamera/` |
| Launcher aplikasi | `~/.local/share/applications/hp-kamera.desktop` (plus salinan di `~/Desktop` bila folder ada) |
| Ekstensi island GNOME | `~/.local/share/gnome-shell/extensions/hp-kamera@local/` |
| Autostart panel | `~/.config/autostart/hp-kamera-app.desktop` |
| Ikon | `~/.local/share/icons/hicolor/scalable/` |

Setelah terpasang, **logout lalu login sekali** agar ekstensi island dimuat GNOME Shell. Setelah itu panel muncul otomatis saat login, atau jalankan sekarang:

```bash
hp-kamera-app --tray &
```

Selama ekstensi belum dimuat, AppIndicator cadangan tampil otomatis sehingga tetap hanya ada satu kontrol HP Kamera di top bar.

Mencabut pemasangan: `./uninstall.sh` (tambahkan `--purge` untuk menghapus state/log di `~/.local/state/hp-kamera`). Modul `v4l2loopback` dan konfigurasi `/etc` tidak diubah.

## Pemakaian singkat

1. Aktifkan **USB debugging** (atau **Debugging nirkabel**) di HP, lalu sambungkan ke PC.
2. Klik pil **island kamera** di top bar, pilih kamera dan resolusi, lalu klik **Mulai kamera** — atau biarkan **Mode otomatis** menyalakannya.
3. Klik **Panel** untuk membuka jendela kontrol dengan pratinjau kamera langsung.
4. Di Zoom, Chrome, Meet, atau situs lain, pilih kamera bernama **`HP_Kamera`**.
5. Jangan kunci layar HP selama kamera dipakai; izin debugging USB harus diizinkan.

Perintah CLI yang sering dipakai:

```bash
hp-kamera start              # deteksi HP & mulai (default: kamera depan 1280x720)
hp-kamera start belakang     # kamera belakang
hp-kamera stop               # hentikan stream
hp-kamera status             # status HP, koneksi, stream, mode otomatis
hp-kamera auto on            # aktifkan mode otomatis
hp-kamera-app                # buka jendela kontrol
hp-kamera-app --quit         # tutup aplikasi panel (stream kamera tetap jalan)
```

Panduan menu, jendela kontrol, mode otomatis, Wi-Fi, dan SSCASN: [docs/USAGE.md](docs/USAGE.md).

## Struktur repositori

```text
bin/hp-kamera                     Backend CLI (bash)
src/hp_kamera_ctl.py              Wrapper backend + logika presentasi (tanpa GTK)
src/hp_kamera_prefs.py            Preferensi tema/bahasa + kamus terjemahan ID/EN
src/hp_kamera_preview.py          Pratinjau GStreamer → Gtk.Image
src/hp_kamera_app.py              Aplikasi GTK 3 + AppIndicator cadangan
extension/                        Ekstensi island GNOME Shell (hp-kamera@local)
data/                             CSS jendela, ikon, launcher, autostart
tests/                            Unit test Python
docs/                             Dokumentasi pengguna & pengembang
install.sh / uninstall.sh         Pemasangan & pencabutan
Makefile                          Target check, test, run, install
```

## Dokumentasi

- [docs/INSTALL.md](docs/INSTALL.md) — dependensi, `scrcpy`, `v4l2loopback`, instalasi, variabel lingkungan.
- [docs/USAGE.md](docs/USAGE.md) — menu island, jendela kontrol, mode otomatis, Wi-Fi, SSCASN, perintah CLI.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — komponen, alur data, berkas state, format JSON status.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — solusi masalah umum.
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — menjalankan dari sumber, pengujian, konvensi kode, rilis.
- [CHANGELOG.md](CHANGELOG.md) — riwayat perubahan.

## Berkontribusi

Laporan bug dan pull request sangat diterima lewat [GitHub Issues](https://github.com/blackinitial/hp-kamera/issues) dan pull request. Sebelum mengirim perubahan, jalankan `make check` dan uji sintaks ekstensi dengan `cp extension/extension.js /tmp/extension.mjs && node --check /tmp/extension.mjs`. Pesan UI dan dokumentasi menggunakan bahasa Indonesia; istilah teknis boleh memakai bahasa Inggris.

## Lisensi

MIT — lihat [LICENSE](LICENSE).
