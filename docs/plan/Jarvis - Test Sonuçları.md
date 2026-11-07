---
tags: [jarvis, test, aşama-1]
---
# Test Sonuçları (Aşama 1)
↑ [[Jarvis]] · [[Jarvis - Bileşenler]] · Tarih: 2026-11-06

## LLM: araç çağırma (23 Türkçe komut)
Sıkılaştırılmış sistem talimatı + örneklerle (`bench/llm_tools_bench.py`):

| Model | Doğru | Medyan | VRAM | Karar |
|---|---|---|---|---|
| **qwen3:4b-instruct** | **23/23** | **0,52 sn** | 3,1 GB | ✅ **Seçildi** |
| qwen3.5:4b | 23/23 | 0,99 sn | 3,7 GB | Yedek |
| gemma4 (e4b) | 13/23 | 0,34 sn | 4,6 GB | ❌ İşlemleri yapmış gibi anlatıyor |
| gemma4:e2b | 10/23 | 0,19 sn | 3,0 GB | ❌ Araç çağrılarını bozuk formatta yazıyor |

**Öğrenilenler**
- İlk talimatla modeller bazen araç çağırmadan "durdurdum" diyordu → net kurallar + örnekler eklenince düzeldi
- İstenmese de **emoji** kullanıyorlar → seslendirmeden önce kodla temizlenecek

## STT: faster-whisper large-v3-turbo
- **0,33 sn** / cümle, **~1,1 GB VRAM**, `int8_float16`
- Sentetik (Piper) sesle kelime hatası: %27,7 → **hotwords** eklenince **%14,8**
  - Hotwords: Jarvis, Claude Code, YouTube, Google, Spotify, GitHub, token, kapan...
- Kalan hatalar çoğunlukla Piper'ın İngilizce kelimeleri telaffuzundan
- **Gerçek sesle (ilk deneme): %28,1 hata**. Hataların çoğu test kaynaklı: kayıt sabit 4 sn olduğu için uzun cümlelerin sonu kesildi
  - Düzeltme: kayıt artık **Silero VAD ile sen susunca duruyor**, kayıtlar `bench/out/mic_*.wav` olarak saklanıyor (farklı modeller aynı kayıtla denenebilir)
  - "Claude" → "Cloud" gibi hataları LLM tolere edebilir, test edilecek
