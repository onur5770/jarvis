# Jarvis — nerede kaldık? (devam notu)

> Son güncelleme: **7 Kasım 2026**. Proje bir süre bekletiliyor, ileride buradan devam edilecek.
> Planlama notlarının tamamı `docs/plan/` içinde (Obsidian'dan kopya, giriş: `docs/plan/Jarvis.md`).

## Ne bu?
Kişisel, Türkçe, sesli masaüstü asistanı (Ubuntu + GNOME Wayland, RTX ekran kartı 6 GB).
"Hey Jarvis" ile uyanır, Eren sesiyle konuşur, komutları yerine getirir. Film Jarvis'i kişiliği: "efendim", "siz".

## Çalışan parçalar
| Parça | Durum |
|---|---|
| Uyanma ("Hey Jarvis", openWakeWord) | ✅ (gerçek mikrofonla 5/5, yanlış tetikleme yok) |
| Ses tanıma (faster-whisper large-v3-turbo, GPU) | ✅ ~0,3 sn; açılışta internete sormadan yerelden yüklenir |
| Beyin (Ollama `qwen3.5:4b`, yerel) | ⚠️ çalışıyor ama **zayıf** (aşağıya bak) |
| Ses (Piper "eren" + trnorm + telaffuz düzeltmeleri + hafif robot efekti) | ✅ kesinleşti, `jarvis/tts/` ayrı ve değiştirilebilir |
| Yankı engelleme (PipeWire WebRTC), söz kesme ("Jarvis" deyince susar) | ✅ kod hazır, gerçek mikrofon testi yapılmadı |
| Araçlar (28): uygulama/site/klasör, Claude Code, Spotify (Premium API), ses, parlaklık, ekran, hatırlatıcı, not, hafıza, hava durumu, döviz, Wikipedia'dan cevap, WhatsApp (mesajı hazırlar), rehber, sistem bilgisi, Claude token kullanımı | ✅ çoğu gerçek kullanımda denendi |
| `komutlar.yaml`: kod yazmadan komut ekleme | ✅ |
| Onay: sadece riskli işlerde (`onay_modu = "riskli"`) | ✅ |
| Hata defteri (yapamadıkları otomatik + "yapamadın/olmadı/hayır…" deyince) | ✅ → `docs/hata-defteri.md` |
| Arayüz: üst çubukta yüz + küçük panel (GNOME eklentisi) | ✅ gerçek oturumda kullanıldı |
| Arayüz: normal pencere (GTK4, sekmeler: Sohbet/Hafıza/Komutlar/Ayarlar) | ✅ görünmez test oturumunda doğrulandı |
| Arayüz: tam ekran HUD (eklentide, bulanık arka plan, tıklama geçirir) | ✅ görünmez test oturumunda doğrulandı |
| Durdur (■) / Kapat (⏻) düğmeleri | ✅ |

## ⚠️ Asıl sorun ve bekleyen KARAR: beyin
Gerçek kullanımda (7 Kasım) asistan **yetersiz** bulundu. Örnekler (`docs/hata-defteri.md`):
- Takip cümlelerini anlamıyor ("klasör aç" → bulamadı → "sen oluştur" → saçma cevap)
- Sohbette zayıf ("adım ne" → "adı 'Adım' olarak kayıtlı değilim"), soru sormuyor, seni tanımaya çalışmıyor
- Türkçe hataları ("seçersiniz mi" → düzeltici eklendi, ama kök neden model)
- Yanlış araç ("parlaklığı fulle" → sesi açtı; guard eklendi)

Sebep: 6 GB ekran kartında Whisper + 4B model = 4,9 GB; daha büyük yerel model sığmıyor. Kural/yamalarla tavan düşük.

**Seçenekler (kullanıcı henüz seçmedi):**
- **A) Tamamen yerel kal**, yamalarla iyileştirmeye devam (tavanı düşük).
- **B) Karma (önerilen):** wake word + ses tanıma + Eren yerelde kalır; anlama/cevap **Claude API** (hızlı model, ör. Haiku) yapar, internet yokken yerel model yedek. Söylenenlerin *yazısı* buluta gider; ayrı ücretli API anahtarı gerekir (Claude aboneliği kapsamaz). "Tamamen yerel" ilk kararını değiştirir.

Devam ederken **ilk iş bu kararı vermek**. B seçilirse: `jarvis/llm.py`'deki `Brain` arayüzü korunarak ikinci bir beyin sınıfı yazılır (araç şemaları zaten JSON).

