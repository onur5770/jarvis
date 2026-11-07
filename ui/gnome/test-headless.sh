#!/usr/bin/env bash
# Eklentiyi GÖRÜNMEZ ayrı bir GNOME oturumunda dener; gerçek oturuma, ayarlara, ekrana dokunmaz.
#   ./test-headless.sh senaryo.sh      → senaryo, test oturumunun içinde çalışır
# Senaryoda kullanılabilecekler: shot <dosya.png>, js '<kod>', jarvis_start, jcall <Metot> [arg]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
WORK="${JARVIS_TEST_DIR:-$(mktemp -d)}"
# Önce sözdizimi denetimi: tek bir yazım hatası bütün eklentiyi düşürür
for f in "$HERE"/jarvis@onur.local/*.js "$HERE"/jarvis@onur.local/impl/*.js; do
  node --check --input-type=module < "$f" || { echo "!! sözdizimi hatası: $f"; exit 1; }
done
mkdir -p "$WORK/data/gnome-shell/extensions" "$WORK/config/dconf" "$WORK/cache" "$WORK/shots"
ln -sfn "$HERE/jarvis@onur.local" "$WORK/data/gnome-shell/extensions/jarvis@onur.local"
ln -sfn "$HERE/dev/jarvis-dev@local" "$WORK/data/gnome-shell/extensions/jarvis-dev@local"
echo "user-db:jarvistest" > "$WORK/dconf-profile"
export JARVIS_TEST_DIR="$WORK" JARVIS_ROOT="$ROOT" SCENARIO="$(realpath "$1")"
export XDG_DATA_HOME="$WORK/data" XDG_CONFIG_HOME="$WORK/config" XDG_CACHE_HOME="$WORK/cache" DCONF_PROFILE="$WORK/dconf-profile"
exec dbus-run-session -- bash "$HERE/dev/inside.sh" 2>"$WORK/session.log"
