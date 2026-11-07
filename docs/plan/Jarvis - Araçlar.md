---
tags: [jarvis, araçlar]
---
# Araçlar
↑ [[Jarvis]]

## İlk sürüm
| Araç | Örnek komut |
|---|---|
| `open_url` / `web_search` | "YouTube'u aç", "Google'da hava durumunu ara" |
| `open_project_with_claude` | "jarvis projesini aç, Claude Code başlat" |
| `open_folder` | "İndirilenler klasörünü aç" |
| `open_app` | "Spotify'ı aç" |
| `media_control` | "müziği durdur", "sonraki şarkı" |
| `volume` | "sesi yüzde 40 yap" |
| `time_date` + sohbet | "saat kaç", genel sorular |
| `reminder` / `timer` | "10 dakika sonra hatırlat", "saat 5'te toplantıyı hatırlat" |
| `system_info` | "pil yüzde kaç", "RAM ne durumda", "internet var mı" |
| `screen` | ekran görüntüsü, ekranı kilitle, uygulama kapat *(kapatma onaylı)* |
| `take_note` | "not al: ..." → Obsidian'a not |
| `claude_usage` | "bugün ne kadar Claude token kullandım" |
| `remember` / `forget` | "şunu hatırla: ...", "bunu unut" → [[Jarvis - Bileşenler#Hafıza]] |

## Erişim sınırları
- **Not alma:** Sadece `Notlar/Jarvis Notları/` klasörüne yazar, mevcut notlara **ekleme yapar, silmez/üzerine yazmaz**. Plan notlarına ([[Jarvis]] klasörü) dokunmaz
- **Claude kullanımı:** `~/.claude/projects/*.jsonl` kayıtlarını **sadece okur** (her mesajda input/output/cache token sayıları var). Claude Code oturumlarını etkilemez
- **Kalan plan limiti** (5 saatlik/haftalık %): local olarak okunabilir mi belli değil → [[Jarvis - Aşamalar#1. Ortam ve model testleri|Aşama 1]]'de araştırılacak

## Klasör eşleme
- **Takma ad listesi** (config dosyasında), ör. `"jarvis projesi" → ~/jarvis`
- Listede bulunamazsa → **bulanık arama**

## Wayland uyumu
Tıklama taklidi (`xdotool`) Wayland'de çalışmaz → uygulamaların kendi arayüzleri kullanılacak:

| Amaç | Komut |
|---|---|
| Site açma | `xdg-open` / Chrome |
| Claude Code | `gnome-terminal --working-directory=... -- claude` |
| Medya | `playerctl` |
| Ses seviyesi | `wpctl` |
| Uygulama | `gtk-launch` |

## Araç ekleme
### Seviye 1: Kod yazmadan, `komutlar.yaml`
```yaml
- ad: notion_ac
  açıklama: "Notion'u tarayıcıda açar"
  komut: xdg-open https://notion.so
  onay: false          # zararsız, onay sorma

- ad: youtube_ara
  açıklama: "YouTube'da arama yapar"
  komut: xdg-open "https://youtube.com/results?search_query={sorgu}"
  parametreler: [sorgu]
  onay: false

- ad: cop_bosalt
  açıklama: "Çöp kutusunu boşaltır"
  komut: gio trash --empty
  # onay yazılmadıysa varsayılan: onay İSTE
```
- LLM, `açıklama` alanını okuyarak hangi aracı kullanacağına karar verir
- `{parametre}` değerlerini cümleden kendisi çıkarır ("YouTube'da lo-fi aç" → `sorgu=lo-fi`)
- **"Jarvis, araçları yenile"** → yeniden başlatmadan yükler

### Seviye 2: Python eklentisi
- `araclar/` klasörüne bir `.py` dosyası konur, açılışta otomatik yüklenir
- Karmaşık işler için kullanılır, istenirse Claude Code'a yazdırılabilir

## Güvenlik ve onay
> [!important] Şu anki mod: **her işlem onaylı** (`config.toml` → `onay_modu = "hepsi"`). Jarvis ne anladığını söyleyip sorar; kullanıcı "evet/yap" demezse yapmaz. Sadece bilgi okuma onaysız.

- LLM'e **serbest shell yetkisi verilmeyecek**, sadece tanımlı araçları kullanabilecek
- Her aracın `onay` ayarı var, **varsayılan: onay iste**. Zararsız olduğu bilinen araçlara açıkça `onay: false` yazılır
- Silme, kapatma, yeniden başlatma, taşıma vb. → Jarvis ne yapacağını söyler: *"Çöp kutusunu boşaltacağım efendim, onaylıyor musunuz?"*
- **"Evet"** → çalıştırır. "Hayır", sessizlik ya da anlaşılmayan cevap → **iptal** (belirsizlikte güvenli taraf)

## Hava durumu (2026-11-07)
- `weather(city, day)`: bugün / yarın, Open-Meteo'dan. Şehir söylenmezse `config.toml` → `[tools] sehir`
- Örnek: *"Ankara'da şu an 5 derece, hissedilen 2, hava parçalı bulutlu efendim. Bugün en yüksek 8, en düşük 2 derece."*
- İnternet yoksa: *"Şu an hava durumuna ulaşamıyorum efendim"*

## Spotify (2026-11-07)
- `spotify_play(query, kind)`: şarkı / çalma listesi / albüm / sanatçı / beğenilenler. "Spotify'ı aç" → `open_app`, "durdur/sonraki" → `media_control`, "YouTube'da …" → `web_search`
- **Bağlantısız:** Spotify uygulamasında arama sayfası açılır (çalmayı siz seçersiniz)
- **Bağlantılı (Web API):** doğrudan çalar, kendi listelerinizi adıyla bulur. Kurulum: `config.toml` → `[spotify] client_id` + `.venv/bin/python -m jarvis.tools.spotify_auth`. Spotify'ın Şubat 2026 kuralı: geliştirici uygulaması için hesap sahibinin **Premium** olması gerekiyor
- Jeton `data/spotify.json`'da (git'e girmez, sadece kullanıcı okuyabilir)

## Panel: Jarvis kapalıyken yazma (2026-11-07)
- Sağ üstteki panele yazılırsa Jarvis kendiliğinden başlar, hazır olunca mesaj iletilir

## Hata defteri (2026-11-07)
- Dosya: `Jarvis Notları/Hata Defteri.md` (sadece ekleme). Her kayıtta istek, çağrılan araç + sonucu, Jarvis'in cevabı, `- [ ] düzeltildi` kutusu
- Kendiliğinden yazılır: araç başarısız olursa (iptaller hariç) ya da Jarvis araçsız "yapamıyorum / maalesef" derse
- Kullanıcı "yapamadın", "olmadı", "yanlış açtın…", "hata defterine yaz" derse → önceki istek + kullanıcının sözü yazılır, Jarvis "Kusura bakmayın efendim, hata defterine not ettim" der

## WhatsApp + rehber (2026-11-07)
- `whatsapp_message(person, message)`: WhatsApp Web'de o kişinin sohbeti, mesaj **hazır yazılmış** açılır; göndermek için kullanıcı Enter'a basar (Jarvis kendi başına göndermez)
- `save_contact(name, phone)`: "Ahmet'in numarası 0532…, kaydet". Rehber `data/kisiler.yaml` (git'e girmez, elle de düzenlenebilir)
- Model "Google'da web WhatsApp'tan…" deyince fazladan Google araması da çağırıyordu → aynı istekte mesaj/Spotify varsa arama atlanır

## Spotify v2 (2026-11-07)
- Premium bağlantısı ile Web API çalar komutları: listeyi/albümü/beğenilenleri doğrudan başlatır, karışık çalma, "bu listeden / beğenilenlerden X'i çal"
- Liste adı eşleştirme: "23 liste" → "23"; sayılar asla başka sayının içinde eşleşmez (23 ≠ 2023)
- `player_volume`: sadece Spotify'ın kendi sesi (PipeWire akış sesi). "orta düzey" = %50
