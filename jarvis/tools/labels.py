"""Pencerenin Komutlar sekmesinde gösterilen Türkçe adlar ve kısa açıklamalar (modele giden açıklamalardan ayrı)."""

LABELS = {
    "open_app": ("Uygulama aç", "“Spotify'ı aç”, “terminali aç”"),
    "close_app": ("Uygulama kapat", "“Chrome'u kapat”"),
    "open_url": ("Site aç", "“YouTube'u aç”, “Gmail'i aç”"),
    "web_search": ("İnternette ara", "“Google'da … ara”, “YouTube'da … aç”"),
    "open_folder": ("Klasör aç", "“İndirilenler klasörünü aç”"),
    "open_project_with_claude": ("Projede Claude Code", "“Jarvis projesinde Claude'u aç”"),
    "screen": ("Ekran", "“Ekranı kilitle”, “ekran görüntüsü al”"),
    "media_control": ("Müzik kontrol", "“Durdur”, “devam et”, “sonraki şarkı”"),
    "now_playing": ("Çalan şarkı", "“Ne çalıyor?”"),
    "set_volume": ("Bilgisayarın sesi", "“Sesi yüzde 40 yap”, “sesi kıs”"),
    "spotify_play": ("Spotify'da çal", "“23 listesini aç”, “beğenilenleri karışık çal”"),
    "player_volume": ("Spotify'ın sesi", "“Spotify'ın sesini orta düzeye getir”"),
    "system_info": ("Sistem bilgisi", "“Pil kaç?”, “RAM ne durumda?”"),
    "weather": ("Hava durumu", "“Hava nasıl?”, “yarın Ankara'da hava”"),
    "set_reminder": ("Hatırlatma kur", "“10 dakika sonra çayı hatırlat”"),
    "list_reminders": ("Hatırlatmaları söyle", "“Hatırlatmalarım neler?”"),
    "cancel_reminders": ("Hatırlatmaları sil", "“Bütün hatırlatmaları iptal et”"),
    "take_note": ("Not al", "“Not al: faturayı öde”"),
    "read_notes": ("Notları oku", "“Bugünkü notlarım neler?”"),
    "remember": ("Hatırla", "“Şunu hatırla: …”"),
    "forget": ("Unut", "“… bilgisini unut”"),
    "list_memories": ("Hafızayı söyle", "“Hakkımda neler biliyorsun?”"),
    "claude_usage": ("Claude kullanımı", "“Bugün ne kadar token harcadım?”"),
    "whatsapp_message": ("WhatsApp mesajı", "“Ahmet'e WhatsApp'tan … yaz”"),
    "save_contact": ("Rehbere ekle", "“Ahmet'in numarası 0532…, kaydet”"),
}


def label(name: str, description: str) -> tuple[str, str]:
    return LABELS.get(name, (name.replace("_", " ").capitalize(), description))
