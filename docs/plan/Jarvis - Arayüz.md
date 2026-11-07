---
tags: [jarvis, arayüz]
---
# Arayüz
↑ [[Jarvis]] · [[Jarvis - Mimari]]

Jarvis bilgisayarda **normal bir uygulama** gibi olacak: uygulama menüsünde ikonu olacak, dock'a sabitlenebilecek, bir penceresi olacak.

## Durumlar
```mermaid
stateDiagram-v2
    [*] --> Uyku: Uygulama açılır
    Uyku --> Aktif: "Hey Jarvis"
    Aktif --> Uyku: "Jarvis kapan" veya 5 dk sessizlik
    Aktif --> Kapalı: "Jarvis tamamen kapan"
    Uyku --> Kapalı: Tepsi menüsü → Tamamen kapat
    Kapalı --> Uyku: Uygulama ikonundan tekrar açılır
```

| Durum | Pencere | Mikrofon | Ne yapar |
|---|---|---|---|
| **Uyku** | Gizli | Sadece wake word dinler | Arka planda bekler, üst çubukta yüz ikonu durur |
| **Aktif** | Açık | Konuşmayı dinler | Sohbet eder, komut uygular |
| **Kapalı** | Yok | **Tamamen kapalı** | Program çalışmıyor. Sadece elle tekrar açılınca başlar |

## Sistem komutları
- **"Jarvis kapan"** → pencere gizlenir, arka planda dinlemeye devam eder
- **5 dakika** konuşulmazsa → kendiliğinden uyku moduna geçer
- **"Jarvis tamamen kapan"** → *"Görüşmek üzere efendim"* der, program tamamen kapanır, mikrofonu bırakır
- Bu komutlar **LLM'e gitmez**, doğrudan ve sabit şekilde algılanır (hızlı ve hatasız olsun diye)
- "kapan" ile "tamamen kapan" karışmasın diye önce "tamamen" kelimesi kontrol edilir

## Otomatik başlama
- **Her oturum açılışında** uyku modunda başlar (systemd user service veya GNOME autostart)
- "Jarvis tamamen kapan" sadece **o oturum** için geçerli, bilgisayar yeniden başlayınca Jarvis yine açılır

## Görünüm modları
Üç mod da olacak. Sesle ("Jarvis panel modu", "Jarvis normal pencere", "Jarvis tam ekran") veya üst çubuk menüsünden geçilir, son seçilen mod hatırlanır.

| Mod | Açıklama |
|---|---|
| **Küçük panel** (~400×600) | Küre üstte, konuşma dökümü altta. Çalışırken ekranı kapatmaz. **Varsayılan** |
| **Normal pencere** | Solda küre, sağda konuşma. Sekmeler: Sohbet / Hafıza / Komutlar / Ayarlar |
| **Tam ekran HUD** | Yarı saydam tam ekran kaplama, minimal tarzda. Saat, pil gibi bilgiler köşelerde |

- Küre, konuşma dökümü, işlem kartları **ortak bileşenler**. Üç mod aynı parçaların farklı yerleşimi, yani üçünü yapmak üç kat iş değil
- Yapım sırası: **panel → normal → HUD** (HUD, Wayland'de en çok test gerektiren)

## Tema
**Minimal ama şık ve klas**: sade, koyu, az ama özenli efekt. Tipografi, boşluk ve yumuşak animasyonlarla kaliteli bir his. Küre animasyonu yumuşak ve abartısız olacak.

- Tema **ayrı bir katman** olacak (renkler, efektler ve küre stili tek yerde), sonradan değiştirmek kolay olsun diye
- **Tema değiştirme ve yeni temalar (ör. sci-fi) en son yapılacak:** önce tüm sistem bitecek ve çalıştığından emin olunacak → [[Jarvis - Aşamalar#6. Temalar]]
- Not: GNOME Wayland'de pencere arkasını bulanıklaştırma (blur) uzantı olmadan yapılamıyor, yarı saydamlık çalışıyor

## Pencere içeriği
- **Ortada animasyonlu küre / arc reactor**, duruma göre değişir:
  - dinliyor → sakin parıltı
  - kayıt → mikrofon sesine göre titreşir
  - düşünüyor → döner
  - konuşuyor → Jarvis'in sesine göre dalgalanır
- **Konuşma dökümü:** benim söylediklerim + Jarvis'in cevapları
- **İşlem kartları:** "Chrome açılıyor: youtube.com" gibi
- **Onay kutusu:** riskli işlemlerde Evet/Hayır butonları (sesle de onaylanabilir)
- **Yazı kutusu:** konuşamadığım zamanlar için yazarak komut verme

## Üst çubuktaki yüz
- Ubuntu 24.04'te AppIndicator eklentisi varsayılan olarak açık → üst çubukta ikon gösterilebilir
- İkon **küçük bir yüz**, ifadesi durumu gösterir:
  - 😴 uyku (gözler kapalı)
  - 👀 dinliyor (gözler açık)
  - 🤔 düşünüyor
  - 🗣️ konuşuyor
  - ⚠️ onay bekliyor
- Pencere gizliyken de Jarvis'in ne yaptığını buradan görürüm
- Menü: **Göster**, **Görünüm modu ▸**, **Dinlemeyi duraklat**, **Tamamen kapat**

## Teknoloji
**PySide6 (Qt) + QML**
- Çekirdekle aynı dil (Python), tek program
- Animasyonlar GPU ile çalışır, akıcı ve hafif (Electron gibi tarayıcı içermez)
- Wayland'i doğal olarak destekler

## Wayland riskleri (Aşama 1'de test edilecek)
- GNOME Wayland, uygulamaların **pencere konumunu** ve **her zaman üstte** kalmasını belirlemesine izin vermez → pencere GNOME'un seçtiği yerde açılır
  - Gerekirse çözüm: uygulamayı XWayland üzerinden çalıştırmak (konum ve üstte kalma o zaman çalışır)
- GNOME, arka plandaki bir programın **odağı almasını** engelleyebilir → pencere açılır ama öne gelmeyebilir ya da "Jarvis hazır" bildirimi çıkabilir. Sesli kullanımda odak şart değil ama görünmesi gerekir
