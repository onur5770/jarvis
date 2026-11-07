IND="Main.panel.statusArea['jarvis@onur.local']"
sleep 1
echo "1) yüklendi mi: $(js "!!$IND")"
jarvis_start
js "$IND.card.showCard(); 'ok'" >/dev/null
jcall SendText "Bana Türkiye'nin tarihini uzun uzun anlat"; jwait thinking
sleep 0.4; t0=$(date +%s.%N); jcall Stop; jwait sleep; t1=$(date +%s.%N)
echo "2) durdurma süresi: $(echo "$t1 - $t0" | bc) sn"
sleep 0.5; shot 01-durduruldu.png
# kodu değiştir → oturum kapatmadan yeniden yükle
touch "$JARVIS_ROOT/ui/gnome/jarvis@onur.local/impl/theme.js"
gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Extensions.DisableExtension jarvis@onur.local >/dev/null
gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Extensions.EnableExtension jarvis@onur.local >/dev/null
sleep 1.5
echo "3) yeniden yüklendi mi: $(js "!!$IND")  dizinler: $(ls /run/user/1000/jarvis-ext | wc -l)"
js "$IND.card.showCard(); 'ok'" >/dev/null; sleep 0.6; shot 02-yeniden.png
