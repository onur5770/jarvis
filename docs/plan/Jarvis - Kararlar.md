---
tags: [jarvis, karar]
---
# Kararlar
↑ [[Jarvis]] · [[Jarvis - Açık Sorular]]

| Konu | Karar | Tarih |
|---|---|---|
| Dil | **Türkçe** konuşma, Türkçe cevap | 2026-11-06 |
| Ses donanımı | Hoparlör + kulaklık → **PipeWire echo-cancel** kurulacak | 2026-11-06 |
| Yetki | **Sadece tanımlı araçlar**, serbest shell yok. Araç ekleme kolay olacak, riskli işlemlerde onay istenecek → [[Jarvis - Araçlar#Araç ekleme]] | 2026-11-06 |
| Kişilik | **Film Jarvis'i**: resmî ama esprili, kısa ve zekice cevaplar, "efendim" hitabı | 2026-11-06 |
| Hafıza | **Kalıcı hafıza**: "şunu hatırla" denen bilgiler `hafiza.json`'da saklanır, sohbet geçmişi kısa tutulur | 2026-11-06 |
| Ek komutlar | Hatırlatıcı/zamanlayıcı, sistem bilgisi, pencere/ekran işleri, Obsidian'a not alma, Claude token kullanımı → [[Jarvis - Araçlar]] | 2026-11-06 |
| Erişim sınırları | Obsidian'a sadece `Notlar/Jarvis Notları/` klasörüne **ekleme** yapabilir. `~/.claude` klasörünü **sadece okur** | 2026-11-06 |
| Arayüz | Uygulama gibi pencere + tepsi ikonu. "Hey Jarvis" → açılır, "Jarvis kapan" → gizlenir (dinleme sürer), "Jarvis tamamen kapan" → program kapanır, elle açılana kadar dinlemez → [[Jarvis - Arayüz]] | 2026-11-06 |
| Otomatik başlama | Her oturum açılışında uyku modunda başlar. "Tamamen kapan" sadece o oturum için | 2026-11-06 |
| Otomatik uyku | 5 dk konuşulmazsa pencere gizlenir | 2026-11-06 |
| Görünüm | 3 mod: küçük panel (varsayılan), normal pencere, tam ekran HUD. Üst çubukta durumu gösteren yüz ikonu. Tema: **minimal ama şık/klas**. Tema değiştirme en sona bırakıldı | 2026-11-06 |
| Ses (TTS) | **Piper `eren`** + trnorm + telaffuz düzeltmeleri, "doğal" ritim, hafif robot efekti. Bulut sesler local kararı nedeniyle elendi | 2026-11-06 |
| LLM değişikliği | **qwen3.5:4b** (sohbette 0 kural ihlali, daha doğal ve doğru Türkçe). qwen3:4b-instruct 0,35 sn daha hızlı ama Python sorusunu yanlış cevapladı ve garip Türkçe kurdu. Geri dönüş: `config.toml` tek satır | 2026-11-06 |
| Takip süresi | 8 → **20 sn** | 2026-11-06 |
| Söz kesme | **"Jarvis"** kelimesiyle ("hey jarvis" değil). Yöntem: yankı engellemeli mikrofon + VAD + Whisper ara kontrol (0,6 sn'de bir) + yankı koruması. Kelimeden sonraki komut doğrudan işlenir | 2026-11-06 |
| Yankı engelleme | PipeWire `libpipewire-module-echo-cancel` (WebRTC). Ayar: `~/.config/pipewire/pipewire.conf.d/60-jarvis-echo-cancel.conf`. Sanal cihazlar: `jarvis_ec_source` / `jarvis_ec_sink`. Jarvis her konuşmadan önce çıkışı varsayılan cihaza yönlendirir (Bluetooth sonradan bağlanınca taşınmıyordu) | 2026-11-06 |
| Araç sonuçları | Araçlar hazır Türkçe cümle döndürür, LLM'e ikinci kez gidilmez (hızlı, uydurmasız) | 2026-11-06 |
| Hafızaya yazma | Model değil **kullanıcının kendi sözü** kaydedilir ("şunu hatırla ..."); hafızadan silme onaylı | 2026-11-06 |
| LLM temperature | 0,1 | 2026-11-06 |
| **Onay modu** | **Her işlemden önce onay** (`onay_modu = "hepsi"`): Jarvis ne anladığını söyler ("jarvis klasöründe Claude Code'u başlatayım mı efendim?"), "evet/yap" denmezse iptal. Sadece bilgi okuyan işlemler (pil, saat, notları okuma, Claude kullanımı) onaysız. Jarvis güvenilir hâle gelince kullanıcı kararıyla `"riskli"`ye geçilecek | 2026-11-06 |
| Arayüz teknolojisi | Üst çubuk yüzü + küçük panel **GNOME eklentisi** (`ui/gnome/jarvis@onur.local`), normal pencere + HUD **GTK4**. Çekirdekle D-Bus üzerinden konuşur. PySide6 planı bırakıldı (Wayland'de konumlandırma yok) | 2026-11-07 |
| Git | Yerel git deposu (`main`), kayıtlarda GitHub noreply adresi. GitHub'a yükleme henüz yok | 2026-11-07 |
| Onay modu (değişti) | **Sadece riskli işlerde onay** (`onay_modu = "riskli"`): uygulama kapatma, hafızadan silme, hatırlatmaları silme, çöp kutusu, Wi-Fi kapatma. Gerisi doğrudan yapılır | 2026-11-07 |
| İnternet istisnası | Hava durumu internetten (Open-Meteo, ücretsiz, anahtarsız). Giden tek bilgi şehir adı/koordinat. Asistanın geri kalanı yerel | 2026-11-07 |
| Üst çubuk | Yüz, sistem menüsünün (Wi-Fi/ses/pil) hemen solunda, yuvarlak hap içinde; aktifken mavi, onayda amber | 2026-11-07 |
| Eklenti güncelleme | Yükleyici + `impl/` yapısı: kod değişince oturum kapatmak gerekmiyor (`gnome-extensions disable/enable`) | 2026-11-07 |
| Durdur | Paneldeki ■ düğmesi: düşünme/konuşma/onay ne olursa olsun keser ve uyutur. ⏻ Jarvis'i tamamen kapatır | 2026-11-07 |
| Görünüm | Normal pencere ve HUD yapılana kadar seçilemez (sadece küçük panel) | 2026-11-07 |
| Açılış takılması | Whisper modeli internetten kontrol edilmeden, doğrudan bilgisayardan yükleniyor (kütüphane ağında takılıyordu) | 2026-11-07 |
