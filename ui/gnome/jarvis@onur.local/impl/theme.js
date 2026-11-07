// Tema katmanı: renkler ve yüz çizim ayarları TEK yerde. Yeni tema (ör. sci-fi) = bu dosyanın bir kopyası.
// Panelin yerleşimi/yazı tipi stylesheet.css'te; ikisi aynı renkleri kullanır.

export const THEME = {
    name: 'minimal',
    // [r, g, b] 0..1
    fg:       [0.91, 0.92, 0.93],   // ana yazı, uyku/kapalı yüz
    dim:      [0.60, 0.63, 0.66],
    accent:   [0.62, 0.80, 1.00],   // buz mavisi: dinliyor / konuşuyor
    warm:     [0.96, 0.76, 0.42],   // amber: onay bekliyor
    off:      [0.45, 0.47, 0.50],
    lineWidth: 1.9,                 // üst çubuktaki yüzün çizgi kalınlığı (16 px boyda)
};

// Her durumun yüzdeki rengi ve saydamlığı
export const STATE_STYLE = {
    off:       {color: 'off',    alpha: 0.55},
    loading:   {color: 'dim',    alpha: 0.85},
    sleep:     {color: 'fg',     alpha: 0.60},
    listening: {color: 'accent', alpha: 1.00},
    hearing:   {color: 'accent', alpha: 1.00},
    thinking:  {color: 'accent', alpha: 1.00},
    speaking:  {color: 'accent', alpha: 1.00},
    confirm:   {color: 'warm',   alpha: 1.00},
};

export const STATE_TEXT = {
    off:       'Kapalı',
    loading:   'Hazırlanıyor…',
    sleep:     'Uykuda · “Hey Jarvis” deyin',
    listening: 'Dinliyorum',
    hearing:   'Dinliyorum',
    thinking:  'Düşünüyorum',
    speaking:  'Konuşuyor',
    confirm:   'Onayınızı bekliyorum',
};
