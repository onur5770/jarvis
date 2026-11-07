#!/usr/bin/env bash
# test-headless.sh tarafından özel D-Bus oturumunun içinde çalıştırılır.
set -uo pipefail
dconf write /org/gnome/shell/enabled-extensions "['jarvis@onur.local', 'jarvis-dev@local']"
dconf write /org/gnome/desktop/interface/color-scheme "'prefer-dark'"
python3 "$(dirname "$0")/fake_portal.py" &
FAKE_PORTAL=$!
# Gerçek oturumun ekranına HİÇBİR pencere gitmesin: gerçek ekran değişkenleri temizlenir,
# test kabuğunun kendi Wayland soketi bulunup sadece o kullanılır.
unset WAYLAND_DISPLAY DISPLAY
before=$(ls "$XDG_RUNTIME_DIR" | grep -E '^wayland-[0-9]+$' | sort)
env GDK_DEBUG=no-portals GTK_A11Y=none GTK_IM_MODULE=gtk-im-context-simple ADW_DISABLE_PORTAL=1 JARVIS_EXTRA_ARGS='--mikrofonsuz --sessiz --kuru' XDG_CURRENT_DESKTOP=GNOME GNOME_SHELL_SESSION_MODE=user XDG_SESSION_DESKTOP=gnome DESKTOP_SESSION=gnome \
  gnome-shell --headless --wayland --virtual-monitor 1920x1080 > "$JARVIS_TEST_DIR/shell.log" 2>&1 &
SHELL_PID=$!
for i in $(seq 60); do
  gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Eval "1" 2>/dev/null | grep -q true && break
  sleep 0.5
done
after=$(ls "$XDG_RUNTIME_DIR" | grep -E '^wayland-[0-9]+$' | sort)
export WAYLAND_DISPLAY=$(comm -13 <(echo "$before") <(echo "$after") | head -1)
export GDK_BACKEND=wayland GDK_DEBUG=no-portals GTK_A11Y=none GTK_IM_MODULE=gtk-im-context-simple ADW_DISABLE_PORTAL=1 GTK_IM_MODULE=gtk-im-context-simple ADW_DISABLE_PORTAL=1   # test oturumunda portal 25 sn takılıyor
if [ -z "$WAYLAND_DISPLAY" ]; then echo "!! test ekranı bulunamadı, durduruluyor"; kill $SHELL_PID; exit 1; fi
echo "test ekranı: $WAYLAND_DISPLAY"
shot() { gdbus call --session -d org.gnome.Shell.Screenshot -o /org/gnome/Shell/Screenshot \
           -m org.gnome.Shell.Screenshot.Screenshot false false "$JARVIS_TEST_DIR/shots/$1" >/dev/null; }
js() { gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Eval "$1"; }
JN=io.github.onur5770.Jarvis; JP=/io/github/onur5770/Jarvis
jcall() { gdbus call --session -d $JN -o $JP -m $JN.$1 "${@:2}" >/dev/null; }
jstate() { gdbus call --session -d $JN -o $JP -m org.freedesktop.DBus.Properties.Get $JN State 2>/dev/null | tr -dc 'a-z'; }
jwait() { for i in $(seq 120); do [ "$(jstate)" = "$1" ] && return 0; sleep 0.25; done; echo "!! $1 beklenirken zaman aşımı"; }
jarvis_start() {
  (cd "$JARVIS_ROOT" && .venv/bin/python -m jarvis --mikrofonsuz --sessiz --kuru > "$JARVIS_TEST_DIR/core.log" 2>&1) &
  JARVIS_PID=$!
  until [ "$(jstate)" = "sleep" ]; do sleep 0.5; done
}
source "$SCENARIO"
jcall Quit 2>/dev/null; sleep 1
kill $SHELL_PID $FAKE_PORTAL 2>/dev/null; wait $SHELL_PID 2>/dev/null
grep -i -E "jarvis|error|exception" "$JARVIS_TEST_DIR/shell.log" | grep -v -E "libinput|wacom" | head -30 || true