- **Gerçek sesle (VAD'li ikinci deneme):** Kullanıcı bilerek farklı cümleler söyledi → Whisper **söyleneni birebir doğru yazdı**. %56 oranı anlamsız (okunması gereken metinle kıyaslandı)
  - Gerçek hatalar: "YouTube'u" → "YouTube'ı" (önemsiz), "başlat" → "başladı" (LLM'in tolere ettiği kontrol edilecek)
  - ⚠️ **Sessizlikte uydurma:** "Altyazı M.K." (Whisper'ın bilinen halüsinasyonu) → **VAD konuşma görmezse Whisper'a gönderme + bilinen uydurma ifadeleri filtrele**
- İlk yüklemede model indirildi (~2,5 dk), sonraki yüklemeler ~3 sn

## TTS: Piper Türkçe sesler
> [!warning] Düzeltme
> Resmî Piper deposunda sadece `dfki` var. `fahrettin` / `fettah` başka depolarda bulundu.

| Ses | Kaynak | Hız |
|---|---|---|
| dfki | rhasspy (resmî) | 25x gerçek zaman |
| fahrettin | speaches-ai | 23x |
| fettah | speaches-ai | 23x |
| eren | 99eren99 | 23x |
| ilkiz | ilkeraktuna (MIT) | 22x |
| antalia | ozgurguler | 22x |

**Kullanıcı yorumu:** En iyisi `eren` ama yeterince iyi değil → daha kaliteli seçenek aranıyor.

### Telaffuz sözlüğü
Piper İngilizce kelimeleri harf harf okuyordu ("Klaude"). Seslendirmeden önce okunuşa çevriliyor (`bench/pronounce.py`):
Claude → Klod, Code → Kod, YouTube → Yutub, Google → Gugıl, GitHub → Githab, Spotify → Spotifay, Jarvis → Carvis...

### Daha kaliteli TTS adayları
| Model | Durum |
|---|---|
| **Ahenk Cep** (8,6M, CPU, Türkçeye özel, 7 duygu tonu, sayı/tarih normalleştirici) | ✅ Kuruldu (`.venv-ahenk`). CPU'da **ilk cümle 0,22 sn**, 7–9x gerçek zaman. Tek ses: **kadın**. Kullanıcı dinleyecek |
| Ahenk (2B) | ❌ VRAM'e sığmaz |
| Chatterbox Multilingual | ❌ ~3,5 GB VRAM |
| XTTS v2 (ses klonlama) | ⚠️ ~2 GB VRAM, 6 GB sınırında. Erkek ses gerekirse denenebilir |

Kaynak: https://github.com/ozguradmin/ahenk-turkish-tts (lisans: kod Apache-2.0, ağırlıklar CC BY 4.0)

## Wake word: openWakeWord 0.6.0
- `hey_jarvis` modeli çalışıyor, **CPU %1,7** (tek çekirdek) → sürekli dinleme yükü yok
- Not: 0.6.0, Python 3.12'de olmayan `tflite-runtime`'ı istiyor → `--no-deps` ile kuruldu, ONNX motoru kullanılıyor
- Silero VAD modeli paketle birlikte geldi
- **Canlı test (kullanıcı):** 5 algılama, skorlar 0,51 / 0,56 / 0,60 / 0,70 / 0,83
  - Kullanıcı daha fazla kez söyledi → **bazılarını kaçırdı**. **Yanlış tetiklenme yok**
  - Öneri: eşik 0,5 → **0,4**. İleride kullanıcının sesiyle eğitilen openWakeWord **custom verifier** modeli

## VRAM toplamı
Whisper 1,1 GB + qwen3:4b-instruct 3,1 GB = **~4,3 GB / 6 GB** ✅

## Ses kaydı
- `pw-record` (PipeWire) ile, portaudio gerekmiyor
- Varsayılan kaynak: dahili dijital mikrofon

## Ses arayışı özeti ve karar (2026-11-06)
Denenenler: 6 Piper sesi, Ahenk Cep (kadın, CPU), XTTS v2 hazır erkek sesleri (Dionisio Schuyler, Torcull Diarmuid, Zacharie Aimilios: ilk ses 0,23 sn, ~2,2 GB VRAM → toplam VRAM'i aşıyor), Eren'in kalın/yankılı/dijital varyantları, robot varyantları, konuşma stili varyantları, VoxCPM2 web demosunda ses tasarımı.
GitHub'daki Jarvis projeleri: sesi iyi olanların hepsi bulut kullanıyor (ElevenLabs, Fish Audio, Edge TTS); local olanlar Piper/Chatterbox/pyttsx3 kullanıyor.

> [!success] Karar
> **Ses: Piper `eren`.** Kullanıcı "Eren'i adam edeceğiz" dedi. Diğer bütün ses denemeleri silindi (~19 GB yer açıldı).
> Şu anki en iyi hâli: tempo 1.12 + başında 250 ms sessizlik + 20 ms yumuşak giriş + **hafif robot efekti** (`robot_1_hafif`).
> Sıradaki iş: Eren'i iyileştirmek, sıfırdan ve adım adım.

## Eren iyileştirmeleri (2026-11-06)
Kod: `bench/eren_final.py` (Aşama 2'de TTS modülünün temeli). Çıktı: `bench/out/eren_guncel.wav`

**Metin hattı** (`bench/textnorm.py`): telaffuz sözlüğü → **trnorm** → cümle sonu noktalaması → ses birimi düzeltmeleri
- trnorm: sayı, saat, tarih, para, yüzde, kısaltma → okunuş ("14:30" → "on dört otuz", "%78" → "yüzde yetmiş sekiz"). Kullanıcı: "trnorm daha iyi"
- Sözlük: Claude → Klod, YouTube → Yutub, CPU → si pi yu, GPU → ci pi yu...
- **Ses birimi düzeltmeleri** (kulakla seçildi, `bench/pron_fix.py` ile A/B/C): `saat` → **sˈaat** (SA-at), `ilki` → **ilcˈi** (net i + ince k)

**Konuşma ayarları** (kullanıcı "doğal"ı seçti): tempo 1.12, tonlama 0.45, ritim 0.60, virgülde 0.12 sn, cümle arası 0.45 sn
**Ses:** hafif robot efekti. Ses rengi denendi (Praat formant/perde, ~33 ms/cümle) → kullanıcı **mevcut hâlini** tercih etti
**Not:** "şarj takmanızı" hatası telaffuz değil dil bilgisi hatasıydı ("şarja takmanızı") → LLM talimatında Türkçe dil bilgisine dikkat vurgulanmalı

## Aşama 2: sohbet kalitesi (`bench/chat_bench.py`, 12 soru, Jarvis sistem talimatı + örnek konuşmalar)
| Model | Kural ihlali | İlk cümle | Not |
|---|---|---|---|
| qwen3:4b-instruct | 3 (emoji) | 0,40 sn | Python cevabı yanlış, "alışverişi unutmadım" (yapmış gibi), garip Türkçe |
| **qwen3.5:4b** | **0** | 0,74 sn | Doğal, doğru, dürüst → **seçildi** |

İlk talimatla (örneksiz) qwen3 çok uzun, emojili cevaplar verdi, "Ben Jarvis değilim" dedi ve "not aldım" diye yapmış gibi davrandı → **net kurallar + 4 örnek konuşma + 120 token sınırı** ile düzeldi.
Uçtan uca (kayıtlı sesler, qwen3.5): yazıya çevirme ~0,35 sn, **ilk ses ~1,2–1,3 sn**. VRAM: Whisper 1,1 + qwen3.5 3,7 = ~4,8 GB.

## Aşama 3: araç seçimi (`bench/tools_bench.py`, 32 komut, 25 araç, kuru mod)
| Model | Doğru | Araç çağrısına kadar |
|---|---|---|
| **qwen3.5:4b** | **32/32** (iki çalıştırmada) | ~1,15 sn |
| qwen3:4b-instruct | 21/32 | 0,48 sn | araç sayısı artınca yapmış gibi davranma ve uydurma arttı |

**Bulunan ve düzeltilen hatalar**
- Örnek konuşmadaki "hava durumu" yüzünden "Nasılsın" → hava araması → örnek değiştirildi
- `remember` açıklamasındaki örnek cümle **kopyalandı** ("kahvemi şekersiz içerim" → "en sevdiği proje Jarvis") → açıklamalardan içerik örnekleri kaldırıldı
- ⚠️ **"Unutma, ..." → forget (bilgi SİLİNDİ)** → kod seviyesinde koruma + silme onaya bağlandı
- Model kullanıcının sözünü yeniden yazarken anlamı bozdu ("en sevdiğim proje Jarvis" → "bilinmiyor") → "şunu hatırla/unutma/aklında tut ..." ile başlayan cümlelerde **kullanıcının kendi sözü** kaydediliyor
- "Jarvis projesi"nde Jarvis'i hitap sandı → talimata kural
- "Nasılsın" → pil / Claude kullanımı aracı → **kısa sohbet cümlelerinde modele araç verilmiyor**
- Temperature 0,3 → **0,1** (araç seçiminde tutarlılık)

**Performans notu:** qwen3.5'te Ollama önbelleği çalışmıyor (karma dikkat mimarisi), ~2.700 token'lık talimat + araç tanımı her seferinde işleniyor (~0,55 sn). Saat bilgisi yine de kullanıcı mesajına taşındı.
