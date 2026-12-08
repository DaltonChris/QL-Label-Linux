#!/usr/bin/env bash
# qllabel installer - installs into a private virtualenv, adds a launcher, menu entry and udev rule.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
WITH_UDEV=1
INSTALL_DEPS=0

usage() {
  cat <<USAGE
Usage: install.sh [options]
  --prefix DIR     install under DIR (default: \$HOME/.local)
  --no-udev        do not install the udev rule (needs sudo)
  --install-deps   install system packages first (apt/dnf/pacman/zypper, needs sudo)
  -h, --help       show this help
USAGE
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    --no-udev) WITH_UDEV=0; shift ;;
    --install-deps) INSTALL_DEPS=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mwarning:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  command -v sudo >/dev/null 2>&1 && SUDO="sudo"
fi

if [ "$INSTALL_DEPS" -eq 1 ]; then
  say "Installing system packages"
  [ -n "$SUDO" ] || [ "$(id -u)" -eq 0 ] || die "need root or sudo for --install-deps"
  if command -v apt-get >/dev/null 2>&1; then
    $SUDO apt-get update
    $SUDO apt-get install -y python3 python3-venv python3-pip libusb-1.0-0 libxcb-cursor0 \
      libxkbcommon-x11-0 libegl1 libfontconfig1 libdbus-1-3 fonts-dejavu-core
  elif command -v dnf >/dev/null 2>&1; then
    $SUDO dnf install -y python3 python3-pip libusb1 xcb-util-cursor libxkbcommon-x11 mesa-libEGL fontconfig dejavu-sans-fonts
  elif command -v pacman >/dev/null 2>&1; then
    $SUDO pacman -S --needed --noconfirm python python-pip libusb xcb-util-cursor libxkbcommon-x11 fontconfig ttf-dejavu
  elif command -v zypper >/dev/null 2>&1; then
    $SUDO zypper install -y python3 python3-pip libusb-1_0-0 libxcb-cursor0 libxkbcommon-x11-0 fontconfig dejavu-fonts
  else
    warn "unknown package manager; install Python 3.9+, venv, libusb-1.0 and Qt xcb libraries manually"
  fi
fi

command -v python3 >/dev/null 2>&1 || die "python3 not found (try: install.sh --install-deps)"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || die "Python 3.9 or newer is required"

APP_DIR="$PREFIX/share/qllabel"
VENV="$APP_DIR/venv"
BIN_DIR="$PREFIX/bin"

say "Creating virtual environment in $VENV"
mkdir -p "$APP_DIR" "$BIN_DIR"
python3 -m venv "$VENV" || die "could not create a venv (Debian/Ubuntu: sudo apt install python3-venv)"

say "Installing qllabel and its dependencies (PySide6 is a large download)"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet "$SRC"

say "Creating launcher $BIN_DIR/qllabel"
ln -sf "$VENV/bin/qllabel" "$BIN_DIR/qllabel"

say "Installing menu entry and icon"
ICON_DIR="$PREFIX/share/icons/hicolor/scalable/apps"
APPS_DIR="$PREFIX/share/applications"
mkdir -p "$ICON_DIR" "$APPS_DIR"
install -m 644 "$SRC/src/qllabel/data/qllabel.svg" "$ICON_DIR/qllabel.svg"
sed "s|^Exec=.*|Exec=$BIN_DIR/qllabel gui %f|" "$SRC/packaging/qllabel.desktop" > "$APPS_DIR/qllabel.desktop"
chmod 644 "$APPS_DIR/qllabel.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true

if [ "$WITH_UDEV" -eq 1 ]; then
  say "Installing udev rule so you can use the printer without root"
  RULE_SRC="$SRC/packaging/70-brother-ql.rules"
  RULE_DST="/etc/udev/rules.d/70-brother-ql.rules"
  if [ "$(id -u)" -eq 0 ] || [ -n "$SUDO" ]; then
    if $SUDO install -m 644 "$RULE_SRC" "$RULE_DST" \
       && $SUDO udevadm control --reload-rules \
       && $SUDO udevadm trigger --subsystem-match=usb --action=add; then
      echo "   installed $RULE_DST"
    else
      warn "could not install the udev rule. Run manually:  sudo cp $RULE_SRC $RULE_DST && sudo udevadm control --reload-rules"
    fi
  else
    warn "sudo not available. As root, copy $RULE_SRC to $RULE_DST and run: udevadm control --reload-rules"
  fi
fi

say "Verifying the installation"
"$VENV/bin/python" - <<'PY'
import qllabel, usb.core, numpy, qrcode, barcode, pypdfium2
from PySide6 import QtWidgets
print("   qllabel", qllabel.__version__, "- all modules import fine")
PY

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) warn "$BIN_DIR is not on your PATH. Add it, or launch from the application menu." ;;
esac

cat <<DONE

Installed. Next steps:
  1. Turn the printer on and make sure the 'Editor Lite' LED is OFF
     (hold the Editor Lite button until the green LED goes out - otherwise it shows up as a USB drive).
  2. Replug the USB cable once so the new permissions apply.
  3. Run:   qllabel status           (should report: 62 mm x 100 mm die-cut)
  4. Run:   qllabel test-pattern     (prints the calibration label)
  5. Start the designer:  qllabel     (or use the application menu)
If the test label prints upside-down or mirrored, tick the matching option in Printer > Settings.
DONE
