#!/usr/bin/env bash
# Build dist/qllabel-<version>-installer.run, a single self-extracting installer file.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VER="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
NAME="qllabel-$VER"
OUT="dist/$NAME-installer.run"
mkdir -p dist
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir "$STAGE/$NAME"
tar --exclude='__pycache__' --exclude='*.egg-info' --exclude='.pytest_cache' --exclude='dist' \
    --exclude='build' --exclude='.git' --exclude='*.pyc' -cf - . | tar -xf - -C "$STAGE/$NAME"
tar -czf "$STAGE/payload.tgz" -C "$STAGE" "$NAME"
cat > "$OUT" <<'HEADER'
#!/usr/bin/env bash
# qllabel self-extracting installer. Options are passed to install.sh (try --help).
set -euo pipefail
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
START="$(awk '/^__ARCHIVE_BELOW__$/ {print NR + 1; exit 0}' "$0")"
tail -n +"$START" "$0" | tar -xz -C "$TMP"
"$TMP"/qllabel-*/install.sh "$@"
exit $?
__ARCHIVE_BELOW__
HEADER
cat "$STAGE/payload.tgz" >> "$OUT"
chmod +x "$OUT"
tar -czf "dist/$NAME.tar.gz" -C "$STAGE" "$NAME"
echo "built $OUT ($(du -h "$OUT" | cut -f1)) and dist/$NAME.tar.gz"
