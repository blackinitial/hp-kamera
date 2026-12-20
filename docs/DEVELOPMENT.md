# Panduan Pengembangan

## Menyiapkan lingkungan

Tidak ada lingkungan virtual yang diperlukan; aplikasi memakai Python sistem karena bergantung pada GObject Introspection (`python3-gi`).

```bash
sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1 \
  gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-good python3-pil
```

## Menjalankan dari kode sumber

```bash
# Aplikasi panel (memakai backend dari repo melalui HP_KAMERA_BIN)
make run

# Atau eksplisit, tanpa menampilkan jendela:
HP_KAMERA_BIN="$PWD/bin/hp-kamera" PYTHONPATH=src python3 src/hp_kamera_app.py --tray

# Backend langsung dari repo
./bin/hp-kamera version
./bin/hp-kamera status
```

Untuk menguji UI tanpa HP, arahkan backend ke skrip tiruan:

```bash
HP_KAMERA_BIN=/tmp/fake-hp-kamera PYTHONPATH=src python3 src/hp_kamera_app.py
```

Skrip tiruan cukup menangani `status --json` (keluarkan JSON sesuai format di [ARCHITECTURE.md](ARCHITECTURE.md)), `start`, `stop`, `preset`, dan `auto`.

## Pengujian

```bash
make test              # unit test Python (tanpa GTK)
make syntax            # bash -n + py_compile
make desktop-validate  # validasi berkas .desktop
make check             # semuanya
```

Cakupan test saat ini (`tests/test_ctl.py`):

- `PresentationTests` — `mode_label`, `auto_status_text`, `device_summary`, `SIZE_PRESETS`/`size_ratio`/`size_preset`, helper format & label, `state_key`, dan seluruh cabang `derive_state` (termasuk `active_camera`, `active_size`, `frame_ratio`).
- `ControllerTests` — pembentukan argumen CLI, parsing JSON, JSON tidak valid, exit code gagal, biner hilang, timeout.
- `AutostartTests` — membuat/menghapus berkas autostart dan membaca `X-GNOME-Autostart-enabled=false`.

Pengujian manual yang disarankan sebelum rilis:

1. `bash -n bin/hp-kamera install.sh uninstall.sh`.
2. Pasang ke prefix sementara lalu validasi isi:
   ```bash
   PREFIX=/tmp/hp-prefix XDG_CONFIG_HOME=/tmp/hp-cfg XDG_DESKTOP_DIR=/tmp/hp-desk ./install.sh
   /tmp/hp-prefix/bin/hp-kamera-app --version
   ```
3. Jalankan aplikasi dari prefix terpasang dengan `HP_KAMERA_BIN` diarahkan ke salinan backend, lalu pastikan:
   - nama D-Bus `id.hpkamera.Control` muncul (`busctl --user list | grep hpkamera`);
   - `org.kde.StatusNotifierWatcher` mencatat item `hp_kamera` (`gdbus call --session --dest org.kde.StatusNotifierWatcher --object-path /StatusNotifierWatcher --method org.freedesktop.DBus.Properties.Get org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems`);
   - menu D-Bus memuat label yang diharapkan (`com.canonical.dbusmenu.GetLayout`).
4. Uji pratinjau di jendela kontrol:
   - dengan stream aktif, pastikan pil **LIVE** dan frame kamera tampil, tidak ada warning CSS/GStreamer di log;
   - tanpa HP, bisa memakai writer sintetis `gst-launch-1.0 videotestsrc is-live=true ! video/x-raw,format=YUY2,width=640,height=480,framerate=15/1 ! v4l2sink device=/dev/video10` (hentikan daemon otomatis dulu);
   - tutup jendela ke tray → `fuser /dev/video10` tidak lagi menampilkan proses Python aplikasi; buka lagi → pratinjau tersambung kembali.
5. Uji dengan HP sungguhan: USB, Wi-Fi, layar terkunci, ganti kamera/resolusi, dan situs SSCASN di Chrome.

## Konvensi kode

- **Bahasa**: pesan pengguna, dokumentasi, dan komentar dalam bahasa Indonesia; identifier kode dalam bahasa Inggris.
- **Backend bash**: `set -u`, kutip variabel, hindari `eval`; fungsi bernama `cmd_*` untuk subperintah, helper bernama pendek (`say`, `die`, `logd`). Perintah yang menyentuh state selalu menulis atomik atau idempoten.
- **Python**: `from __future__ import annotations`, type hint standar, modul kontrol (`hp_kamera_ctl.py`) tidak boleh mengimpor `gi`; semua logika presentasi yang bisa diuji diletakkan di sana.
- **GTK**: gunakan GTK 3 (jangan mencampur import GTK 4/Adw dalam proses yang sama). Semua panggilan subprocess di thread terpisah, hasil dikembalikan via `GLib.idle_add`. Jangan memblokir main loop. Untuk pratinjau, jangan memakai `do_draw` Cairo dari Python (butuh `python3-gi-cairo`); gunakan `hp_kamera_preview.CameraFeed` (GStreamer `appsink` → `GdkPixbuf` → `Gtk.Image`).
- **Animasi**: gunakan `Gtk.Revealer`/`Gtk.Stack` transition dan CSS transition; jangan menambah timer yang tidak perlu. Hentikan pipeline pratinjau saat jendela tidak terlihat.
- **Aksi asinkron**: gunakan `_run_action` / `_apply_busy`; jangan mulai aksi baru saat `busy`. Setiap perubahan widget yang memicu sinyal harus dibungkus `_updating = True`.
- **Ikon**: ikon status top bar memakai sufiks `-symbolic` dan warna tunggal agar mengikuti tema terang/gelap GNOME.

## Menambah perintah backend atau opsi UI

1. Tambahkan subperintah di `bin/hp-kamera` (`cmd_*` + entri di `usage` + cabang dispatch).
2. Bila perlu data baru untuk aplikasi, tambahkan ke keluaran `cmd_status --json` dan dokumentasikan di `ARCHITECTURE.md`.
3. Tambahkan method di `BackendController` (`src/hp_kamera_ctl.py`).
4. Perbarui test `ControllerTests` dan, bila ada perubahan presentasi, `PresentationTests`.
5. Sambungkan di `src/hp_kamera_app.py` (menu tray + jendela) dan perbarui `docs/USAGE.md`.

## Berkas yang dipasang

`install.sh` menaruh kode aplikasi dalam satu direktori datar `~/.local/lib/hp-kamera/` (`hp_kamera_app.py`, `hp_kamera_ctl.py`, `hp_kamera_preview.py`, `style.css`). Saat dijalankan dari repo, aplikasi mencari `data/style.css` dan `data/icons` di direktori induk; saat terpasang, di direktori yang sama — jaga agar kedua tata letak tetap bekerja.

## Rilis

1. Perbarui `VERSION` di `bin/hp-kamera`, `APP_VERSION` di `src/hp_kamera_ctl.py`, dan `CHANGELOG.md`.
2. Jalankan `make check`.
3. Uji pemasangan di prefix sementara dan uji manual dengan HP.
4. Commit dan beri tag, mis. `git tag -a v1.1.0 -m "HP Kamera 1.1.0"`.
