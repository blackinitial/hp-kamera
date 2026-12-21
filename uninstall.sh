#!/usr/bin/env bash
# Hapus HP Kamera (aplikasi panel + backend CLI) untuk pengguna saat ini.
# Data/state di ~/.local/state/hp-kamera tidak dihapus kecuali --purge.
set -euo pipefail

PURGE=0
[ "${1:-}" = "--purge" ] && PURGE=1

PREFIX="${PREFIX:-$HOME/.local}"
BIN_DIR="$PREFIX/bin"
LIB_DIR="$PREFIX/lib/hp-kamera"
APPS_DIR="$PREFIX/share/applications"
ICON_DIR="$PREFIX/share/icons/hicolor"
AUTOSTART_DIR="$HOME/.config/autostart"
DESKTOP_DIR="${XDG_DESKTOP_DIR:-$HOME/Desktop}"

EXT_UUID="hp-kamera@local"
EXT_DIR="$HOME/.local/share/gnome-shell/extensions/$EXT_UUID"
CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/hp-kamera"

echo "Menghapus HP Kamera dari $PREFIX ..."

# Hentikan aplikasi panel & daemon otomatis
pkill -f "$LIB_DIR/hp_kamera_app.py" 2>/dev/null || true
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user disable --now hp-kamera-auto.service >/dev/null 2>&1 || true
fi
rm -f "$HOME/.config/systemd/user/hp-kamera-auto.service"
if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload >/dev/null 2>&1 || true
fi
# Hentikan stream kamera yang tersisa
if [ -x "$BIN_DIR/hp-kamera" ]; then
  "$BIN_DIR/hp-kamera" stop >/dev/null 2>&1 || true
fi
pkill -f "scrcpy .*--v4l2-sink=/dev/video10" 2>/dev/null || true

rm -f "$BIN_DIR/hp-kamera-app" "$BIN_DIR/hp-kamera"
rm -rf "$LIB_DIR"
rm -f "$APPS_DIR/hp-kamera.desktop" \
      "$APPS_DIR/hp-kamera-start.desktop" \
      "$APPS_DIR/hp-kamera-stop.desktop" \
      "$AUTOSTART_DIR/hp-kamera-app.desktop" \
      "$DESKTOP_DIR/hp-kamera.desktop" \
      "$DESKTOP_DIR/hp-kamera-start.desktop" \
      "$DESKTOP_DIR/hp-kamera-stop.desktop" \
      "$ICON_DIR/scalable/apps/hp-kamera.svg" \
      "$ICON_DIR/scalable/status/"hp-kamera*-symbolic.svg
if command -v gnome-extensions >/dev/null 2>&1; then
  gnome-extensions disable "$EXT_UUID" >/dev/null 2>&1 || true
fi
if command -v gsettings >/dev/null 2>&1; then
  current="$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || true)"
  if [[ "$current" == *"'$EXT_UUID'"* ]]; then
    cleaned="$(printf '%s' "$current" | sed -E "s/'$EXT_UUID'(, )?//; s/, \]/]/; s/\[, /[/")"
    gsettings set org.gnome.shell enabled-extensions "$cleaned" >/dev/null 2>&1 || true
  fi
fi
rm -rf "$EXT_DIR"
rm -f "$CACHE_DIR/island-active" "$CACHE_DIR/island-hidden" "$CACHE_DIR"/island-*.pid
rmdir "$CACHE_DIR" 2>/dev/null || true
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "$ICON_DIR" >/dev/null 2>&1 || true
fi

if [ "$PURGE" -eq 1 ]; then
  rm -rf "${XDG_STATE_HOME:-$HOME/.local/state}/hp-kamera"
  echo "State & log pengguna dihapus (--purge)."
else
  echo "State & log dipertahankan di ${XDG_STATE_HOME:-$HOME/.local/state}/hp-kamera"
  echo "  (jalankan ./uninstall.sh --purge untuk menghapusnya juga)."
fi
echo "Modul v4l2loopback & konfigurasi /etc tidak diubah."
