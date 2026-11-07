---
tags: [jarvis, mimari]
---
# Mimari
↑ [[Jarvis]]

```mermaid
flowchart TD
    M[🎙️ Mikrofon] --> W[1. Wake word<br/>'hey jarvis']
    W -->|algılandı + bip| R[2. Kayıt + VAD<br/>susunca durur]
    R --> S[3. STT<br/>ses → metin]
    S --> L[4. LLM<br/>niyet / araç çağırma]
    L --> T[5. TTS<br/>metin → ses]
    L --> A[6. Araçlar<br/>tarayıcı, klasör, Claude Code...]
    A --> L
    T --> H[🔊 Hoparlör]
    H -.->|takip modu: birkaç sn<br/>wake word gerekmez| R
```

## Akış
1. **Wake word** sürekli ve hafif şekilde dinler → "hey jarvis" duyunca bip sesi çalar
2. **VAD** konuşmanın bittiğini algılar ve kaydı keser
3. **STT** sesi metne çevirir
4. **LLM** niyeti anlar → ya cevap yazar ya da bir [[Jarvis - Araçlar|araç]] çağırır
5. **TTS** cevabı cümle cümle seslendirir (beklemeyi kısaltmak için)
6. Cevaptan sonra **takip modu**: birkaç saniye boyunca tekrar "hey jarvis" demeden konuşulabilir

## Gecikme hedefi
Komut bittikten sonra ilk sesli cevaba kadar **~1.5–2.5 sn**

Bileşen seçimleri: [[Jarvis - Bileşenler]]
