# Panduan Penggunaan

## 1. Menyiapkan HP

1. Di HP: **Setelan → Tentang ponsel → nomor bentukan (build number) 7×** untuk mengaktifkan Opsi pengembang.
2. Aktifkan **USB debugging** dan **Debugging nirkabel** (Android 11+).
3. Sambungkan HP ke PC dengan kabel USB data, lalu ketuk **Izinkan** pada dialog *Allow USB debugging*.
4. Sambungkan PC dan HP ke jaringan Wi-Fi yang sama bila ingin lepas kabel. Saat HP terhubung USB dan punya IP satu subnet dengan PC, backend otomatis memindahkannya ke ADB nirkabel.

Tanpa kabel sama sekali (Android 11+):

1. Buka **Debugging nirkabel** di HP, pilih **Pair device with pairing code**.
2. Jalankan:

```bash
hp-kamera pair                 # memakai IP:port + kode dari layar HP (panduan interaktif)
hp-kamera pair 192.168.1.50:37821 123456   # atau berikan langsung
```

Setelah dipasangkan, `hp-kamera` menyimpan alamat ADB nirkabel dan menemukannya kembali otomatis.

> **Penting:** layar HP sebaiknya terbuka dan tidak terkunci selama kamera dipakai. Aplikasi menampilkan peringatan **Layar HP terkunci** dan daemon menyegarkan stream begitu layar dibuka.

## 2. Island di top bar dan menunya

HP Kamera menampilkan **satu pil island** modern di top bar GNOME (ekstensi `hp-kamera@local`). Pil berubah warna dan label sesuai keadaan:

| Label pil | Warna/titik | Keadaan |
|---|---|---|
| `LIVE` | Gradien biru–cyan, ikon kamera putih, titik hijau berdenyut | Stream kamera aktif |
| `Siap` | Titik biru | HP terhubung, kamera belum menyala (mis. mode otomatis mati) |
| `Periksa` | Gradien/titik amber | Layar HP terkunci atau izin debugging belum diberikan |
| `Kamera` | Netral, titik abu | Menunggu HP atau kamera dijeda |

Klik pil untuk membuka popup menu island:

- **Header status** — titik status, judul (mis. `Kamera aktif`, `HP terhubung`, `Layar HP terkunci`, `Menunggu HP`), baris info model · kamera · resolusi, dan badge status (`LIVE`, `SIAP`, `KUNCI`, `IZIN`, `JEDA`, `OFF`).
- **Tombol utama** — `Hentikan kamera` (merah) saat aktif atau `Mulai kamera` (biru–cyan) saat mati; saat aksi berjalan label berubah (`Menyalakan…`, `Menghentikan…`, `Menerapkan…`).
- **Panel** — membuka jendela kontrol lengkap dengan pratinjau kamera.
- **Kamera** — tombol tersegmentasi `Depan` / `Belakang`; saat stream aktif, memilih kamera memulai ulang stream dengan kamera baru.
- **Resolusi** — chip 2×2 `720p (HD 16:9)`, `480p (VGA 4:3)`, `960p (4:3)`, `1080p (FHD 16:9)`; pilihan disimpan sebagai default berikutnya.
- **Mode otomatis** — switch untuk menyalakan/mematikan layanan `hp-kamera-auto.service` (label menu AppIndicator: **Mode otomatis (deteksi HP)**).

Aksi kamera, pilihan kamera/resolusi, dan mode otomatis memakai CLI `hp-kamera`; tombol **Panel** dan **Keluar aplikasi** memanggil `hp-kamera-app`, sedangkan tema/bahasa ditulis langsung ke `~/.config/hp-kamera/prefs.json`. Status diperbarui otomatis tiap ±2,5 detik dan saat menu dibuka.

### Tema dan bahasa di island

- Tombol **tema** (ikon matahari di mode gelap, bulan di mode terang) ada di header popup menu; pil top bar dan popup ikut berubah antara kaca gelap dan kaca terang.
- Tombol **bahasa** ada di footer menu (`English` saat bahasa Indonesia, `Bahasa Indonesia` saat bahasa Inggris). Seluruh label menu, pil (`Siap`/`Ready`, `Periksa`/`Check`, `Kamera`), badge, dan tooltip ikut berganti bahasa.
- Tombol **Keluar aplikasi** / **Quit app** di footer menutup aplikasi panel, menghapus pil island dari top bar, dan menghentikan pratinjau (setara `hp-kamera-app --quit`). Stream kamera yang sedang berjalan dan layanan mode otomatis tidak ikut dihentikan — gunakan **Hentikan kamera** atau `hp-kamera stop` bila ingin mematikannya. Membuka aplikasi lagi memunculkan kembali pil; menutup menu saja tidak menghentikan aplikasi.
- Tema dan bahasa disimpan di `~/.config/hp-kamera/prefs.json` (`{"theme":"dark|light","lang":"id|en"}`) sehingga pilihan dari jendela kontrol langsung terbaca island dan sebaliknya.

