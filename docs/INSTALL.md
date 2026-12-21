# Panduan Instalasi

Dokumen ini menjelaskan pemasangan lengkap HP Kamera. Panduan diuji di Ubuntu 24.04 (GNOME 46 Wayland); ekstensi island menargetkan GNOME Shell 46–50. Sebagian besar langkah hanya perlu sekali per pengguna.

## 1. Dependensi sistem

```bash
sudo apt update
sudo apt install -y \
  python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  python3-pil \
  android-tools-adb v4l2loopback-dkms v4l2loopback-utils \
  xdg-utils
```

Keterangan:

| Paket | Kegunaan |
|---|---|
| `python3-gi`, `gir1.2-gtk-3.0` | Jendela kontrol GTK 3 |
| `gir1.2-ayatanaappindicator3-0.1` | Ikon & menu panel cadangan di top bar (dipakai hanya bila ekstensi island belum/tidak aktif) |
| `gir1.2-gstreamer-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-plugins-good` | Pratinjau langsung `HP_Kamera` di jendela kontrol (`v4l2src`, `videorate`, `videoscale`, `videoconvert`, `appsink`) |
| `python3-pil` | Opsional — sudut membulat & penskalalan halus untuk pratinjau (tanpa ini pratinjau tetap jalan) |
| `android-tools-adb` | Deteksi dan koneksi HP (USB/Wi-Fi) |
| `v4l2loopback-dkms`, `v4l2loopback-utils` | Kamera virtual `/dev/video10` berlabel `HP_Kamera` |

UI top bar utama memakai ekstensi GNOME Shell `hp-kamera@local` yang dipasang bersama proyek ini (tidak perlu paket tambahan). Bila ekstensi belum/tidak aktif — misalnya GNOME Shell belum di-logout setelah pemasangan atau memakai distro GNOME lain — aplikasi otomatis memakai ikon AppIndicator cadangan melalui ekstensi *Ubuntu AppIndicators* (`ubuntu-appindicators@ubuntu.com`, aktif bawaan Ubuntu) atau *AppIndicator and KStatusNotifierItem Support*. Font `Inter` (`fonts-inter`) opsional untuk tampilan island paling mirip Isle; tanpa itu dipakai font sistem.

Jika paket GStreamer belum terpasang, aplikasi tetap berjalan dan jendela kontrol menampilkan petunjuk pemasangan di area pratinjau. Cek kesiapan pratinjau dengan:

```bash
gst-inspect-1.0 v4l2src
gst-inspect-1.0 appsink
```

## 2. scrcpy ≥ 2.0

Paket `scrcpy` di repositori Ubuntu 24.04 masih versi 1.25 dan **tidak** mendukung `--video-source=camera`. Pasang rilis resmi scrcpy (proyek ini memakai 5.1):

```bash
mkdir -p ~/.local/opt
# Unduh scrcpy-linux-x86_64-v5.1.tar.gz dari https://github.com/Genymobile/scrcpy/releases
tar -xzf scrcpy-linux-x86_64-v5.1.tar.gz -C ~/.local/opt
mkdir -p ~/.local/bin
ln -sf ~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy ~/.local/bin/scrcpy
```

Backend mencari scrcpy di `~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy` lalu di `PATH`. Untuk lokasi lain, set `HP_KAMERA_SCRCPY=/path/ke/scrcpy`.

## 3. Kamera virtual v4l2loopback

Backend memakai `/dev/video10` dengan label `HP_Kamera` secara default. Contoh konfigurasi persisten (bertahan setelah reboot):

```bash
sudo tee /etc/modprobe.d/v4l2loopback.conf >/dev/null <<'EOF'
options v4l2loopback video_nr=10 card_label="HP_Kamera" exclusive_caps=1
EOF
sudo tee /etc/modules-load.d/v4l2loopback.conf >/dev/null <<'EOF'
v4l2loopback
EOF
sudo modprobe v4l2loopback
```

Agar perangkat bisa dibuka pengguna biasa tanpa root, beri aturan udev berikut:

```bash
sudo tee /etc/udev/rules.d/99-hp-kamera.rules >/dev/null <<'EOF'
SUBSYSTEM=="video4linux", KERNEL=="video10", TAG+="uaccess"
EOF
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=video4linux
```

Alternatif cepat tanpa reboot (sampai modul dimuat ulang):

```bash
sudo setfacl -m u:$USER:rw- /dev/video10
```

Verifikasi:

```bash
v4l2-ctl --list-devices
v4l2-ctl -d /dev/video10 --info | grep -E 'Card type|Name'
```

Perangkat harus muncul sebagai `HP_Kamera`. Jika nomor video bentrok dengan kamera internal, ubah `video_nr` dan set `HP_KAMERA_DEV=/dev/videoN` saat menjalankan backend/aplikasi.

## 4. Pemasangan HP Kamera

Dari akar repositori:

```bash
./install.sh
```

Pemasangan menyalin berkas ke `~/.local` milik pengguna (tanpa sudo) dan membuat:

