# Riwayat Perubahan

Format mengikuti [Keep a Changelog](https://keepachangelog.com/id/1.1.0/) dan versi mengikuti [Semantic Versioning](https://semver.org/lang/id/).

## [Unreleased]

### Diperbaiki

- `uninstall.sh` ikut membersihkan penanda `~/.cache/hp-kamera/island-hidden` agar berkas cache tidak tertinggal.

## [1.3.1] — 2026-12-21

### Diperbaiki

- **Keluar aplikasi kini menutup panel top bar juga** — sebelumnya proses aplikasi berhenti, tetapi pil island tetap tertinggal di top bar. Aplikasi kini menulis penanda `~/.cache/hp-kamera/island-hidden` saat `quit_app()` (tombol daya header, menu tray, maupun `hp-kamera-app --quit`), dan ekstensi island menyembunyikan pil saat penanda itu ada. Tombol footer island **Keluar aplikasi** langsung menyembunyikan pil lalu memanggil `hp-kamera-app --quit`; membuka aplikasi lagi (launcher, tray, atau `hp-kamera-app`) menghapus penanda sehingga pil muncul kembali.
- Versi backend `hp-kamera` dan aplikasi menjadi **1.3.1**; ditambah unit test penanda tersembunyi (`IslandHiddenMarkerTests`).

## [1.3.0] — 2026-12-21

### Ditambahkan

- **Mode terang/gelap (night/light) di aplikasi dan island** — preferensi tema disimpan di `~/.config/hp-kamera/prefs.json` (`{"theme":"dark|light","lang":"id|en"}`, default gelap/Indonesia, penulisan atomik lewat modul baru `src/hp_kamera_prefs.py`):
  - aplikasi: tombol header bergambar matahari (mode gelap) / bulan (mode terang) dengan tooltip `Mode terang`/`Mode gelap`/`Light mode`/`Dark mode`;
  - ekstensi island: tombol tema di header menu; kelas `.light` mengganti permukaan pil dan popup menjadi kaca terang;
  - jendela kontrol memakai CSS `decoration` + `window.hp-window.light` untuk seluruh permukaan, header, tombol, tile, panel samping, chip, switch, dan kartu tips; panggung pratinjau tetap gelap di kedua tema agar frame kamera kontras.
- **Dukungan bahasa Indonesia & Inggris** — terjemahan `EN` untuk status, menu tray, header, tombol, placeholder, tooltip, dan footer di aplikasi maupun popup island. Tombol `ID`/`EN` ada di header aplikasi dan footer menu island; perubahan dari satu pihak terbaca pihak lain (aplikasi memeriksa mtime `prefs.json` tiap polling 2 dtk, ekstensi membaca/menulis berkas yang sama).
- **Tombol keluar aplikasi** — tombol header (ikon daya, tooltip `Keluar dari aplikasi`/`Quit the application`), item menu tray `Keluar dari Panel`/`Quit Panel`, tombol footer island `Keluar aplikasi`/`Quit app` yang memanggil `hp-kamera-app --quit`, serta opsi CLI baru `hp-kamera-app --quit`. Menutup jendela (×) tetap menyembunyikan ke panel.
- **Sudut membulat penuh di keempat sisi jendela kontrol** — `decoration { border-radius: 18px }`, headerbar `18px 18px 0 0`, dan seluruh elemen panel/sidebar/chip/tile ikut membulat; tanpa celah hitam di bawah headerbar.
- **Unit test preferensi & presentasi Inggris** (`tests/test_ctl.py`): `PrefsTests` (default, berkas rusak/nilai tidak valid, simpan+muat, path tetap `~/.config/hp-kamera/prefs.json` meski `XDG_CONFIG_HOME` berbeda, `translate` ID/EN) dan `EnglishPresentationTests` (`derive_state`/label/status berbahasa Inggris). Total menjadi **30 test**; `hp_kamera_prefs.py` ikut diperiksa `make syntax` dan dipasang `install.sh`.

### Diubah

- **Perpindahan kamera/resolusi lebih cepat** — backend menjalankan scrcpy dengan `stdbuf -oL -eL` dan `--no-window --no-audio`, `phone_wake_prep` kini satu putaran ADB (`settings put global stay_on_while_plugged_in 7`, cek wake, `wm dismiss-keyguard`), `stay_awake_on`/`stay_awake_off` menulis setting sekali, dan `stop` menunggu maksimal 1 dtk (terukur: stop ±0,35 dtk, ganti ukuran ±4,9 dtk, ganti kamera ±6,5 dtk di Wi-Fi; start dingin ±10 dtk).
- **Pilihan kamera/resolusi di aplikasi** — saat stream aktif, ganti kamera/resolusi hanya memanggil `controller.start(kamera, ukuran)` tanpa `preset` terpisah sehingga tidak ada proses tambahan.
- **Ekstensi island** — pilihan kamera/resolusi optimistis (`_desiredCamera`/`_desiredSize`), klik yang masuk saat sibuk diantrikan (`_queued`), dan `_activeOverride` mencegah polling lama menimpa pilihan baru; saat stream aktif hanya satu panggilan `start <kamera> <ukuran>`.
- **CSS island lebih presisi** — inset konten seragam 6 px untuk header, tombol aksi, bagian, segmen, chip, switch, dan footer; padding item menu dibatasi khusus `.hp-kamera-menu`; pil lebih rapat (`padding: 3px 9px`); dukungan tema terang dan label Inggris.
- **Jendela kontrol** — panggung pratinjau dibungkus `Gtk.Box` berkelas `preview-stage` (di GTK 3 `GtkOverlay` tidak menggambar latar CSS sehingga latar gradien, border, dan radius panggung sebelumnya tidak tampil); teks placeholder kembali kontras di mode terang.
- Versi backend `hp-kamera` dan aplikasi menjadi **1.3.0**; dokumentasi (README, INSTALL, USAGE, ARCHITECTURE, DEVELOPMENT, TROUBLESHOOTING) diperbarui.

### Diperbaiki

- **Kamera belakang + pilih resolusi malah kembali ke kamera depan** — ekstensi dan aplikasi tidak lagi menimpa pilihan baru dengan status lama saat stream dimulai ulang; pilihan kamera dan ukuran dikirim bersamaan dalam satu perintah `start belakang <ukuran>` dan polling berikutnya mengonfirmasi keadaan nyata.
- **Jendela scrcpy muncul dan kamera mati-hidup berulang** — `--no-window --no-audio` mencegah jendela scrcpy tampil di desktop, dan output `stdbuf -oL -eL` membuat backend membaca status sink v4l2 apa adanya sehingga tidak salah mengira scrcpy gagal lalu mematikan-menyalakan kamera berulang.
- **Celah hitam kecil di sudut bawah headerbar** — `border-radius` dihapus dari node `window` (perataan sudut cukup lewat `decoration`), sehingga tidak ada lagi segitiga hitam di pertemuan headerbar dan konten.
- **Judul placeholder tak terlihat di mode terang** — latar panggung pratinjau kini benar-benar dirender, sehingga teks terang placeholder tampil di atas panggung gelap.

## [1.2.0] — 2026-12-21

### Ditambahkan

- **Ekstensi island GNOME Shell `hp-kamera@local`** (`extension/`) — pil kamera modern bergaya Isle di top bar:
  - pil kaca gelap dengan ikon kamera, label status ringkas (`Kamera`, `LIVE`, `Siap`, `Periksa`), dan titik status berdenyut saat stream aktif; warna beda untuk live (biru–cyan), peringatan (amber), siap (biru), dan mati (netral);
  - popup menu island: header status (judul, model/kamera/resolusi, badge LIVE/OFF/dll.), tombol utama **Mulai/Hentikan kamera**, tombol **Panel**, pilihan kamera **Depan/Belakang**, chip resolusi 2×2 (`720p`, `480p`, `960p`, `1080p`), dan switch **Mode otomatis**;
  - semua aksi memakai CLI `hp-kamera` (`status --json`, `start`, `stop`, `preset`, `auto on|off`) dan tombol **Panel** membuka `hp-kamera-app`; tidak ada API D-Bus kustom;
  - animasi CSS halus, mask state `checked`, dan umpan balik sibuk (`Menyalakan…`, `Menghentikan…`, `Menerapkan…`).
- **Deteksi island aktif** — ekstensi memperbarui penanda heartbeat `~/.cache/hp-kamera/island-active` tiap polling dan menghapusnya saat nonaktif; aplikasi GTK menganggap island aktif bila penanda lebih muda dari 8 detik dan hanya membuat AppIndicator bila tidak aktif (penanda basi diabaikan).

### Diubah

- **Satu ikon panel di top bar** — bila ekstensi island sudah aktif saat aplikasi mulai, aplikasi tidak membuat AppIndicator sama sekali; bila island baru muncul belakangan (mis. setelah logout/login) AppIndicator yang ada di-PASSIVE-kan (disembunyikan) dan di-ACTIVE-kan lagi bila penanda island basi, sehingga tidak pernah ada ikon ganda maupun masa tanpa kontrol. Bila island belum dimuat, AppIndicator tetap menjadi cadangan.
- **Identitas launcher/dock** — `GLib.set_prgname("hp-kamera")`, `GLib.set_application_name("HP Kamera")`, `Gdk.set_program_class("hp-kamera")`, dan `StartupWMClass=hp-kamera` di `hp-kamera.desktop`; dock menampilkan ikon dan nama **HP Kamera**, bukan `hp_kamera_app.py`.
- **Satu launcher aplikasi** — `install.sh` dan `uninstall.sh` membersihkan launcher lama `hp-kamera-start.desktop` / `hp-kamera-stop.desktop` dari menu aplikasi dan Desktop; hanya tersisa `hp-kamera.desktop`.
- **Pemasangan ekstensi** — `install.sh` menyalin ekstensi ke `~/.local/share/gnome-shell/extensions/hp-kamera@local` dan mendaftarkan UUID-nya langsung ke `org.gnome.shell enabled-extensions` (karena GNOME Shell yang berjalan tidak memindai folder ekstensi baru), lalu mencoba `gnome-extensions enable`; `uninstall.sh` menonaktifkan/menghapus ekstensi, membersihkan UUID dari daftar enabled, dan menghapus penanda cache.
- Versi backend `hp-kamera` dan aplikasi menjadi **1.2.0**.
- Dokumentasi (README, INSTALL, USAGE, ARCHITECTURE, DEVELOPMENT, TROUBLESHOOTING) diperbarui untuk island, single-launcher, identitas dock, dan catatan logout/login sekali setelah pemasangan ekstensi.

### Diperbaiki

- **Ikon ganda/tiga di menu aplikasi** — entri Mulai/Stop lama dihapus saat instalasi dan pencabutan.
- **Dock menampilkan `hp_kamera_app.py`** — app_id/WM_CLASS kini cocok dengan `hp-kamera.desktop`.

### Catatan

- GNOME Shell hanya memindai folder ekstensi saat mulai; setelah `./install.sh` pertama kali, **logout lalu login sekali** agar island termuat. Sebelum itu AppIndicator cadangan tetap muncul, jadi tidak ada masa tanpa kontrol kamera.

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