### Cadangan AppIndicator

Bila ekstensi island belum dimuat (mis. baru `./install.sh` dan belum logout/login) atau tidak tersedia, aplikasi menampilkan ikon panel AppIndicator klasik dengan aksi yang sama: status, **Kamera menyala**, pilihan **Kamera** & **Resolusi**, **Mode otomatis**, **Panel Kontrol…**, **Muat ulang status**, dan **Keluar dari Panel**. Begitu island aktif, ikon AppIndicator disembunyikan otomatis (status PASSIVE, tanpa ikon ganda) — tidak pernah ada dua kontrol HP Kamera sekaligus di top bar.

### Ikon di dock dan menu aplikasi

Hanya ada satu launcher **HP Kamera** di menu aplikasi. Saat jendela Panel Kontrol terbuka, dock menampilkan ikon dan nama **HP Kamera** — bukan `hp_kamera_app.py`.

## 3. Jendela kontrol

Buka lewat tombol **Panel** di popup island (atau **Panel Kontrol…** pada menu AppIndicator cadangan), atau dengan menjalankan `hp-kamera-app` tanpa `--tray`. Jendela memakai sudut membulat di keempat sisi, tema gelap *deep slate* atau terang, motion halus, dan **tidak menduplikasi tombol**: semua aksi penting ada di satu tempat.

Di headerbar terdapat tombol-tombol berikut (dari kiri ke kanan):

- **Keluar aplikasi** (ikon daya) — menutup aplikasi panel dan menyembunyikan pil top bar; stream kamera dan layanan mode otomatis tidak ikut dihentikan. Tooltip `Keluar dari aplikasi` / `Quit the application`.
- **Bahasa** (`ID`/`EN`) — berganti Indonesia ↔ English; label, menu tray, tooltip, placeholder, dan tombol ikut berubah.
- **Tema** (matahari di mode gelap, bulan di mode terang) — berganti gelap ↔ terang; tooltip `Mode terang`/`Mode gelap` atau `Light mode`/`Dark mode`.
- **Tutup** (×) — menyembunyikan jendela ke panel; aplikasi dan stream tetap berjalan.

Perubahan tema/bahasa langsung ditulis ke `~/.config/hp-kamera/prefs.json`; bila diubah dari island, jendela mengikuti dalam ≤ 2 detik. Untuk keluar total dari terminal: `hp-kamera-app --quit`.

### Kolom kiri — pratinjau & status

- **Panggung pratinjau** menampilkan **kamera yang sedang aktif** secara langsung dari `HP_Kamera` (rasio aspek mengikuti format nyata perangkat; feed 4:3/16:9 di-*letterbox* rapi).
  - Pil **LIVE** berdenyut di kiri atas saat frame mengalir; berubah menjadi peringatan (`MENYAMBUNGKAN`, `LAYAR TERKUNCI`, `TANPA PRATINJAU`) bila perlu.
  - Bar info di bawah menampilkan model HP, kamera aktif, resolusi nyata, dan mode koneksi (USB/Wi-Fi).
  - Saat kamera belum aktif, tampil **placeholder** yang menjelaskan keadaan (`Menunggu HP`, `HP terhubung`, `Kamera dihentikan`, `Layar HP terkunci`, `Izin debugging diperlukan`) dengan ikon dan saran langkah.
  - Jika GStreamer belum terpasang, muncul placeholder `Pratinjau tidak tersedia` berisi petunjuk paket yang perlu dipasang.
- **Tombol utama** — satu tombol besar **Mulai Kamera** / **Hentikan Kamera**; saat aksi berjalan ikon berubah menjadi spinner.
- Panggung pratinjau tetap gelap di mode terang maupun gelap agar frame kamera dan teks placeholder selalu kontras.
- **Tile informasi** — **Koneksi** (jenis + serial ADB), **Layar HP** (Terbuka/Terkunci), dan **Kamera virtual** (label + path perangkat).

### Panel kanan — kontrol

- **Kamera** — tombol tersegmentasi **Depan / Belakang**.
- **Resolusi** — chip 2×2: `720p · HD 16:9`, `480p · VGA 4:3`, `960p · 4:3`, `1080p · FHD 16:9`. Mengganti kamera/resolusi saat stream aktif langsung memulai ulang stream dengan pilihan baru dalam satu perintah (tanpa kembali ke kamera lain); saat tidak aktif pilihan disimpan sebagai default.
- **Mode otomatis** — menyalakan/mematikan layanan `hp-kamera-auto.service`.
- **Jalankan saat login** — mengatur berkas autostart `~/.config/autostart/hp-kamera-app.desktop`.
- **Kartu tips** — pengingat memilih kamera `HP_Kamera` di Zoom/Meet/browser.
- **Footer** — ringkasan format video nyata (mis. `Format 640×480 · YU12`) dan versi aplikasi.

### Perilaku jendela

