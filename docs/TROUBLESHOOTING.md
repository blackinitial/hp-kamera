# Pemecahan Masalah

Mulai dari diagnosis cepat:

```bash
hp-kamera version
hp-kamera status
hp-kamera status --json | python3 -m json.tool
v4l2-ctl --list-devices
tail -n 30 ~/.local/state/hp-kamera/scrcpy.log
tail -n 30 ~/.local/state/hp-kamera/daemon.log
```

## HP tidak terdeteksi

- **Gejala:** status `Menunggu HP`, `adb.connected` false.
- Pastikan **USB debugging** aktif dan dialog *Izinkan debugging* sudah diketuk di layar HP.
- Coba `adb devices`; status `unauthorized` berarti izin belum diberikan (buka layar HP, centang *Always allow*, ketuk Izinkan).
- Untuk Wi-Fi: HP dan PC harus di jaringan yang sama, dan HP harus pernah dipasangkan. Jika HP di-reboot, ADB TCP putus — sambungkan kabel USB sekali atau jalankan `hp-kamera pair`.
- Jaringan hotspot HP kadang memakai IP berbeda setelah HP reboot. `hp-kamera start` memindai ulang subnet; daftar alamat lama tetap dicoba.
- Beberapa HP memiliki beberapa perangkat ADB; pilih dengan `HP_KAMERA_SERIAL=... hp-kamera start`.

## Layar HP terkunci

- **Gejala:** ikon peringatan, judul `Layar HP terkunci`.
- Buka kunci layar HP. Dalam mode otomatis, daemon menunggu hingga 45 detik lalu menyegarkan stream otomatis. Tanpa mode otomatis, klik Mulai Kamera lagi setelah membuka kunci. Backend juga menulis `stay_on_while_plugged_in=7` sekali saat menyiapkan HP dan mengembalikannya ke `2` saat `stop`.
- Untuk panggilan panjang, ubah Setelan HP agar layar tidak cepat mati, atau aktifkan *tetap terjaga saat mengisi daya*.

## Izin debugging diperlukan

- **Gejala:** judul `Izin debugging diperlukan`.
- Buka layar HP, ketuk **Izinkan** pada dialog debugging, lalu muat ulang panel (atau tunggu polling 2 detik).

## Kamera aktif tetapi aplikasi tidak menemukan `HP_Kamera`

- Pastikan modul `v4l2loopback` terpasang: `lsmod | grep v4l2loopback`. Jika belum: `sudo modprobe v4l2loopback` atau reboot dengan konfigurasi di [INSTALL.md](INSTALL.md).
- Cek `v4l2-ctl --list-devices`; nomor video bisa bergeser bila ada kamera/perangkat lain. Sesuaikan `HP_KAMERA_DEV` atau `video_nr` di `/etc/modprobe.d/v4l2loopback.conf`.
- Pastikan pengguna punya akses baca-tulis (`/dev/video10`). Tambahkan ACL: `sudo setfacl -m u:$USER:rw- /dev/video10`.
- Tutup aplikasi yang mungkin masih memegang kamera virtual; hanya satu klien boleh membuka stream keluaran perangkat loopback.

## `NotReadableError: Could not start video source` di Chrome

- Biasanya perangkat virtual masih dipegang proses lain: tab/aplikasi pemakai kamera lain, sesi Chrome uji yang belum ditutup, Zoom, atau OBS.
- Tutup pemakainya, lalu dari panel klik **Hentikan Kamera** kemudian **Mulai Kamera** (atau `hp-kamera stop && hp-kamera start`).
- Ini bukan bug permanen pada SSCASN; setelah stream bersih, halaman dapat membuka kamera lagi.

## Pratinjau kamera tidak tampil / macet di "Menyambungkan pratinjau"

- **Gejala:** pil status menunjukkan `MENYAMBUNGKAN` berkepanjangan, atau area pratinjau menampilkan `Pratinjau tidak tersedia`.
- Pastikan paket pratinjau terpasang: `gir1.2-gstreamer-1.0`, `gstreamer1.0-plugins-base`, `gstreamer1.0-plugins-good`. Uji cepat:
  ```bash
  gst-inspect-1.0 v4l2src
  gst-inspect-1.0 appsink
  ```
  Jika ada yang tidak ditemukan, pasang paket di atas lalu jalankan ulang `hp-kamera-app --tray`.
- Periksa apakah stream benar-benar aktif dan perangkat ada: `hp-kamera status` dan `v4l2-ctl -d /dev/video10 --get-fmt-video`. Jika `Stream kamera: tidak aktif`, pilih **Mulai Kamera** atau periksa `scrcpy.log`.
- Pratinjau punya watchdog yang otomatis mencoba ulang tiap ±0,7 detik. Jika `scrcpy` sedang memulai ulang kamera (mis. setelah ganti resolusi), tunggu beberapa detik sampai frame kembali.
- Jika HP sangat lambat membuka kamera (mis. memori HP penuh atau banyak aplikasi latar), tutup aplikasi di HP lalu coba lagi. Backend kini menunggu sampai 30 detik untuk `scrcpy` membuka sink v4l2.
- Jika `scrcpy.log` berisi `Camera capture failed` / `Camera error` berulang, kemungkinan ada aplikasi kamera lain atau server scrcpy yatim yang memegang kamera; `hp-kamera stop && hp-kamera start` akan membersihkan server lama. Bila tetap gagal, restart HP.
- Tanpa `python3-pil` pratinjau tetap tampil (tanpa sudut membulat); pasang untuk tampilan terbaik.

