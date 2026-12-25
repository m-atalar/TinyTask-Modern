# TinyTask-Modern — Davranış Şartnamesi (SPEC)

Bu doküman, klasik **TinyTask** makro kayıt ve oynatma aracının modern Python yığını (`pynput`, `customtkinter`, `pytest`) ile yeniden inşası için davranışsal kuralları, veri şemasını, oyunlaştırma mekaniğini ve güvenlik sınırlarını (Guardrails) tanımlar.

---

## 1. Temel Yetenekler

### 1.1. Fare ve Klavye Kaydı (Recording)
- **Fare Hareketleri (`mouse_move`):** İmlecin ekran üzerindeki `(x, y)` koordinat değişimleri kaydedilir.
- **Fare Tıklamaları (`mouse_click`):** Sol, sağ ve orta tuş basım/bırakım (`pressed: true/false`) olayları `(x, y)` koordinatı ve buton adı ile kaydedilir.
- **Fare Tekerleği (`mouse_scroll`):** Kaydırma miktarları `(dx, dy)` ve koordinatları kaydedilir.
- **Klavye Olayları (`key_press`, `key_release`):** Basılan ve bırakılan standart karakterler veya özel tuşlar (`Key.space`, `Key.enter` vb.) kaydedilir.
- **Zaman Damgaları (`timestamp`):** Her olay, kaydın başlangıç anına (`t = 0.0`) göre geçen süreyi saniye cinsinden (`float`) tutar.

### 1.2. Oynatma ve Zamanlama (Playback)
- Olaylar, ardışık iki olay arasındaki zaman farkı (`delta = current.timestamp - prev.timestamp`) kadar beklenerek sırasıyla tetiklenir.
- **Hız Çarpanı (`speed`):** Bekleme süresi `delta / speed` formülüyle ölçeklenir (`0.5x`, `1.0x`, `2.0x`, `5.0x`).
- **Döngü Sayısı (`loops`):** Makro belirtilen tam sayı kadar (`1`, `3`, `5`) veya sürekli modda (`-1`) durdurulana kadar tekrarlanır.

### 1.3. Oyunlaştırma (Gamification) & Otomasyon Sayacı
- **Tek Çekirdek Döngü + Oyun Mekaniği:** Oynatılan her geçerli makro eylemi kullanıcıya **+5 XP** kazandırır, otomatikleştirilen toplam eylem sayısını (`total_actions`) ve kazanılan tahmini süreyi (`saved_seconds`) artırır.
- **Rütbe (Rank) Sistemi:**
  - `0 – 99 XP`: **Çırak Otomasyoncu**
  - `100 – 499 XP`: **Makro Ustası**
  - `500+ XP`: **Zombi Avcısı**
- Tüm oyunlaştırma verileri `stats.json` dosyasında kalıcı olarak saklanır.

---

## 2. JSON Kayıt Formatı

Makrolar taşınabilir ve okunabilir JSON formatında saklanır:

```json
{
  "version": "1.0",
  "created_at": "2026-10-31T21:22:53",
  "metadata": {
    "event_count": 3
  },
  "events": [
    {
      "type": "mouse_move",
      "timestamp": 0.05,
      "x": 420,
      "y": 300
    },
    {
      "type": "mouse_click",
      "timestamp": 0.25,
      "x": 420,
      "y": 300,
      "button": "left",
      "pressed": true
    },
    {
      "type": "key_press",
      "timestamp": 0.50,
      "key": "a"
    }
  ]
}
```

---

## 3. Uç Durumlar ve Güvenlik Sınırları (Guardrails)

1. **Acil Durdurma (`ESC` Tuşu):**
   - Kayıt sırasında `ESC` tuşuna basıldığında, `ESC` olayı makroya dahil edilmez ve kayıt derhal sonlandırılır.
   - Oynatma sırasında `ESC` tuşu veya durdurma sinyali tetiklendiğinde, aktif döngü ve beklemeler anında kesilir.
2. **Ekran Koordinat Kırpma (Coordinate Clamping Guardrail):**
   - Negatif (`x < 0`, `y < 0`) veya ekran çözünürlüğünü aşan (`x > max_x`, `y > max_y`) koordinatlar güvenli ekran sınırlarına (`[0, max_x]`, `[0, max_y]`) kırpılır.
3. **Maksimum Hız Sınırı (Max Speed Guardrail):**
   - Aşırı yüksek hız çarpanları (`speed > 10.0x`) işletim sistemi olay kuyruğunu kilitlememesi için maksimum `10.0x` sınırına (`MAX_SPEED`) çekilir; `speed <= 0` ise `1.0x` kabul edilir.
4. **Tehlikeli Sistem Tuşları Filtresi (Blocked Keys Guardrail):**
   - `ctrl+alt+del`, `alt+f4`, `Key.power`, `Key.sleep` gibi işletim sistemini veya aktif oturumu kapatabilecek tehlikeli tuşlar kayıt ve oynatma aşamasında filtrelenir.
5. **Boş Kayıt, Negatif Gecikme ve Bozuk Şema Koruması:**
   - Boş makro (`events = []`), bozuk JSON dosyaları veya negatif zaman farkları (`delta < 0`) çökme üretmeden güvenli şekilde (`delta = 0.0`) işlenir.
