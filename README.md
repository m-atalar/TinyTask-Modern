# ⚡ TinyTask-Modern — Zombi Yazılım Diriltme Projesi

> **Ders:** YZM-A615 — İleri Ajanik Kodlama (Canlı Görev & "Zombiyi Dirilt" Ödevi)  
> **Yaklaşım:** Clean-Room Reverse Engineering, Spec-Driven Development, Gamification & Eval-First Guardrails

---

## 1. Proje Özeti: Neden TinyTask ve Clean-Room Yaklaşımı?

**TinyTask**, 2000'li yılların başında geliştirilmiş, tekrarlayan fare ve klavye eylemlerini tek tuşla kaydedip oynatan efsanevi bir mikro-otomasyon aracıdır. Ancak orijinal yazılım:
- Yıllardır güncelleme almamakta (terk edilmiş / *zombi yazılım*),
- Kapalı kaynaklı `.rec` ikili (binary) formatı kullandığı için makroların incelenmesine veya düzenlenmesine izin vermemekte,
- Modern yüksek DPI ekranlarda, çoklu monitör sınırlarında ve güncel işletim sistemlerinde güvenlik/kararlılık sorunları yaşamaktadır.

Bu projede **Clean-Room (Temiz Oda)** yaklaşımı uygulanmıştır: Orijinal ikili kod (binary) tersine mühendislikle sökülmemiş; yazılımın **dışarıdan gözlemlenen davranışı** analiz edilerek sıfırdan, okunabilir JSON şeması, güvenlik sınırları (Guardrails), oyunlaştırma (Gamification) ve modern Python yığını (`pynput`, `customtkinter`, `pytest`) ile yeniden inşa edilmiştir.

---

## 2. Zombi Diriltme Hattı (6 Adım)

Ders slaytlarında tanımlanan **6 Adımlı Zombi Diriltme Hattı** uçtan uca uygulanmıştır:

1. **Gözlemle (Observe):** Orijinal TinyTask'ın temel kullanıcı döngüsü (Kaydet $\rightarrow$ Oynat $\rightarrow$ Hız/Döngü Seç $\rightarrow$ Dosyaya Kaydet) ve acil durdurma davranışı gözlemlendi.
2. **Çözümle (Deconstruct):** Girdi yakalama (OS hook), göreli zaman damgası (`delta = t_i - t_{i-1}`), hız ölçekleme (`delta / speed`) ve GUI durum makinesi bileşenlerine ayrıştırıldı.
3. **Spec Çıkar ([SPEC.md](SPEC.md)):** Kod yazılmadan önce tüm fonksiyonel gereksinimler, JSON veri şeması, oyunlaştırma kuralları ve uç durumlar (Guardrails) resmi şartname haline getirildi.
4. **Altın Test Seti ([test_eval.py](test_eval.py)):** Davranış şartnamesini doğrulayan ve donanım bağımlılığını Dependency Injection (`action_executor`, `sleep_fn`) ile soyutlayan **8 Altın Eval Testi** yazıldı.
5. **Yeniden Yaz ([core.py](core.py) & [app.py](app.py)):** Motor katmanı ve arayüz katmanı birbirinden tamamen ayrıştırılarak (Decoupled Architecture) modern koyu temalı masaüstü uygulaması kodlandı.
6. **Eşdeğerlik & İyileştirme (Equivalence & Beyond):** Orijinal davranış %100 korunurken üzerine taşınabilir JSON formatı, güvenlik sınırları ve XP/Rütbe oyunlaştırma mekaniği eklendi.

---

## 3. Kullanılan Ajan Desenleri (Agentic Patterns)

Geliştirme sürecinde iki temel ajan tasarım deseni birlikte çalıştırılmıştır:

- **Orkestratör-İşçiler (Orchestrator-Workers):** Ana ajan görevi; Şartname Yazımı (`SPEC.md`), Çekirdek Motor (`core.py`), Arayüz (`app.py`) ve Test Doğrulama (`test_eval.py`) alt görevlerine bölerek paralel ve uyumlu biçimde inşa etmiştir.
- **Değerlendirici-Optimize Edici (Evaluator-Optimizer):** Her iterasyonda `pytest` altın test seti ve canlı masaüstü çalıştırması birer *Evaluator* olarak kullanılmış; tespit edilen hatalar (ör. thread senkronizasyonu ve sınır dışı koordinatlar) *Optimizer* döngüsüyle anında giderilmiştir.

