js "Main.overview.hide(); 1" >/dev/null; echo "ekran: $WAYLAND_DISPLAY"
IND="Main.panel.statusArea['jarvis@onur.local']"
jarvis_start
jcall SetMode window; sleep 0.5
jcall SendText "Nasılsın Jarvis"; jwait listening; sleep 2; shot 01-pencere.png
js "global.get_window_actors().map(a => a.meta_window.get_wm_class() + '|' + a.meta_window.has_focus()).join(', ')"
/usr/bin/python3 "$JARVIS_ROOT/ui/window/jarvis_window.py" --sekme=ayarlar & sleep 1.5; shot 02-ayarlar.png
/usr/bin/python3 "$JARVIS_ROOT/ui/window/jarvis_window.py" --sekme=komutlar & sleep 1.5; shot 03-komutlar.png
/usr/bin/python3 "$JARVIS_ROOT/ui/window/jarvis_window.py" --sekme=hafiza & sleep 1.5; shot 04-hafiza.png
/usr/bin/python3 "$JARVIS_ROOT/ui/window/jarvis_window.py" --sekme=sohbet & sleep 1
jcall SetMode hud; sleep 0.8
jcall SendText "Eskişehirde hava nasıl"; jwait listening; sleep 1; shot 05-hud.png
jcall SendText "Firefox'u kapat"; jwait confirm; sleep 0.8; shot 06-hud-onay.png
jcall Answer false; jwait listening
jcall SetMode panel
