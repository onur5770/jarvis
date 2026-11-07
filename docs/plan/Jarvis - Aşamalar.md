---
tags: [jarvis, yol-haritası]
---
# Aşamalar
↑ [[Jarvis]]

## 1. Ortam ve model testleri ✅ (2026-11-06)
- [x] Türkçe STT hız/VRAM (sentetik) → 0,33 sn, 1,1 GB
- [x] Türkçe STT doğruluğu, gerçek sesle → söyleneni birebir yazıyor; sessizlikte uydurma → VAD ile engellenecek
- [x] LLM adaylarının Türkçe araç çağırma başarısı → qwen3:4b-instruct
- [x] Piper Türkçe sesleri üretildi (6 ses)
- [x] Ses seçimi → Piper `eren` + trnorm + telaffuz düzeltmeleri + hafif robot
- [x] Wake word canlı mikrofon testi → yanlış tetiklenme yok, eşik 0,4 yapılacak
- [ ] Uçtan uca gecikme ölçümü → Aşama 2'de gerçek döngüyle ölçülecek
- [ ] ~~Wayland pencere testi~~ → Aşama 2.5'e taşındı
- [ ] ~~Claude limit araştırması~~ → Aşama 3'e taşındı

## 2. Çekirdek döngü ⏳ (başladı: 2026-11-06)
- [x] TTS **ayrı ve değiştirilebilir modül** (`jarvis/tts/`, arayüz: `create(cfg)`, `sample_rate`, `synth(cümle)`)
- [x] wake word → dinle (VAD) → Whisper → LLM (cümle cümle akış) → Eren (sürekli açık hoparlör akışı)
- [x] Takip modu (**20 sn** "hey jarvis" gerekmez, kullanıcı isteği), "Jarvis kapan" / "tamamen kapan" (VRAM'i de boşaltır)
- [x] **Söz kesme** (Aşama 5'ten öne alındı): Jarvis konuşurken **"Jarvis"** denince susar; ardından söylenen komutu işler ("Jarvis, dur, saat kaç?")
- [x] **Yankı engelleme** (Aşama 4'ten öne alındı): PipeWire WebRTC AEC → Jarvis'in sesi mikrofonda **22,8 dB** azalıyor
- [x] Uydurma metin filtresi ("Altyazı M.K."), emoji/markdown temizliği
- [x] Ayar dosyası `config.toml`, log `logs/jarvis.log`, 21 birim testi (`pytest`)
- [x] Kayıtlı seslerle uçtan uca test: **ilk ses ~1,2–1,3 sn** (sen sustuktan sonra, VAD bekleme hariç)
- [ ] **Kullanıcının gerçek mikrofonla testi**

## 2.5 Arayüz ⏳ (başladı: 2026-11-07)
- [x] Mimari değişti: PySide6 yerine **GNOME eklentisi** (üst çubuk yüzü + küçük panel) + **GTK4** (normal pencere, HUD). Neden: Wayland'de normal pencere ekran köşesine konamıyor, eklenti konabiliyor
- [x] Çekirdek ↔ arayüz bağlantısı: D-Bus `io.github.onur5770.Jarvis` (`jarvis/bus.py`): durum, konuşmalar, mikrofon seviyesi; yazılı komut, Evet/Hayır, uyandır/uyut, görünüm modu. İkinci Jarvis açılması engelleniyor
- [x] Sesle görünüm değiştirme: "panel modu", "normal pencere", "tam ekran moduna geç"
- [x] `--mikrofonsuz` çalışma: sadece arayüzden yazarak (kütüphanede deneme için)
- [x] Üst çubukta yüz (durumlar: kapalı, hazırlanıyor, uyku, dinliyor, duyuyor, düşünüyor, konuşuyor, onay) + küçük panel (konuşma dökümü, onay kutusu, yazı kutusu). Görünmez test oturumunda ekran görüntüleriyle doğrulandı
- [ ] Eklentiyi gerçek oturuma kurma (bir kez oturumu kapatıp açmak gerekiyor) ve gerçek deneme
- [ ] Normal pencere modu (GTK4, sekmeler)
- [ ] Tam ekran HUD modu
- [ ] `.desktop` dosyası, otomatik başlama (Aşama 4 ile birlikte)

## 3. Araçlar ⏳ (başladı: 2026-11-06, kod + kuru testler tamam)
- [x] Araç sistemi (`jarvis/tools/`): 20 yerleşik + `komutlar.yaml` ile kod yazmadan ekleme (5 örnek), "araçları yenile"
- [x] Riskli işlerde **sesli onay** (uygulama kapatma, hatırlatma silme, hafızadan silme, çöp kutusu, Wi-Fi kapatma). Cevap "evet" değilse → iptal
- [x] **Kuru çalıştırma** (`--kuru`): araçlar ne yapacağını yazar ama yapmaz
- [x] Hatırlatıcılar kalıcı (`data/hatirlaticilar.json`), zamanı gelince bildirim + sesli duyuru
- [x] Kalıcı hafıza (`data/hafiza.json`), her konuşmada LLM'e verilir
- [x] Claude kullanımı: `~/.claude/projects` kayıtlarından (sadece okuma). **Kalan plan limiti % kayıtlarda yok** → söylenmiyor
- [x] LLM araç seçimi: **32/32** (25 araç, qwen3.5:4b), araç çağrısına kadar ~1,15 sn
- [x] Koruma kuralları: "unutma" ≠ "unut", hafızaya kullanıcının kendi sözü, kısa sohbette araç verilmez
- [x] 77 birim testi
- [ ] **Kullanıcının gerçek testi** (yurtta): uygulama/site/klasör açma, Claude Code başlatma, müzik, ses, ekran görüntüsü (GNOME ilk seferde izin sorabilir), kilit, not alma, sesli onay, hatırlatma duyurusu

## 4. Kalıcılık ve konfor
- [ ] systemd user service
- [ ] Takip modu
- [ ] Kısa hafıza
- [ ] Masaüstü bildirimleri
- [ ] Ayar (config) dosyası

## 5. İleride (opsiyonel)
- [x] ~~Barge-in~~ → Aşama 2'de yapıldı ("Jarvis" ile)
- [ ] Herhangi bir sesle söz kesme (yankı engelleme yeterince iyiyse, ayardan açılır)
- [ ] Kendi sesimle eğitilmiş özel wake word
- [ ] Ekranda küçük durum göstergesi

## 6. Temalar
> Sadece tüm sistem bitip stabil çalıştığından emin olunduktan sonra.
- [ ] Tema değiştirme (ayarlardan + "Jarvis temayı değiştir")
- [ ] Sci-fi tema
