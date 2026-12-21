#!/usr/bin/env bash
# Pasang HP Kamera (backend CLI + aplikasi panel top bar GTK) untuk pengguna saat ini.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
BIN_DIR="$PREFIX/bin"
LIB_DIR="$PREFIX/lib/hp-kamera"
APPS_DIR="$PREFIX/share/applications"
ICON_DIR="$PREFIX/share/icons/hicolor"
AUTOSTART_DIR="$HOME/.config/autostart"
EXT_UUID="hp-kamera@local"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"

echo "Memasang HP Kamera ke $PREFIX ..."

# Cek dependensi penting (peringatan, bukan pengganti dokumentasi)
missing=()
for cmd in python3 adb scrcpy v4l2-ctl; do
  command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
done
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); gi.require_version("AyatanaAppIndicator3","0.1")' >/dev/null 2>&1; then
  missing+=("python3-gi/gir1.2-ayatanaappindicator3-0.1")
fi
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gst","1.0"); from gi.repository import Gst; Gst.init(None)' >/dev/null 2>&1; then
  missing+=("gir1.2-gstreamer-1.0")
fi
for plug in v4l2src videoconvert videoscale videorate appsink; do
  if ! gst-inspect-1.0 "$plug" >/dev/null 2>&1; then
    missing+=("gstreamer1.0-plugins-base/good ($plug)")
    break
  fi
done
if ! /usr/bin/python3 -c 'from PIL import Image' >/dev/null 2>&1; then
  missing+=("python3-pil (opsional: sudut pratinjau membulat)")
fi
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Peringatan: komponen berikut belum terdeteksi: ${missing[*]}"
  echo "Lihat docs/INSTALL.md untuk paket apt yang dibutuhkan."
fi

mkdir -p "$BIN_DIR" "$LIB_DIR" "$APPS_DIR" "$ICON_DIR/scalable/apps" "$ICON_DIR/scalable/status"

# 1) Backend CLI
install -m 0755 "$ROOT/bin/hp-kamera" "$BIN_DIR/hp-kamera"

# 2) Kode aplikasi Python + CSS
install -m 0644 "$ROOT/src/hp_kamera_ctl.py" "$LIB_DIR/hp_kamera_ctl.py"
install -m 0644 "$ROOT/src/hp_kamera_prefs.py" "$LIB_DIR/hp_kamera_prefs.py"
install -m 0644 "$ROOT/src/hp_kamera_preview.py" "$LIB_DIR/hp_kamera_preview.py"
install -m 0644 "$ROOT/src/hp_kamera_app.py" "$LIB_DIR/hp_kamera_app.py"
install -m 0644 "$ROOT/data/style.css" "$LIB_DIR/style.css"

# 3) Wrapper perintah hp-kamera-app (PATH sesi desktop belum tentu memuat ~/.local/bin)
cat >"$BIN_DIR/hp-kamera-app" <<EOF
#!/usr/bin/env bash
exec /usr/bin/python3 "$LIB_DIR/hp_kamera_app.py" "\$@"
EOF
chmod 0755 "$BIN_DIR/hp-kamera-app"

# 4) Ikon
install -m 0644 "$ROOT/data/icons/hicolor/scalable/apps/hp-kamera.svg" \
  "$ICON_DIR/scalable/apps/hp-kamera.svg"
install -m 0644 "$ROOT/data/icons/hicolor/scalable/status/"*.svg \
  "$ICON_DIR/scalable/status/"
if [ -f /usr/share/icons/hicolor/index.theme ] && [ ! -f "$ICON_DIR/index.theme" ]; then
  cp /usr/share/icons/hicolor/index.theme "$ICON_DIR/index.theme"
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$ICON_DIR" >/dev/null 2>&1 || true
fi

# 5) Launcher aplikasi (Exec absolut agar tak bergantung PATH sesi desktop)
sed "s|^Exec=.*|Exec=$BIN_DIR/hp-kamera-app|" "$ROOT/data/hp-kamera.desktop" \
  >"$APPS_DIR/hp-kamera.desktop"
