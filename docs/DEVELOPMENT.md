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

Cakupan test saat ini (`tests/test_ctl.py`, 31 test):

- `PresentationTests` — `mode_label`, `auto_status_text`, `device_summary`, `SIZE_PRESETS`/`size_ratio`/`size_preset`, helper format & label, `state_key`, dan seluruh cabang `derive_state` (termasuk `active_camera`, `active_size`, `frame_ratio`).
- `ControllerTests` — pembentukan argumen CLI, parsing JSON, JSON tidak valid, exit code gagal, biner hilang, timeout.
- `AutostartTests` — membuat/menghapus berkas autostart dan membaca `X-GNOME-Autostart-enabled=false`.
- `IslandHiddenMarkerTests` — penanda `island-hidden` dibuat saat keluar dan dihapus idempoten saat aplikasi dibuka.
- `PrefsTests` — nilai default, berkas rusak/nilai tidak valid, simpan + muat, path tetap `~/.config/hp-kamera/prefs.json` meski `XDG_CONFIG_HOME` berbeda, `translate` ID/EN dan format placeholder.
- `EnglishPresentationTests` — `derive_state`, label kamera, ringkasan status, dan presentasi berbahasa Inggris.

Pengujian manual yang disarankan sebelum rilis:

1. `bash -n bin/hp-kamera install.sh uninstall.sh` dan `node --check` pada salinan `extension/extension.js` ber-ekstensi `.mjs`.
2. Pasang ke prefix sementara lalu validasi isi:
   ```bash
   PREFIX=/tmp/hp-prefix XDG_CONFIG_HOME=/tmp/hp-cfg XDG_DESKTOP_DIR=/tmp/hp-desk ./install.sh
   /tmp/hp-prefix/bin/hp-kamera-app --version   # HP Kamera 1.3.1
   ```
3. Jalankan aplikasi dari prefix terpasang dengan `HP_KAMERA_BIN` diarahkan ke salinan backend, lalu pastikan:
   - nama D-Bus `id.hpkamera.Control` muncul (`busctl --user list | grep hpkamera`);
   - `org.kde.StatusNotifierWatcher` mencatat item `hp_kamera` **hanya bila** ekstensi island tidak aktif (`gdbus call --session --dest org.kde.StatusNotifierWatcher --object-path /StatusNotifierWatcher --method org.freedesktop.DBus.Properties.Get org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems`);
   - penanda `~/.cache/hp-kamera/island-active` ada (mtime segar) saat ekstensi aktif dan AppIndicator tersembunyi (status PASSIVE); menghapus penanda saat aplikasi berjalan memunculkan kembali AppIndicator cadangan (ACTIVE);
   - menu D-Bus memuat label yang diharapkan (`com.canonical.dbusmenu.GetLayout`).
   - `hp-kamera-app --quit` benar-benar menghentikan proses aplikasi yang berjalan (dan `pgrep -af hp_kamera_app.py` kosong), menulis penanda `~/.cache/hp-kamera/island-hidden`, dan pil island tersembunyi; membuka aplikasi lagi menghapus penanda dan pil muncul kembali.
   - ubah `~/.config/hp-kamera/prefs.json` (mis. `{"theme":"light","lang":"en"}`) saat aplikasi berjalan → jendela dan menu tray berganti dalam ≤ 2 dtk tanpa restart; tombol tema/bahasa/keluar di header bekerja.
4. Uji ekstensi island tanpa logout dari sesi Wayland — jalankan GNOME Shell bersarang di sesi D-Bus terpisah:
   ```bash
   dbus-run-session -- gnome-shell --nested --wayland --mode=user
   ```
   Untuk menguji UI di lingkungan yang membatasi D-Bus `org.gnome.Shell.Screenshot` (AccessDenied di Wayland/GNOME 46), pasang ekstensi uji sementara di `XDG_DATA_HOME` terpisah yang memanggil `new Shell.Screenshot().screenshot(false, stream, null, callback)` dari dalam proses Shell dan memicu `menu.open()`/`menu.close()`/klik tombol via file perintah; atau jalankan lewat sesi login nyata lalu ambil tangkapan layar manual. Pastikan log tidak memuat `CRITICAL`/`TypeError` untuk `hp-kamera@local`; cek pil (`LIVE`/`Siap`/`Ready`) tidak terpotong, popup menu rapi di tema gelap dan terang, label `ID`/`EN` berganti, serta tombol tema, bahasa, dan `Keluar aplikasi` bekerja. Untuk menguji pemilihan kamera/resolusi cepat, arahkan `PATH` ke `hp-kamera` palsu dan kirim dua klik beruntun (mis. `Back` lalu `480p`) saat sibuk: panggilan akhir harus `start belakang 640x480` tanpa kembali ke `depan`.
