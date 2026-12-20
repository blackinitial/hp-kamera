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
hp-kamera pair 192.168.43.129:37821 123456   # atau berikan langsung
```

Setelah dipasangkan, `hp-kamera` menyimpan alamat ADB nirkabel dan menemukannya kembali otomatis.

> **Penting:** layar HP sebaiknya terbuka dan tidak terkunci selama kamera dipakai. Aplikasi menampilkan peringatan **Layar HP terkunci** dan daemon menyegarkan stream begitu layar dibuka.

## 2. Ikon top bar dan menunya

Ikon status di top bar berubah sesuai keadaan:

| Ikon | Warna/arti | Keadaan |
|---|---|---|
| Kamera dengan titik | Biru — aktif | Stream kamera berjalan |
| Kamera biasa | Netral — menunggu | HP terhubung, stream belum menyala (mis. mode otomatis mati) |
| Kamera dicoret | Abu — mati | Menunggu HP atau kamera dijeda |
| Segitiga peringatan | Oranye | Layar HP terkunci / izin debugging belum diberikan |

Klik ikon untuk membuka menu:

- **Baris status** (nonaktif) — mis. `Kamera aktif — Infinix X6853`, `Menunggu HP`, `Layar HP terkunci`.
- **Kamera menyala** — centang untuk menyalakan stream, hilangkan centang untuk menghentikannya. Saat mode otomatis aktif, menghentikan kamera akan menjeda daemon sampai Anda menyalakannya lagi.
- **Kamera → Depan (selfie) / Belakang** — mengganti kamera. Jika stream sedang aktif, stream dimulai ulang dengan kamera baru.
- **Resolusi → 1280 × 720 (HD), 640 × 480 (VGA), 1280 × 960 (4:3), 1920 × 1080 (Full HD)** — mengganti resolusi. Pilihan disimpan sebagai default berikutnya.
- **Mode otomatis (deteksi HP)** — menyalakan/mematikan layanan `hp-kamera-auto.service`.
- **Panel Kontrol…** — membuka jendela kontrol.
- **Muat ulang status** — memaksa pembacaan status backend.
- **Keluar dari Panel** — menutup aplikasi panel (stream dan daemon yang sedang berjalan tidak dihentikan).

## 3. Jendela kontrol

Buka lewat **Panel Kontrol…** di menu top bar atau dengan menjalankan `hp-kamera-app` tanpa `--tray`. Jendela memakai tema gelap *deep slate* dengan motion halus dan **tidak menduplikasi tombol**: semua aksi penting ada di satu tempat.

### Kolom kiri — pratinjau & status

- **Panggung pratinjau** menampilkan **kamera yang sedang aktif** secara langsung dari `HP_Kamera` (rasio aspek mengikuti format nyata perangkat; feed 4:3/16:9 di-*letterbox* rapi).
  - Pil **LIVE** berdenyut di kiri atas saat frame mengalir; berubah menjadi peringatan (`MENYAMBUNGKAN`, `LAYAR TERKUNCI`, `TANPA PRATINJAU`) bila perlu.
  - Bar info di bawah menampilkan model HP, kamera aktif, resolusi nyata, dan mode koneksi (USB/Wi-Fi).
  - Saat kamera belum aktif, tampil **placeholder** yang menjelaskan keadaan (`Menunggu HP`, `HP terhubung`, `Kamera dihentikan`, `Layar HP terkunci`, `Izin debugging diperlukan`) dengan ikon dan saran langkah.
  - Jika GStreamer belum terpasang, muncul placeholder `Pratinjau tidak tersedia` berisi petunjuk paket yang perlu dipasang.
- **Tombol utama** — satu tombol besar **Mulai Kamera** / **Hentikan Kamera**; saat aksi berjalan ikon berubah menjadi spinner.
- **Tile informasi** — **Koneksi** (jenis + serial ADB), **Layar HP** (Terbuka/Terkunci), dan **Kamera virtual** (label + path perangkat).

### Panel kanan — kontrol

- **Kamera** — tombol tersegmentasi **Depan / Belakang**.
- **Resolusi** — chip 2×2: `720p · HD 16:9`, `480p · VGA 4:3`, `960p · 4:3`, `1080p · FHD 16:9`. Mengganti kamera/resolusi saat stream aktif otomatis memulai ulang stream dengan pilihan baru; saat tidak aktif pilihan disimpan sebagai default.
- **Mode otomatis** — menyalakan/mematikan layanan `hp-kamera-auto.service`.
- **Jalankan saat login** — mengatur berkas autostart `~/.config/autostart/hp-kamera-app.desktop`.
- **Kartu tips** — pengingat memilih kamera `HP_Kamera` di Zoom/Meet/browser.
- **Footer** — ringkasan format video nyata (mis. `Format 640×480 · YU12`) dan versi aplikasi.

### Perilaku jendela

- Hanya ada tombol **tutup** di headerbar. Menutup jendela (tombol × atau Alt+F4) menyembunyikannya ke panel; aplikasi dan stream tetap hidup di top bar.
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