chmod 0644 "$APPS_DIR/hp-kamera.desktop"
# Bersihkan launcher lama (dulu ada entri Mulai/Stop terpisah)
rm -f "$APPS_DIR/hp-kamera-start.desktop" "$APPS_DIR/hp-kamera-stop.desktop"
if command -v desktop-file-validate >/dev/null 2>&1; then
  desktop-file-validate "$APPS_DIR/hp-kamera.desktop" || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

# 6) Autostart panel top bar (bisa dimatikan dari jendela aplikasi)
mkdir -p "$AUTOSTART_DIR"
sed -e "s|^Exec=.*|Exec=$BIN_DIR/hp-kamera-app --tray|" \
    -e "s|^Icon=.*|Icon=hp-kamera|" \
    "$ROOT/data/hp-kamera-autostart.desktop" >"$AUTOSTART_DIR/hp-kamera-app.desktop"
chmod 0644 "$AUTOSTART_DIR/hp-kamera-app.desktop"

# 7) Shortcut Desktop (opsional, kalau folder Desktop ada)
DESKTOP_DIR="${XDG_DESKTOP_DIR:-$HOME/Desktop}"
if [ -d "$DESKTOP_DIR" ]; then
  cp "$APPS_DIR/hp-kamera.desktop" "$DESKTOP_DIR/hp-kamera.desktop"
  chmod 0755 "$DESKTOP_DIR/hp-kamera.desktop"
  rm -f "$DESKTOP_DIR/hp-kamera-start.desktop" "$DESKTOP_DIR/hp-kamera-stop.desktop"
  if command -v gio >/dev/null 2>&1; then
    gio set "$DESKTOP_DIR/hp-kamera.desktop" metadata::trusted true >/dev/null 2>&1 || true
  fi
fi

# 8) Ekstensi island GNOME Shell (UI top bar modern; AppIndicator jadi cadangan)
mkdir -p "$EXT_DIR"
for file in metadata.json extension.js stylesheet.css; do
  install -m 0644 "$ROOT/extension/$file" "$EXT_DIR/$file"
done
# GNOME Shell yang sudah berjalan tidak memindai ulang folder ekstensi baru,
# jadi daftarkan langsung UUID-nya; CLI gnome-extensions dipakai bila sudah ada.
if command -v gsettings >/dev/null 2>&1; then
  current="$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || echo '@as []')"
  case "$current" in
    *"'$EXT_UUID'"*) ;;
    "@as []"|"[]"|"") gsettings set org.gnome.shell enabled-extensions "['$EXT_UUID']" || true ;;
    \[*\]) gsettings set org.gnome.shell enabled-extensions "${current%]}, '$EXT_UUID']" || true ;;
  esac
fi
if command -v gnome-extensions >/dev/null 2>&1; then
  gnome-extensions enable "$EXT_UUID" >/dev/null 2>&1 || true
fi

echo
echo "Selesai dipasang:"
echo "  CLI      : $BIN_DIR/hp-kamera"
echo "  Panel app: $BIN_DIR/hp-kamera-app"
echo "  Launcher : $APPS_DIR/hp-kamera.desktop"
echo "  Island   : $EXT_DIR"
echo "  Autostart: $AUTOSTART_DIR/hp-kamera-app.desktop"
echo
echo "Jalankan sekarang:"
echo "  hp-kamera-app --tray &     # siapkan panel (island/ikon muncul di top bar)"
echo "  atau cari 'HP Kamera' di menu aplikasi"
echo
echo "Catatan: Island top bar baru dimuat GNOME Shell setelah logout & login sekali."
echo "Sampai saat itu ikon panel AppIndicator tetap dipakai sebagai cadangan."
echo "Backend tetap butuh scrcpy >= 2.0 + modul v4l2loopback."
echo "Lihat docs/INSTALL.md untuk persiapan modul & scrcpy."