5. Uji pratinjau di jendela kontrol:
   - dengan stream aktif, pastikan panggung pratinjau bergradien gelap, pil **LIVE**, dan frame kamera tampil, tidak ada warning CSS/GStreamer di log;
   - tanpa HP, bisa memakai writer sintetis `gst-launch-1.0 videotestsrc is-live=true ! video/x-raw,format=YUY2,width=640,height=480,framerate=15/1 ! v4l2sink device=/dev/video10` (hentikan daemon otomatis dulu);
   - tutup jendela ke tray → `fuser /dev/video10` tidak lagi menampilkan proses Python aplikasi; buka lagi → pratinjau tersambung kembali;
   - cek keempat sudut jendela membulat rapi (tanpa celah hitam di bawah headerbar) di tema gelap dan terang.
6. Uji dengan HP sungguhan: USB, Wi-Fi, layar terkunci, ganti kamera/resolusi (termasuk belakang → resolusi lain tidak boleh kembali ke depan), latensi, tidak ada jendela scrcpy di desktop, dan situs SSCASN di Chrome.
7. Di sesi nyata: logout/login setelah `./install.sh`, verifikasi hanya ada satu pil island di top bar, satu launcher **HP Kamera** di menu aplikasi, dan dock menampilkan ikon/nama **HP Kamera** saat jendela kontrol dibuka.

## Konvensi kode

- **Bahasa**: pesan pengguna, dokumentasi, dan komentar dalam bahasa Indonesia; identifier kode dalam bahasa Inggris.
- **Backend bash**: `set -u`, kutip variabel, hindari `eval`; fungsi bernama `cmd_*` untuk subperintah, helper bernama pendek (`say`, `die`, `logd`). Perintah yang menyentuh state selalu menulis atomik atau idempoten.
- **Python**: `from __future__ import annotations`, type hint standar, modul kontrol (`hp_kamera_ctl.py`) tidak boleh mengimpor `gi`; semua logika presentasi yang bisa diuji diletakkan di sana.
- **Ekstensi GNOME (GJS)**: impor ESM (`gi://...`, `resource:///org/gnome/shell/...`), jangan `imports.*`. Jangan menambahkan parameter yang tidak dikenal `PopupBaseMenuItem` (mis. `x_expand` di konstruktor — set properti setelah objek dibuat). Semua timer `GLib.timeout_add` wajib menerima `(priority, interval, callback)` dan dibersihkan di `destroy()`/`disable()`. Gaya memakai `style_class` + `stylesheet.css`, bukan kode warna inline.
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

`install.sh` menaruh kode aplikasi dalam satu direktori datar `~/.local/lib/hp-kamera/` (`hp_kamera_app.py`, `hp_kamera_ctl.py`, `hp_kamera_prefs.py`, `hp_kamera_preview.py`, `style.css`), ekstensi island di `~/.local/share/gnome-shell/extensions/hp-kamera@local/` (`metadata.json`, `extension.js`, `stylesheet.css`), dan satu launcher `hp-kamera.desktop` (`StartupWMClass=hp-kamera`). Saat dijalankan dari repo, aplikasi mencari `data/style.css` dan `data/icons` di direktori induk; saat terpasang, di direktori yang sama — jaga agar kedua tata letak tetap bekerja. Preferensi runtime (tema & bahasa) berada di `~/.config/hp-kamera/prefs.json` dan dipakai bersama aplikasi serta ekstensi.

## Rilis

1. Perbarui `VERSION` di `bin/hp-kamera`, `APP_VERSION` di `src/hp_kamera_ctl.py`, (bila perlu) `version` di `extension/metadata.json`, dan `CHANGELOG.md`.
2. Jalankan `make check`.
3. Uji pemasangan di prefix sementara dan uji manual dengan HP, termasuk ekstensi lewat GNOME Shell bersarang.
4. Commit dan beri tag, mis. `git tag -a v1.3.1 -m "HP Kamera 1.3.1"`.
