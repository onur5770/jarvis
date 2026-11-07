---
tags: [jarvis, sistem]
---
# Sistem
↑ [[Jarvis]]

| | |
|---|---|
| İşletim sistemi | Ubuntu 24.04.5 LTS |
| Masaüstü | GNOME, **Wayland** |
| GPU | **NVIDIA RTX 4050 Laptop — 6 GB VRAM** (sürücü 615) |
| RAM | 16 GB |
| CPU | Intel Alder Lake, 12 çekirdek |
| Boş disk | ~137 GB (disk %85 dolu) |
| Ses | PipeWire + WirePlumber |

## Kurulu olanlar
- Python 3.12, Node, Docker
- **Ollama** → `gemma4` (6.6 GB), `gemma2` (5.4 GB)
- Claude Code, Google Chrome, Firefox, Spotify
- `xdotool` / `ydotool` **yok** (Wayland'de zaten çalışmaz)

## Planı belirleyen kısıtlar
1. **6 GB VRAM** → STT ve LLM aynı karta sığmalı. Ayrıntı: [[Jarvis - Bileşenler#VRAM bütçesi]]
2. **Wayland** → tıklama/klavye taklidi yerine doğrudan komutlar kullanılacak. Ayrıntı: [[Jarvis - Araçlar#Wayland uyumu]]
