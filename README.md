# HP Kamera

Pakai HP Android apa pun sebagai **kamera eksternal (webcam)** di Ubuntu lewat USB atau Wi-Fi, lalu kendalikan dari **island kamera modern di panel top bar** GNOME.

HP Kamera menggabungkan:

- **`hp-kamera`** — backend CLI (bash) untuk mendeteksi HP otomatis via ADB, menjalankan `scrcpy --video-source=camera`, dan mengalirkan video ke kamera virtual `v4l2loopback` berlabel **`HP_Kamera`**.
- **`hp-kamera-app`** — aplikasi desktop GTK 3: jendela kontrol dengan pratinjau kamera langsung, plus ikon panel cadangan (AyatanaAppIndicator3).
- **Ekstensi GNOME Shell `hp-kamera@local`** — pil *island* gaya Isle di top bar: status langsung, menu cepat (mulai/hentikan, kamera, resolusi, mode otomatis), dan tombol buka jendela Panel. Bila ekstensi belum/tidak aktif, aplikasi otomatis memakai AppIndicator sebagai cadangan.

Kamera virtual `HP_Kamera` langsung dikenali Zoom, Google Chrome/Chromium, Firefox, Google Meet, OBS Studio, dan situs web yang memakai `getUserMedia` — termasuk **SSCASN BKN** (`daftar-sscasn.bkn.go.id`) untuk swafoto.

---

## Fitur

- **Deteksi otomatis HP apa pun** — tidak terikat merek/serial. Mencari lewat USB, alamat Wi-Fi tersimpan, mDNS `_adb`, dan pemindaian port `5555` di jaringan lokal.
- **USB atau nirkabel** — otomatis pindah ke ADB Wi-Fi bila HP dan PC berada di jaringan yang sama, atau pasangkan tanpa kabel sekalipun lewat `hp-kamera pair` (Android 11+).
- **Mode otomatis (systemd user)** — begitu HP tersambung saat layar terbuka, kamera langsung menyala tanpa klik apa pun.
- **Island top bar modern** — ekstensi GNOME Shell `hp-kamera@local` menampilkan pil kaca dengan status HP/kamera, titik LIVE berdenyut, dan popup menu: mulai/hentikan kamera, kamera depan/belakang, resolusi, mode otomatis, tombol tema **gelap/terang**, bahasa **Indonesia/English**, tombol buka Panel Kontrol, dan **Keluar aplikasi**.
- **Satu ikon panel, satu launcher** — AppIndicator otomatis disembunyikan (status PASSIVE) saat island aktif sehingga hanya satu kontrol di top bar dan tidak ada ikon ganda; hanya ada satu launcher **HP Kamera** di menu aplikasi, dan dock menampilkan ikon/nama **HP Kamera**.
- **Pratinjau langsung kamera** — jendela kontrol menampilkan feed kamera aktif dari `HP_Kamera` (GStreamer → `appsink`) dengan pil status **LIVE** yang berdenyut, info model/kamera/resolusi, dan placeholder animatif saat kamera belum/tidak aktif. Pratinjau otomatis berhenti saat jendela disembunyikan ke panel.
- **Jendela kontrol modern & membulat** — sudut membulat di keempat sisi, tema **gelap *deep slate*** atau **terang** (tombol matahari/bulan), bahasa **Indonesia/English** (tombol `ID`/`EN`), pemilih kamera tersegmentasi, chip resolusi 2×2, tile informasi, satu tombol utama Mulai/Hentikan, tombol keluar aplikasi, tanpa tombol duplikat; transisi halus (crossfade pratinjau, slide bar info/error, spinner tombol).
- **Ganti kamera/resolusi cepat & anti-balik** — pilihan kamera+resolusi dikirim dalam satu perintah `start`; saat stream aktif tidak ada `preset` tambahan, dan pilihan tidak tertimpa status lama. Jendela scrcpy `M20xxx` tidak lagi muncul di desktop (`--no-window --no-audio`).
- **Preferensi tersinkron** — tema dan bahasa disimpan di `~/.config/hp-kamera/prefs.json` dan dipakai bersama aplikasi serta island; ubah di salah satu, yang lain mengikuti.
- **Tahan masalah umum** — layar terkunci (menunggu lalu menyegarkan stream otomatis), izin debugging belum diberikan, HP reboot memutus ADB TCP, resolusi yang tidak didukung.
- **Bisa berganti-ganti HP** — backend memilih perangkat ADB yang tersedia; `HP_KAMERA_SERIAL` untuk memilih tertentu bila ada lebih dari satu.

## Prasyarat singkat

- Ubuntu 24.04 (GNOME 46 Wayland); UI top bar memakai ekstensi GNOME Shell bawaan proyek (tanpa paket tambahan). Untuk GNOME distro lain, AppIndicator menjadi cadangan (butuh ekstensi *AppIndicator and KStatusNotifierItem Support*).
- `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-ayatanaappindicator3-0.1` (ikon panel cadangan)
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
| Ekstensi island GNOME | `~/.local/share/gnome-shell/extensions/hp-kamera@local/` |
| Autostart panel | `~/.config/autostart/hp-kamera-app.desktop` |
| Ikon | `~/.local/share/icons/hicolor/scalable/` |

Launcher lama `hp-kamera-start.desktop` dan `hp-kamera-stop.desktop` (termasuk salinan di Desktop) otomatis dihapus, jadi hanya tersisa satu ikon **HP Kamera**.

Setelah terpasang (pertama kali):

```bash
# logout & login sekali agar ekstensi island dimuat GNOME Shell
hp-kamera-app --tray &        # island/ikon kamera muncul di top bar
# atau cari "HP Kamera" di menu aplikasi
```

Belum logout? AppIndicator cadangan tetap muncul sampai login berikutnya, lalu island mengambil alih tanpa ikon ganda.

Mematikan kembali: `./uninstall.sh` (tambahkan `--purge` untuk menghapus state/log di `~/.local/state/hp-kamera`). Modul `v4l2loopback` dan konfigurasi `/etc` tidak diubah.

## Pemakaian singkat

1. Klik pil **island kamera** di top bar (mis. `Kamera`, `LIVE`, `Siap`, atau `Periksa`).
2. Dari popup menu, pilih **Kamera** (Depan/Belakang) dan **Resolusi** (mis. 720p atau 480p).
3. Biarkan switch **Mode otomatis** menyala, atau klik **Mulai kamera** / **Hentikan kamera**. Tombol **Panel** membuka jendela kontrol dengan pratinjau kamera langsung.
4. Di Zoom/Chrome/pilih kamera **`HP_Kamera`**.
5. Jangan kunci layar HP selama panggilan; izin debugging USB harus diizinkan.

Untuk situs SSCASN, gunakan `HP_Kamera` di Chrome dan izinkan kamera. Jika muncul `NotReadableError`, tutup tab/aplikasi lain yang sedang memakai kamera virtual.

Panduan lengkap: [docs/USAGE.md](docs/USAGE.md).

## Struktur repositori

```text
bin/hp-kamera                     Backend CLI (bash)
src/hp_kamera_ctl.py              Wrapper backend + logika presentasi (tanpa GTK)
src/hp_kamera_prefs.py            Preferensi tema/bahasa + kamus terjemahan ID/EN
src/hp_kamera_preview.py          Pratinjau GStreamer → Gtk.Image (dengan fallback)
src/hp_kamera_app.py              Aplikasi GTK 3 + AppIndicator cadangan
extension/                        Ekstensi island GNOME Shell (hp-kamera@local)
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