---

## 4. Andrew Ng'nin 4 Becerisi & Takım Rolleri Karşılığı

| Rol / Beceri | Projedeki Somut Karşılığı |
| :--- | :--- |
| **1. Ürün Sahibi (Product Owner)** | Kullanıcının temel acı noktasını (*pain-point*: tekrarlayan sıkıcı tıklamalar ve şeffaf olmayan makro dosyaları) tanımladı. "Tek çekirdek döngü + bir oyun mekaniği" ilkesiyle **XP & Otomasyon Rütbe Sistemi**ni (`Çırak Otomasyoncu` $\rightarrow$ `Makro Ustası` $\rightarrow$ `Zombi Avcısı`) şartnameye ([SPEC.md](SPEC.md)) ekledi. |
| **2. Mimar (Architect)** | `pynput` + `customtkinter` + `pytest` yığınını seçti. Donanım tetikleyicisini mock'lanabilir tasarladı ve 3 kritik **Guardrail** kurdu: <br>1) Ekran dışı koordinat kırpma (`clamp_coordinates`)<br>2) Maksimum hız tavanı (`MAX_SPEED = 10.0x`)<br>3) Tehlikeli sistem tuşlarını (`ctrl+alt+del`, `alt+f4`, `Key.power`) engelleme. |
| **3. Ajan Pilotu (Agent Pilot)** | Antigravity ajanını yapılandırılmış istemlerle yönlendirdi, arka plan süreçlerini yönetti ve tek tıkla masaüstü başlatıcısını ([baslat.bat](baslat.bat)) üretti. |
| **4. Eval Ustası (Eval Master)** | [test_eval.py](test_eval.py) içinde **8 Altın Test** kurguladı ve geliştirme sırasında kritik hataları yakaladı:<br>• **Yakalanan Hata 1 (GUI Thread Bloklanması):** `pynput` Win32 kancalarının Tkinter `mainloop` thread'ini kilitlemesi tespit edilip thread-safe `queue.Queue` mimarisiyle çözüldü.<br>• **Yakalanan Hata 2 (Koordinat ve Negatif Delta Taşması):** Bozuk JSON'larda negatif gecikme (`delta < 0`) ve ekran dışı (`-500, 99999`) koordinatların imleci kaybetmesi guardrail ile engellendi. |

---

## 5. Altın Test Seti (8 Eval Testi)

| Test Adı | Doğruladığı Kriter |
| :--- | :--- |
| `test_1_json_save_and_load_integrity` | JSON kayıt ve geri yükleme veri bütünlüğü (kayıpsız okuma/yazma). |
| `test_2_speed_multiplier_halves_wait_time` | `2.0x` hız çarpanında toplam bekleme süresinin tam yarıya düşmesi. |
| `test_3_loop_execution_count_and_order` | `loops=3` verildiğinde olayların sırasıyla tam 3 kez tetiklenmesi. |
| `test_4_edge_cases_empty_and_corrupted_data` | Boş makro, bozuk JSON ve negatif zaman farklarında çökmeme. |
| `test_5_guardrail_coordinate_clamping` | Negatif veya aşırı büyük ekran dışı X/Y koordinatlarının ekran sınırlarına kırpılması. |
| `test_6_guardrail_max_speed_and_dangerous_keys` | Hızın `10.0x` ile sınırlandırılması ve `ctrl+alt+del` / `alt+f4` gibi tehlikeli tuşların filtrelenmesi. |
| `test_7_gamification_xp_and_rank_progression` | Her eylemde `+5 XP` kazanımı, süre tasarrufu hesabı ve rütbe terfi sistemi. |
| `test_8_stats_persistence_json` | `stats.json` kalıcılığı ve bozuk istatistik dosyasına karşı dayanıklılık. |

---

## 6. Kurulum ve Çalıştırma

### Bağımlılıkların Kurulumu
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### Uygulamayı Başlatma
Masaüstünden doğrudan **[baslat.bat](baslat.bat)** dosyasına çift tıklayabilir veya terminalden çalıştırabilirsiniz:
```powershell
.\baslat.bat
# veya doğrudan:
.\.venv\Scripts\python.exe app.py
```

### Altın Testleri (Eval) Çalıştırma
```powershell
.\.venv\Scripts\pytest.exe -v
```