## Island top bar tidak muncul setelah instalasi

- Ekstensi `hp-kamera@local` baru dimuat GNOME Shell saat mulai. **Logout lalu login sekali** setelah `./install.sh`. Selama belum logout, aplikasi sengaja memakai ikon AppIndicator cadangan sehingga tetap ada satu kontrol di top bar.
- Cek terpasang & terdaftar:
  ```bash
  ls ~/.local/share/gnome-shell/extensions/hp-kamera@local/
  gsettings get org.gnome.shell enabled-extensions | tr ',' '\n' | grep hp-kamera
  gnome-extensions info hp-kamera@local   # setelah login berikutnya
  ```
- Jika setelah login masih tidak muncul, lihat error ekstensi:
  ```bash
  journalctl --user -b | grep -iE "hp-kamera|gnome-shell.*(error|critical|exception)" | tail -40
  ```
- Setelah memperbarui berkas ekstensi di repo, jalankan `./install.sh` lalu logout/login lagi (atau uji lewat GNOME Shell bersarang seperti di [DEVELOPMENT.md](DEVELOPMENT.md)).

## Ikon ganda di top bar / dua kontrol HP Kamera

- Ekstensi island dan AppIndicator tidak seharusnya tampil bersamaan. Aplikasi memeriksa penanda `~/.cache/hp-kamera/island-active` (heartbeat; dianggap aktif bila diperbarui ≤ 8 dtk lalu) tiap 2 detik dan menyembunyikan AppIndicator (status PASSIVE) saat island aktif.
- Jika keduanya sempat muncul sesaat setelah login, tunggu ±2 detik sampai polling berikutnya; atau jalankan ulang `hp-kamera-app`:
  ```bash
  hp-kamera-app --quit; hp-kamera-app --tray &
  ```
- Pastikan tidak ada proses aplikasi lama yang belum dimatikan: `pgrep -af hp_kamera_app.py`.
- Jika island aktif tetapi ingin memakai AppIndicator cadangan, nonaktifkan ekstensi (`gnome-extensions disable hp-kamera@local` lalu logout/login) — aplikasi akan menampilkan AppIndicator kembali (status ACTIVE).

## Masih ada ikon HP Kamera ganda di menu aplikasi / dock

- Launcher lama `hp-kamera-start.desktop` dan `hp-kamera-stop.desktop` sudah dihapus oleh `install.sh`/`uninstall.sh`. Jalankan ulang `./install.sh` lalu cek:
  ```bash
  ls ~/.local/share/applications/hp-kamera*.desktop
  ls ~/Desktop/hp-kamera*.desktop 2>/dev/null
  ```
  Hanya `hp-kamera.desktop` yang boleh tersisa (satu di applications, satu salinan shortcut di Desktop).
- Segarkan database menu: `update-desktop-database ~/.local/share/applications`.
- Jika dock masih menampilkan nama `hp_kamera_app.py` atau ikon generik: pastikan aplikasi yang berjalan adalah versi terbaru (`hp-kamera-app --version` → `1.3.1`), launcher memuat `StartupWMClass=hp-kamera`, lalu tutup semua jendela HP Kamera dan buka lagi dari menu aplikasi. Proses baru menetapkan app_id/WM_CLASS `hp-kamera` saat mulai.

## Tema, bahasa, atau tombol keluar

- Tema (gelap/terang) dan bahasa (Indonesia/English) disimpan di `~/.config/hp-kamera/prefs.json`, mis. `{"theme":"light","lang":"en"}`. Aplikasi dan island membaca berkas yang sama; aplikasi memeriksa mtime tiap 2 detik dan island tiap polling.
- Jika tampilan tidak ikut berubah: pastikan berkas valid (nilai tema selain `dark`/`light` atau bahasa selain `id`/`en` otomatis dikembalikan ke default `dark`/`id`); ubah lewat tombol tema/bahasa di header jendela atau menu island. Menghapus berkas mengembalikan default.
- Tombol **×** di header hanya menyembunyikan jendela ke panel. Untuk menghentikan aplikasi panel sepenuhnya, gunakan tombol daya di header, tombol **Keluar aplikasi** di footer island, item **Keluar dari Panel** di menu AppIndicator/tray, atau `hp-kamera-app --quit`. Penanda `~/.cache/hp-kamera/island-hidden` membuat pil island ikut tersembunyi; membuka aplikasi lagi (launcher/tray) menghapus penanda dan memunculkan pil. Stream kamera dan layanan mode otomatis tidak ikut berhenti saat aplikasi panel ditutup; hentikan lewat `hp-kamera stop` bila perlu. Jika pil masih tertinggal setelah keluar pada versi lama, jalankan `./install.sh` lalu logout/login (atau muat ulang ekstensi).
- Jika island masih memakai tampilan/tombol versi lama setelah pembaruan: jalankan `./install.sh` lalu logout/login sekali. Untuk memperbarui jendela kontrol saja, `hp-kamera-app --quit` lalu buka ulang aplikasi sudah cukup.