- Hanya ada satu tombol **tutup** (×) di headerbar. Menutup jendela (tombol × atau Alt+F4) menyembunyikannya ke panel; aplikasi dan stream tetap hidup di top bar. Untuk mematikan aplikasi panel sepenuhnya, pakai tombol **daya** di header, tombol **Keluar aplikasi** di footer island, item **Keluar dari Panel** di menu AppIndicator/tray, atau `hp-kamera-app --quit`; pil island ikut hilang dan muncul lagi saat aplikasi dibuka kembali. Stream kamera tetap berjalan setelah aplikasi panel ditutup — hentikan lewat tombol **Hentikan Kamera** atau `hp-kamera stop` bila tidak dipakai.
- Pratinjau hanya berjalan saat jendela terlihat; menyembunyikan jendela menghentikan pembacaan `/dev/video10` sampai jendela dibuka lagi.
- Status diperbarui otomatis setiap 2 detik. Baris error backend muncul dengan animasi slide tanpa menggeser kontrol secara tiba-tiba; selama aksi berjalan semua kontrol dinonaktifkan sementara.

## 4. Mode otomatis

```bash
hp-kamera auto on      # aktifkan layanan systemd --user hp-kamera-auto.service
hp-kamera auto status
hp-kamera auto off
```

Saat aktif, daemon `hp-kamera daemon` memantau HP:

- Begitu HP terdeteksi dalam keadaan layar terbuka, kamera langsung dinyalakan memakai pilihan terakhir (`hp-kamera preset`).
- Jika HP mengunci di tengah jalan, daemon menunggu sampai layar dibuka lalu menyegarkan stream.
- Jika HP di-reboot (ADB TCP putus), sambungkan kabel USB sekali atau pasangkan ulang; daemon akan menemukannya lagi.
- `hp-kamera stop` menjeda daemon (berkas `~/.local/state/hp-kamera/paused`), `hp-kamera start` atau tombol Mulai Kamera melanjutkannya.

## 5. Perintah CLI

```bash
hp-kamera start [depan|belakang] [LEBARxTINGGI]   # cari HP & mulai stream (default depan 1280x720)
hp-kamera stop                                    # hentikan stream (menjeda mode otomatis)
hp-kamera preset [depan|belakang] [LEBARxTINGGI]  # simpan pilihan tanpa start
hp-kamera auto [on|off|status]                    # layanan otomatis systemd --user
hp-kamera wifi [on|off]                           # paksa pindah ke ADB Wi-Fi / kembali ke USB
hp-kamera pair [ip:port] [kode]                   # pasangkan debugging nirkabel Android 11+
hp-kamera status [--json]                         # status HP, koneksi, mode otomatis, stream
hp-kamera version
```

Contoh:

```bash
hp-kamera preset belakang 1920x1080
hp-kamera start
hp-kamera status --json | python3 -m json.tool
hp-kamera-app --version        # HP Kamera 1.3.1
hp-kamera-app --quit           # hentikan aplikasi panel yang sedang berjalan
```

Variabel `HP_KAMERA_SERIAL` memilih HP tertentu bila lebih dari satu perangkat ADB terhubung.

## 6. Memakai di Zoom, browser, dan SSCASN

1. Pastikan `hp-kamera status` menunjukkan stream aktif (`HP_Kamera` di `/dev/video10`).
2. Di aplikasi tujuan, pilih kamera bernama **`HP_Kamera`** (bukan kamera internal laptop).
   - **Zoom:** Settings → Video → Camera → `HP_Kamera`.
   - **Google Chrome/Chromium:** izinkan kamera untuk situs; pilih `HP_Kamera` pada prompt atau ikon kamera di address bar.
   - **OBS:** Sources → Video Capture Device → `HP_Kamera`.
3. Jangan jalankan dua aplikasi yang membuka `/dev/video10` bersamaan.

### SSCASN (daftar-sscasn.bkn.go.id)

Halaman SSCASN meminta kamera dengan constraint:

```js
{ video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } }, audio: false }
```

Stream `HP_Kamera` kompatibel dengan permintaan tersebut. Tips:

- Mulai kamera lebih dulu (**Kamera menyala** atau biarkan mode otomatis bekerja), baru buka halaman SSCASN dan izinkan kamera. Pratinjau di jendela kontrol dapat dipakai untuk memastikan gambar sudah mengalir (pil **LIVE**) sebelum membuka SSCASN.
- Jika muncul `NotReadableError: Could not start video source`, kemungkinan perangkat virtual masih dipegang proses lain (tab lain, Zoom, atau sisa Chrome uji). Tutup pemakai lain, atau hentikan lalu nyalakan ulang kamera dari panel.
- Untuk swafoto, kamera **Depan (selfie)** biasanya paling sesuai. Resolusi 1280×720 atau 640×480 sama-sama dapat diskalakan oleh situs ke 640×480.
- Pastikan layar HP tidak terkunci; jika terkunci, buka kuncinya dan tunggu beberapa detik sampai stream disegarkan.