## Son yapılanlar (7 Kasım öğleden sonra) — henüz gerçek kullanımda denenmedi
- `jarvis/textfix.py`: soru eki düzeltici ("seçersiniz mi" → "seçer misiniz", "bahsederiz mi" → "bahseder miyiz")
- `jarvis/tools/display.py`: ekran parlaklığı (GNOME D-Bus, sudo gerekmez)
- `Assistant._check_intent`: araç cümleyle uyuşmazsa çalıştırmaz, sorar; parlaklık isteği ses/ekran görüntüsüne gittiyse parlaklığa çevirir
- `jarvis/tools/knowledge.py`: `ask_web` (Wikipedia'dan bakıp tarayıcı açmadan cevap), `exchange_rate` (frankfurter.dev)
- Bütün testler geçiyor (108).

## Yapılacaklar (öncelik sırasıyla)
1. **Beyin kararı** (yukarıda).
2. Eksik yetenekler: klasör/dosya **oluşturma**; "beni tanı" (Jarvis soru sorup cevapları hafızaya yazsın); "şarkı söyle" gibi belirsiz isteklerde sorması.
3. Anlık bilgi (maç skoru, haber): arama servisi anahtarı gerekir (ör. Brave Search API). Arama sitelerini taramak kurallara aykırı → yapılmayacak.
4. Gerçek mikrofon testleri (yurtta): söz kesme, kulaklık + hoparlör, uzun kullanım.
5. **Aşama 4:** otomatik başlama (systemd user servisi), çökünce yeniden başlama, `.desktop` kurulumu.
6. Aşama 5: wake word eşiği ayarı vb. · Aşama 6: temalar (en son).

## Çalıştırma
```bash
cd ~/jarvis
.venv/bin/python -m jarvis                      # sesli mod
.venv/bin/python -m jarvis --yazi --kuru --sessiz   # yazarak, hiçbir şey gerçekten yapılmadan
.venv/bin/python -m jarvis --mikrofonsuz --sessiz   # sadece arayüzden yazı (kütüphane modu)
.venv/bin/python -m pytest -q                   # testler
/usr/bin/python3 ui/window/jarvis_window.py     # normal pencere (sistem Python'u, GTK4)
```
- **Sıfırdan kurulum:**
  ```bash
  python3.12 -m venv .venv
  .venv/bin/pip install --no-deps -r requirements.txt   # --no-deps: openwakeword'ün eski bağımlılıkları kurulmasın
  ollama pull qwen3.5:4b                                 # beyin
  # Whisper modeli ilk açılışta kendiliğinden iner (sonra hep yerelden yüklenir)
  # Yankı engelleme (söz kesme için): PipeWire ayarı
  cp system/pipewire/60-jarvis-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/
  systemctl --user restart pipewire wireplumber          # dikkat: açık müzik/ses kesilir
  sudo apt install playerctl                             # medya kontrolü
  ```
- Ses modeli repoda: `models/piper/eren.onnx` (+ `.json`). openWakeWord `hey_jarvis` pip paketiyle gelir.
- Görünmez test oturumu senaryo örnekleri: `ui/gnome/dev/senaryolar/` → `ui/gnome/test-headless.sh ui/gnome/dev/senaryolar/pencere-ve-hud.sh`
- Kişisel veriler git'e girmez (`data/`): hafıza, hatırlatıcılar, rehber, Spotify jetonu (`data/spotify.json`, yeniden giriş: `.venv/bin/python -m jarvis.tools.spotify_auth`).

## Arayüz kurulumu (GNOME 46, Wayland)
- Eklenti: `ln -s ~/jarvis/ui/gnome/jarvis@onur.local ~/.local/share/gnome-shell/extensions/` + `enabled-extensions` listesine ekle, oturumu bir kez kapatıp aç.
- Eklenti **yükleyici** yapıda (`extension.js` → `impl/`): sonraki kod değişikliklerinde oturum kapatmak gerekmez, `gnome-extensions disable/enable jarvis@onur.local` yeter.
- Görünmez test oturumu (gerçek ekrana dokunmaz): `ui/gnome/test-headless.sh senaryo.sh` (ekran görüntüleri `$JARVIS_TEST_DIR/shots/`; örnekler `ui/gnome/dev/senaryolar/`).
- Uygulama menüsü kaydı: `ui/desktop/io.github.onur5770.Jarvis.Window.desktop` (henüz kurulmadı → Aşama 4).
- Çekirdek ↔ arayüz: D-Bus `io.github.onur5770.Jarvis` (`jarvis/bus.py` başındaki açıklama).

## Çalışma kuralları (kullanıcının istekleri)
- Her yeni aşama kullanıcının **"başla"** demesiyle başlar.
- PipeWire'ı yeniden başlatma / sesli test **sormadan yapılmaz** (Spotify bozuluyor, kullanıcı dışarıda olabiliyor).
- İndirmeler `logs/indirme.log`'a ilerlemeyle yazılır.
- Silen/kapatan/gönderen her yeni araca `confirm=True` + ne anlaşıldığını söyleyen `confirm_text`.
