from __future__ import annotations

import queue
import threading
from tkinter import filedialog
from typing import Callable, Optional

import customtkinter as ctk
from pynput import keyboard

from core import TinyTaskEngine


class TinyTaskApp(ctk.CTk):
    """TinyTask-Modern kompakt, koyu temalı ve oyunlaştırılmış masaüstü arayüzü."""

    SPEED_MAP = {
        "0.5x": 0.5,
        "1x": 1.0,
        "2x": 2.0,
        "5x": 5.0,
    }

    LOOP_MAP = {
        "1": 1,
        "3": 3,
        "5": 5,
        "Sürekli": -1,
    }

    RANK_COLORS = {
        "Çırak Otomasyoncu": "#60A5FA",
        "Makro Ustası": "#F59E0B",
        "Zombi Avcısı": "#A855F7",
    }

    def __init__(self) -> None:
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("TinyTask Modern — Zombie Resurrected")
        self._center_window(480, 340)
        self.resizable(False, False)

        # Thread-safe olay kuyruğu (pynput thread'lerinden Tkinter'a güvenli iletişim)
        self._ui_queue: queue.Queue[Callable[[], None]] = queue.Queue()
        self._hotkey_listener: Optional[keyboard.Listener] = None
        self._play_thread: Optional[threading.Thread] = None

        # Dinamik ekran boyutu + DPI/çoklu monitör esnekliği core içinde hesaplanır
        self.engine = TinyTaskEngine()

        self._build_ui()
        self._refresh_gamification_panel()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # Pencereyi ekranın en üstünde ve odakta göster
        self.after(50, self._bring_to_front)
        # Global kısayol dinleyicisini GUI çizildikten sonra non-blocking başlat
        self.after(150, self._start_global_hotkeys)
        # Kuyruk dinleyicisini başlat
        self.after(50, self._process_ui_queue)

    def _center_window(self, width: int, height: int) -> None:
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _bring_to_front(self) -> None:
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.focus_force()

    def _process_ui_queue(self) -> None:
        try:
            while True:
                callback = self._ui_queue.get_nowait()
                callback()
        except queue.Empty:
            pass
        self.after(50, self._process_ui_queue)

    def _build_ui(self) -> None:
        # Başlık Çubuğu
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(12, 4))

        title_lbl = ctk.CTkLabel(
            header,
            text="⚡ TinyTask Modern",
            font=ctk.CTkFont(size=18, weight="bold"),
        )
        title_lbl.pack(side="left")

        hint_lbl = ctk.CTkLabel(
            header,
            text="F8: Kayıt | F9: Oynat | ESC: Durdur",
            font=ctk.CTkFont(size=11),
            text_color="#9CA3AF",
        )
        hint_lbl.pack(side="right")

        # Ana Butonlar (Kaydet, Oynat, JSON Kaydet, JSON Yükle)
        btn_frame = ctk.CTkFrame(self, corner_radius=10)
        btn_frame.pack(fill="x", padx=16, pady=5)
        for i in range(4):
            btn_frame.grid_columnconfigure(i, weight=1)

        self.btn_record = ctk.CTkButton(
            btn_frame,
            text="● Kaydet (F8)",
            fg_color="#DC2626",
            hover_color="#B91C1C",
            height=36,
            command=self.toggle_record,
        )
        self.btn_record.grid(row=0, column=0, padx=6, pady=8, sticky="ew")

        self.btn_play = ctk.CTkButton(
            btn_frame,
            text="▶ Oynat (F9)",
            fg_color="#16A34A",
            hover_color="#15803D",
            height=36,
            command=self.toggle_play,
        )
        self.btn_play.grid(row=0, column=1, padx=6, pady=8, sticky="ew")

        self.btn_save = ctk.CTkButton(
            btn_frame,
            text="💾 Kaydet",
            height=36,
            command=self.save_json_dialog,
        )
        self.btn_save.grid(row=0, column=2, padx=6, pady=8, sticky="ew")

        self.btn_load = ctk.CTkButton(
            btn_frame,
            text="📂 Yükle",
            height=36,
            command=self.load_json_dialog,
        )
        self.btn_load.grid(row=0, column=3, padx=6, pady=8, sticky="ew")

        # Hız ve Döngü Seçenekleri
        opts_frame = ctk.CTkFrame(self, corner_radius=10)
        opts_frame.pack(fill="x", padx=16, pady=5)
        opts_frame.grid_columnconfigure(1, weight=1)
        opts_frame.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(opts_frame, text="Hız:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=(12, 6), pady=8, sticky="w"
        )
        self.speed_var = ctk.StringVar(value="1x")
        self.speed_menu = ctk.CTkSegmentedButton(
            opts_frame,
            values=list(self.SPEED_MAP.keys()),
            variable=self.speed_var,
        )
        self.speed_menu.grid(row=0, column=1, padx=6, pady=8, sticky="ew")

        ctk.CTkLabel(opts_frame, text="Döngü:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=2, padx=(12, 6), pady=8, sticky="w"
        )
        self.loop_var = ctk.StringVar(value="1")
        self.loop_menu = ctk.CTkOptionMenu(
            opts_frame,
            values=list(self.LOOP_MAP.keys()),
            variable=self.loop_var,
            width=100,
        )
        self.loop_menu.grid(row=0, column=3, padx=(6, 12), pady=8, sticky="ew")

        # Oyunlaştırma (Gamification) & İstatistik Rozet Paneli
        xp_frame = ctk.CTkFrame(self, corner_radius=10)
        xp_frame.pack(fill="x", padx=16, pady=5)

        xp_top = ctk.CTkFrame(xp_frame, fg_color="transparent")
        xp_top.pack(fill="x", padx=12, pady=(8, 2))

        self.rank_badge = ctk.CTkLabel(
            xp_top,
            text="🏆 Rütbe: Çırak Otomasyoncu",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#60A5FA",
        )
        self.rank_badge.pack(side="left")

        self.xp_label = ctk.CTkLabel(
            xp_top,
            text="0 XP | 0 Eylem | 0.0s Kazanıldı",
            font=ctk.CTkFont(size=11),
            text_color="#D1D5DB",
        )
        self.xp_label.pack(side="right")

        self.xp_progress = ctk.CTkProgressBar(xp_frame, height=8)
        self.xp_progress.pack(fill="x", padx=12, pady=(4, 10))
        self.xp_progress.set(0.0)

        # Durum Çubuğu
        status_frame = ctk.CTkFrame(self, height=32, corner_radius=8)
        status_frame.pack(fill="x", padx=16, pady=(5, 10))

        self.status_label = ctk.CTkLabel(
            status_frame,
            text="Durum: Hazır",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#10B981",
        )
        self.status_label.pack(side="left", padx=12, pady=4)

        self.count_label = ctk.CTkLabel(
            status_frame,
            text="Kayıtlı Olay Sayısı: 0",
            font=ctk.CTkFont(size=12),
        )
        self.count_label.pack(side="right", padx=12, pady=4)

    def _refresh_gamification_panel(self) -> None:
        stats = self.engine.stats
        xp = int(stats.get("total_xp", 0))
        actions = int(stats.get("total_actions", 0))
        saved_sec = float(stats.get("saved_seconds", 0.0))
        rank = str(stats.get("rank", "Çırak Otomasyoncu"))

        color = self.RANK_COLORS.get(rank, "#60A5FA")
        self.rank_badge.configure(text=f"🏆 Rütbe: {rank}", text_color=color)
        self.xp_label.configure(
            text=f"{xp} XP | {actions} Eylem | {saved_sec:.1f}s Kazanıldı"
        )

        # Sonraki rütbeye ilerleme çubuğu (0->100, 100->500, 500+)
        if xp < 100:
            progress = xp / 100.0
        elif xp < 500:
            progress = (xp - 100) / 400.0
        else:
            progress = 1.0
        self.xp_progress.set(max(0.0, min(1.0, progress)))

    def _update_status(self, state_text: str, color: str = "#10B981") -> None:
        self.status_label.configure(text=f"Durum: {state_text}", text_color=color)
        self.count_label.configure(
            text=f"Kayıtlı Olay Sayısı: {len(self.engine.events)}"
        )
        self._refresh_gamification_panel()

    def toggle_record(self) -> None:
        if self.engine.is_playing:
            return

        if not self.engine.is_recording:
            self.btn_record.configure(text="■ Durdur (ESC)")
            self._update_status("Kaydediliyor...", "#EF4444")
            self.engine.start_recording(
                on_stop_callback=lambda: self._ui_queue.put(
                    self._on_recording_stopped
                )
            )
        else:
            self.engine.stop_recording()
            self._on_recording_stopped()

    def _on_recording_stopped(self) -> None:
        # F8 kısayol tuşu basımını kayıttan temizle
        self.engine.events = [
            ev for ev in self.engine.events if ev.get("key") != "Key.f8"
        ]
        self.btn_record.configure(text="● Kaydet (F8)")
        self._update_status("Hazır", "#10B981")

    def toggle_play(self) -> None:
        if self.engine.is_recording:
            return

        if self.engine.is_playing:
            self.engine.stop_playback()
            self.btn_play.configure(text="▶ Oynat (F9)")
            self._update_status("Hazır", "#10B981")
            return

        if not self.engine.events:
            self._update_status("Hazır (Boş Makro)", "#F59E0B")
            return

        speed = self.SPEED_MAP.get(self.speed_var.get(), 1.0)
        loops = self.LOOP_MAP.get(self.loop_var.get(), 1)

        self.btn_play.configure(text="■ Durdur (ESC)")
        self._update_status("Oynatılıyor...", "#3B82F6")

        def _worker() -> None:
            self.engine.play_macro(speed=speed, loops=loops, listen_esc=True)
            self._ui_queue.put(self._on_playback_finished)

        self._play_thread = threading.Thread(target=_worker, daemon=True)
        self._play_thread.start()

    def _on_playback_finished(self) -> None:
        self.btn_play.configure(text="▶ Oynat (F9)")
        self._update_status("Hazır (+XP Kazanıldı!)", "#10B981")

    def save_json_dialog(self) -> None:
        if self.engine.is_recording or self.engine.is_playing:
            return
        file_path = filedialog.asksaveasfilename(
            title="Makroyu Kaydet",
            defaultextension=".json",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if file_path:
            self.engine.save_macro(file_path)
            self._update_status("Hazır (Kaydedildi)", "#10B981")

    def load_json_dialog(self) -> None:
        if self.engine.is_recording or self.engine.is_playing:
            return
        file_path = filedialog.askopenfilename(
            title="Makro Yükle",
            filetypes=[("JSON Dosyası", "*.json")],
        )
        if file_path:
            self.engine.load_macro(file_path)
            self._update_status("Hazır (Yüklendi)", "#10B981")

    def _start_global_hotkeys(self) -> None:
        def _on_hotkey_press(
            key: keyboard.Key | keyboard.KeyCode | None,
        ) -> None:
            if key == keyboard.Key.f8:
                self._ui_queue.put(self.toggle_record)
            elif key == keyboard.Key.f9:
                self._ui_queue.put(self.toggle_play)

        self._hotkey_listener = keyboard.Listener(on_press=_on_hotkey_press)
        self._hotkey_listener.daemon = True
        self._hotkey_listener.start()

    def _on_close(self) -> None:
        self.engine.stop_recording()
        self.engine.stop_playback()
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    app = TinyTaskApp()
    app.mainloop()
