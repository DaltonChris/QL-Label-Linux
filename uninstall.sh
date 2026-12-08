#!/usr/bin/env bash
# Remove qllabel. Pass --udev to also remove the udev rule (needs sudo). Add --purge to delete settings.
set -euo pipefail
PREFIX="${PREFIX:-$HOME/.local}"
REMOVE_UDEV=0; PURGE=0
for a in "$@"; do
  case "$a" in
    --prefix=*) PREFIX="${a#*=}" ;;
    --udev) REMOVE_UDEV=1 ;;
    --purge) PURGE=1 ;;
    *) echo "usage: uninstall.sh [--prefix=DIR] [--udev] [--purge]"; exit 2 ;;
  esac
done
rm -rf "$PREFIX/share/qllabel"
rm -f "$PREFIX/bin/qllabel" "$PREFIX/share/applications/qllabel.desktop" \
      "$PREFIX/share/icons/hicolor/scalable/apps/qllabel.svg"
if [ "$REMOVE_UDEV" -eq 1 ]; then
  sudo rm -f /etc/udev/rules.d/70-brother-ql.rules
  sudo udevadm control --reload-rules
fi
if [ "$PURGE" -eq 1 ]; then
  rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/qllabel"
fi
echo "qllabel removed."
