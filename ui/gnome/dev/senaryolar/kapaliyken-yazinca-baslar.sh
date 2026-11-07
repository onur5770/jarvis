IND="Main.panel.statusArea['jarvis@onur.local']"
js "$IND.card.showCard(); 'ok'" >/dev/null; sleep 0.5
# Jarvis kapalıyken panele yaz (Enter'a basmayı taklit et)
js "$IND.card._entry.set_text('Eskişehirde hava nasıl?'); $IND.card._entry.clutter_text.emit('activate'); 'ok'"
sleep 1.5; shot 01-baslatiliyor.png
for i in $(seq 120); do [ "$(jstate)" = "listening" ] && break; sleep 0.5; done
sleep 1; shot 02-cevap.png