## Jendela scrcpy tidak muncul atau kamera mati-hidup

- Jendela scrcpy sengaja tidak ditampilkan: backend menjalankan `scrcpy` dengan `--no-window --no-audio` (pratinjau ada di jendela kontrol). Ini normal.
- Bila kamera sempat mati-hidup berulang: pastikan memakai `hp-kamera` 1.3.1 (`hp-kamera version`) yang membungkus `scrcpy` dengan `stdbuf -oL -eL` dan membaca status sink v4l2 dengan benar. Jalankan ulang `./install.sh` bila versi masih lama.
- Bila ganti kamera/resolusi terasa lambat: start dingin lewat Wi-Fi bisa memakan ±10 detik saat pertama menghubungkan ADB, sedangkan ganti ukuran/kamera biasanya ±4–7 detik dan `stop` ±0,35 detik. Hindari mengetuk berulang saat aksi masih berjalan; di island klik berikutnya diantrikan otomatis.

## Ikon tidak muncul di top bar (mode AppIndicator cadangan)

- Pastikan ekstensi island tidak aktif (atau memang belum dimuat), lalu ekstensi Ubuntu AppIndicators aktif: `gnome-extensions list --enabled | grep -E "appindicators|hp-kamera"`.
- Pastikan aplikasi berjalan: `pgrep -af hp_kamera_app.py`.
- Coba jalankan dari terminal dengan `hp-kamera-app --tray &` dan lihat pesan kesalahan. Jika `ModuleNotFoundError: AyatanaAppIndicator3`, pasang `gir1.2-ayatanaappindicator3-0.1` (dan `python3-gi`, `gir1.2-gtk-3.0`).
- Jika ikon tampil kosong, tema ikon mungkin tidak memuat folder hicolor pengguna; jalankan `gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor`. Ikon juga tetap diambil dari cache tema aplikasi.
- Di GNOME Shell, AppIndicator kadang perlu beberapa detik untuk muncul setelah login; menu **Muat ulang status** membantu memastikan aplikasi hidup.

## `hp-kamera-app` tidak ditemukan di menu atau dari sesi desktop

- `~/.local/bin` mungkin belum masuk `PATH` desktop. Gunakan `~/.local/bin/hp-kamera-app` atau launcher `~/.local/share/applications/hp-kamera.desktop` (Exec-nya absolut).
- Jalankan ulang `./install.sh` setelah memperbarui kode.

## scrcpy gagal / `--video-source=camera` tidak dikenali

- Paket Ubuntu (`scrcpy 1.25`) terlalu tua. Pasang scrcpy ≥ 2.0 di `~/.local/opt/scrcpy-linux-x86_64-v5.1/` atau set `HP_KAMERA_SCRCPY`.
- Lihat `scrcpy.log` di `~/.local/state/hp-kamera/` untuk pesan dari scrcpy (mis. ukuran kamera tidak didukung → backend mencoba fallback 640×480/1280×720).
- Daftar ukuran kamera yang didukung HP: `scrcpy --list-camera-sizes` (kemudian gunakan `hp-kamera preset ...`).

## Mode otomatis tidak menyalakan kamera

```bash
systemctl --user status hp-kamera-auto.service
systemctl --user is-enabled hp-kamera-auto.service
tail -n 40 ~/.local/state/hp-kamera/daemon.log
```

- Jika `paused` ada, berarti kamera pernah dihentikan lewat `hp-kamera stop`; jalankan `hp-kamera start` atau `hp-kamera auto on` untuk melanjutkan.
- Jika layanan berhenti, `hp-kamera auto on` menulis ulang unit dan me-restart-nya.
- Setelah mengganti HP/lokasi backend, jalankan ulang `hp-kamera auto on` agar unit memakai path yang benar.

## Preferensi dan state saat ganti-ganti HP

- Backend menulis `last_args`, `wifi_addr`, dan penanda lain di `~/.local/state/hp-kamera/`. Menghapus direktori ini mereset semua preferensi (aplikasi tetap berjalan).
- Untuk menghapus semuanya saat mencabut aplikasi: `./uninstall.sh --purge`.

## Tidak bisa mengambil tangkapan layar GNOME

- Ini keterbatasan lingkungan uji (Wayland membatasi `Screenshot` D-Bus), bukan masalah aplikasi. Untuk memeriksa jendela secara manual, buka Panel Kontrol dari top bar.
