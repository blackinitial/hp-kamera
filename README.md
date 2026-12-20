# HP Kamera

Pakai HP Android apa pun sebagai **kamera eksternal (webcam)** di Ubuntu lewat USB atau Wi-Fi, lalu kendalikan dari **ikon di panel top bar** GNOME.

HP Kamera menggabungkan:

- **`hp-kamera`** — backend CLI (bash) untuk mendeteksi HP otomatis via ADB, menjalankan `scrcpy --video-source=camera`, dan mengalirkan video ke kamera virtual `v4l2loopback` berlabel **`HP_Kamera`**.
- **`hp-kamera-app`** — aplikasi desktop GTK 3 + AyatanaAppIndicator3: ikon status di top bar, menu cepat, dan jendela kontrol.

Kamera virtual `HP_Kamera` langsung dikenali Zoom, Google Chrome/Chromium, Firefox, Google Meet, OBS Studio, dan situs web yang memakai `getUserMedia` — termasuk **SSCASN BKN** (`daftar-sscasn.bkn.go.id`) untuk swafoto.

---

## Fitur

- **Deteksi otomatis HP apa pun** — tidak terikat merek/serial. Mencari lewat USB, alamat Wi-Fi tersimpan, mDNS `_adb`, dan pemindaian port `5555` di jaringan lokal.
- **USB atau nirkabel** — otomatis pindah ke ADB Wi-Fi bila HP dan PC berada di jaringan yang sama, atau pasangkan tanpa kabel sekalipun lewat `hp-kamera pair` (Android 11+).
- **Mode otomatis (systemd user)** — begitu HP tersambung saat layar terbuka, kamera langsung menyala tanpa klik apa pun.
- **Panel top bar** — status HP, tombol nyala/hentikan kamera, pilihan kamera depan/belakang, resolusi, mode otomatis, dan buka panel kontrol.
- **Pratinjau langsung kamera** — jendela kontrol menampilkan feed kamera aktif dari `HP_Kamera` (GStreamer → `appsink`) dengan pil status **LIVE** yang berdenyut, info model/kamera/resolusi, dan placeholder animatif saat kamera belum/tidak aktif. Pratinjau otomatis berhenti saat jendela disembunyikan ke panel.
- **Jendela kontrol modern** — tema gelap *deep slate*, pemilih kamera tersegmentasi, chip resolusi 2×2, tile informasi, satu tombol utama Mulai/Hentikan, tanpa tombol duplikat; transisi halus (crossfade pratinjau, slide bar info/error, spinner tombol).
- **Tahan masalah umum** — layar terkunci (menunggu lalu menyegarkan stream otomatis), izin debugging belum diberikan, HP reboot memutus ADB TCP, resolusi yang tidak didukung.
- **Bisa berganti-ganti HP** — backend memilih perangkat ADB yang tersedia; `HP_KAMERA_SERIAL` untuk memilih tertentu bila ada lebih dari satu.

## Prasyarat singkat

- Ubuntu 24.04 (GNOME 46 Wayland) atau distro GNOME lain dengan ekstensi *Ubuntu AppIndicators* / dukungan AppIndicator.
- `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-ayatanaappindicator3-0.1`
- `gir1.2-gstreamer-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-plugins-good` (pratinjau langsung; tanpa ini jendela tetap berfungsi dengan petunjuk pemasangan)
- `python3-pil` (opsional — sudut pratinjau membulat)
- `adb` (`android-tools-adb`), `v4l2-ctl` (`v4l2loopback-utils`), modul kernel `v4l2loopback-dkms`
- `scrcpy` **≥ 2.0** (disarankan 5.1; dukungan `--video-source=camera` belum ada di paket Ubuntu 1.25)

Detail lengkap ada di [docs/INSTALL.md](docs/INSTALL.md).

## Instalasi cepat

```bash
cd ~/Documents/hp-kamera-ubuntu
./install.sh
```

Skrip memasang (untuk pengguna saat ini, tanpa sudo):

| Komponen | Lokasi |
|---|---|
| Backend CLI | `~/.local/bin/hp-kamera` |
| Aplikasi panel | `~/.local/bin/hp-kamera-app` dan `~/.local/lib/hp-kamera/` |
| Launcher aplikasi | `~/.local/share/applications/hp-kamera.desktop` (+ salinan di `~/Desktop` bila ada) |
| Autostart panel | `~/.config/autostart/hp-kamera-app.desktop` |
| Ikon | `~/.local/share/icons/hicolor/scalable/` |

Setelah terpasang:

```bash
hp-kamera-app --tray &        # ikon kamera muncul di top bar
# atau cari "HP Kamera" di menu aplikasi
```

Mematikan kembali: `./uninstall.sh` (tambahkan `--purge` untuk menghapus state/log di `~/.local/state/hp-kamera`). Modul `v4l2loopback` dan konfigurasi `/etc` tidak diubah.

## Pemakaian singkat

1. Klik ikon kamera di top bar.
2. Pilih **Kamera** (Depan/Belakang) dan **Resolusi** (mis. 1280×720 atau 640×480).
3. Biarkan **Mode otomatis (deteksi HP)** menyala, atau klik **Kamera menyala** / **Mulai Kamera**. Saat jendela kontrol dibuka, pratinjau menampilkan kamera yang sedang aktif.
4. Di Zoom/Chrome/pilih kamera **`HP_Kamera`**.
5. Jangan kunci layar HP selama panggilan; izin debugging USB harus diizinkan.

Untuk situs SSCASN, gunakan `HP_Kamera` di Chrome dan izinkan kamera. Jika muncul `NotReadableError`, tutup tab/aplikasi lain yang sedang memakai kamera virtual.

Panduan lengkap: [docs/USAGE.md](docs/USAGE.md).

## Struktur repositori

```text
bin/hp-kamera                     Backend CLI (bash)
src/hp_kamera_ctl.py              Wrapper backend + logika presentasi (tanpa GTK)
src/hp_kamera_preview.py          Pratinjau GStreamer → Gtk.Image (dengan fallback)
src/hp_kamera_app.py              Aplikasi GTK 3 + AppIndicator3
data/style.css                    Gaya jendela kontrol
data/icons/                       Ikon aplikasi & ikon simbolik top bar
data/hp-kamera.desktop            Launcher aplikasi
data/hp-kamera-autostart.desktop  Entri autostart panel
tests/                            Unit test Python + uji CLI
docs/                             Dokumentasi
install.sh / uninstall.sh         Pemasangan & penghapusan
Makefile                          Target check, test, run, install
```

## Dokumentasi

- [docs/INSTALL.md](docs/INSTALL.md) — dependensi, scrcpy 5.1, modul `v4l2loopback`, instalasi & autostart.
- [docs/USAGE.md](docs/USAGE.md) — menu top bar, jendela kontrol, mode otomatis, Wi-Fi, SSCASN.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — komponen, alur data, berkas state, format JSON status.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — solusi masalah umum.
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — pengembangan, pengujian, dan gaya kode.
- [CHANGELOG.md](CHANGELOG.md) — riwayat perubahan.

## Lisensi

MIT — lihat [LICENSE](LICENSE).