- `~/.local/bin/hp-kamera` — backend CLI
- `~/.local/bin/hp-kamera-app` — pembungkus aplikasi (menjalankan `python3` pada `~/.local/lib/hp-kamera/hp_kamera_app.py`)
- `~/.local/lib/hp-kamera/` — kode aplikasi (`hp_kamera_app.py`, `hp_kamera_ctl.py`, `hp_kamera_prefs.py`, `hp_kamera_preview.py`) & `style.css`
- `~/.local/share/applications/hp-kamera.desktop` — satu-satunya launcher aplikasi (entri lama `hp-kamera-start.desktop` / `hp-kamera-stop.desktop` dihapus)
- `~/.local/share/gnome-shell/extensions/hp-kamera@local/` — ekstensi island top bar (`metadata.json`, `extension.js`, `stylesheet.css`)
- `~/.local/share/icons/hicolor/scalable/{apps,status}/hp-kamera*.svg` — ikon
- `~/.config/autostart/hp-kamera-app.desktop` — menjalankan panel saat login
- `~/Desktop/hp-kamera.desktop` — shortcut desktop (bila folder Desktop ada; shortcut Mulai/Stop lama dihapus)

Ekstensi didaftarkan ke `org.gnome.shell enabled-extensions` secara langsung karena GNOME Shell yang sedang berjalan tidak memindai folder ekstensi baru. **Logout lalu login sekali** agar island dimuat; sebelum itu AppIndicator cadangan tetap tampil, jadi tidak ada ikon ganda maupun masa tanpa kontrol.

Opsional, instal ke prefix lain:

```bash
PREFIX=/path/lain ./install.sh
```

`PREFIX` memindahkan backend, aplikasi, launcher, dan ikon. Ekstensi GNOME serta berkas autostart tetap dipasang di lokasi standar pengguna (`~/.local/share/gnome-shell/extensions/` dan `~/.config/autostart/`) agar dimuat sesi desktop. Gunakan `make install` sebagai alias `./install.sh`.

## 5. Menjalankan

```bash
hp-kamera-app --tray &
```

Atau buka **HP Kamera** dari menu aplikasi (hanya ada satu entri). Karena autostart sudah dipasang, panel/island juga muncul otomatis di top bar pada login berikutnya. Autostart bisa dimatikan dari switch **Jalankan panel saat login** di jendela kontrol.

Setelah instalasi atau pembaruan ekstensi island, logout & login sekali. Jika app dijalankan dari terminal sebelum logout, AppIndicator cadangan muncul; begitu island aktif setelah login, AppIndicator disembunyikan otomatis (PASSIVE) sehingga hanya ada satu kontrol di top bar. Dock/layar tugas juga menampilkan ikon dan nama **HP Kamera** (bukan `hp_kamera_app.py`).

Menjalankan backend tanpa aplikasi:

```bash
hp-kamera auto on      # daemon otomatis (disarankan)
hp-kamera status
```

## 6. Mencabut pemasangan

```bash
./uninstall.sh           # menyimpan state/log di ~/.local/state/hp-kamera
./uninstall.sh --purge   # menghapus juga state/log
```

Skrip menghentikan aplikasi panel, menonaktifkan layanan `hp-kamera-auto.service`, menghentikan stream, lalu menghapus berkas yang dipasang — termasuk menonaktifkan/menghapus ekstensi `hp-kamera@local`, membersihkan UUID-nya dari daftar enabled, dan menghapus launcher lama Mulai/Stop. Konfigurasi `/etc` (modul `v4l2loopback`) dan `scrcpy` tidak disentuh. Logout/login sekali bila ingin island benar-benar lepas dari Shell yang sedang berjalan.

## Variabel lingkungan

| Variabel | Default | Fungsi |
|---|---|---|
| `HP_KAMERA_DEV` | `/dev/video10` | Perangkat kamera virtual |
| `HP_KAMERA_SCRCPY` | `~/.local/opt/scrcpy-linux-x86_64-v5.1/scrcpy` lalu `PATH` | Lokasi biner scrcpy |
| `HP_KAMERA_SERIAL` | otomatis | Pilih serial ADB tertentu bila ada beberapa HP |
| `HP_KAMERA_WAIT` | `20` | Detik menunggu HP muncul saat `start` |
| `HP_KAMERA_SCAN` | `1` | Set `0` untuk mematikan pemindaian LAN otomatis |
| `HP_KAMERA_AUTO_WIFI` | `1` | Set `0` untuk mematikan pindah otomatis USB → Wi-Fi |
| `HP_KAMERA_FALLBACK` | `1` | Set `0` untuk mematikan fallback ukuran kamera 640×480/1280×720 |
| `HP_KAMERA_NO_NOTIFY` | `0` | Set `1` untuk mematikan notifikasi desktop |
| `HP_KAMERA_BIN` | dicari di `PATH` lalu `~/.local/bin/hp-kamera` | Backend yang dipakai aplikasi panel |
