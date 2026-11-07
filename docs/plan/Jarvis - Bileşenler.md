---
tags: [jarvis, teknoloji]
---
# Bileşenler
↑ [[Jarvis]] · [[Jarvis - Mimari]]

**Dil: Python** — ses ve yapay zekâ ekosistemi en olgun ve stabil olan dil.

| Görev | Seçim | Neden |
|---|---|---|
| Wake word | **openWakeWord** | Hazır eğitilmiş **`hey_jarvis`** modeli var. CPU'da çalışır, çok hafif, sürekli dinlemeye uygun |
| Konuşma sonu | **Silero VAD** | Susunca kaydı otomatik keser |
| STT | **faster-whisper** `large-v3-turbo` (GPU) | Türkçe için en iyi local seçenek. ~1.5–2 GB VRAM, hızlı |
| LLM | **Ollama** + 4–8B araç çağırabilen model | Bkz. aşağıda |
| TTS | **Piper `eren`** + telaffuz sözlüğü + hafif robot efekti (bkz. [[Jarvis - Test Sonuçları]]) | CPU'da çalışır, VRAM yemez, çok hızlı, stabil, streaming |
| Yankı engelleme | **PipeWire echo-cancel** modülü | Hoparlörden çıkan sesi Jarvis'in kendisinin duymaması için |
| Servis | **systemd user service** | Açılışta başlar, çökerse yeniden başlar |

## VRAM bütçesi
Toplam **6 GB**:
- Whisper ≈ **2 GB**
- LLM ≈ **3.5 GB**

> [!warning] gemma4
> Mevcut `gemma4` (6.6 GB) Whisper ile birlikte 6 GB'a **sığmaz** → bir kısmı CPU'ya taşar → yavaşlar.

## LLM adayları
- Qwen3 4B (Q4)
- Qwen3 8B (Q4)
- Daha küçük bir Gemma varyantı

→ **Seçildi: `qwen3:4b-instruct`** (23/23, 0,52 sn). Yedek: `qwen3.5:4b`. Ayrıntı: [[Jarvis - Test Sonuçları]] Bkz. [[Jarvis - Aşamalar#1. Ortam ve model testleri]]

## Hafıza
- **Kalıcı bilgiler:** "Şunu hatırla" denen bilgiler `hafiza.json` dosyasında tutulur ve her konuşmada LLM'e verilir (ör. "en sevdiğim proje jarvis")
- **Sohbet geçmişi:** Son birkaç tur tutulur. Küçük model ve VRAM için kısa olmalı
- İnsan tarafından okunabilir dosya → istenirse elle düzenlenebilir
