from __future__ import annotations

import ctypes
import json
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from pynput import keyboard, mouse


class TinyTaskEngine:
    """TinyTask makro kayıt, JSON serileştirme, guardrail ve oyunlaştırma motoru."""

    MAX_SPEED: float = 10.0
    XP_PER_EVENT: int = 5
    DPI_AND_MULTIMONITOR_SCALE: int = 4
    BLOCKED_KEYS = {
        "ctrl+alt+del",
        "Key.ctrl_alt_del",
        "alt+f4",
        "Key.alt_f4",
        "Key.power",
        "Key.sleep",
    }

    def __init__(
        self,
        action_executor: Optional[Callable[[Dict[str, Any]], None]] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
        stats_path: Optional[Union[str, Path]] = "stats.json",
        screen_bounds: Optional[Tuple[int, int]] = None,
    ) -> None:
        self.events: List[Dict[str, Any]] = []
        self.is_recording: bool = False
        self.is_playing: bool = False
        self._stop_event = threading.Event()
        self._start_time: float = 0.0

        self._mouse_listener: Optional[mouse.Listener] = None
        self._keyboard_listener: Optional[keyboard.Listener] = None
        self._play_esc_listener: Optional[keyboard.Listener] = None

        self._mouse_controller = mouse.Controller()
        self._keyboard_controller = keyboard.Controller()

        self.screen_bounds: Tuple[int, int] = (
            screen_bounds
            if screen_bounds is not None
            else self.get_dynamic_screen_bounds()
        )

        # Test edilebilirlik için dışarıdan enjekte edilebilir tetikleyici ve uyku fonksiyonu
        self._action_executor = action_executor or self._default_execute_action
        self._sleep_fn = sleep_fn or time.sleep

        # Oyunlaştırma (Gamification) & İstatistik durumu
        self.stats_path: Optional[Path] = Path(stats_path) if stats_path else None
        self.stats: Dict[str, Any] = {
            "total_xp": 0,
            "total_actions": 0,
            "saved_seconds": 0.0,
            "rank": "Çırak Otomasyoncu",
        }
        self.load_stats()

    # ------------------------------------------------------------------
    # Oyunlaştırma (Gamification) ve İstatistik Yönetimi
    # ------------------------------------------------------------------
    @staticmethod
    def calculate_rank(xp: int) -> str:
        """XP değerine göre kullanıcının unvanını/rütbesini döndürür."""
        if xp >= 500:
            return "Zombi Avcısı"
        if xp >= 100:
            return "Makro Ustası"
        return "Çırak Otomasyoncu"

    def load_stats(self) -> Dict[str, Any]:
        """İstatistikleri stats.json dosyasından yükler; bozuksa sıfırlar."""
        if self.stats_path and self.stats_path.exists():
            try:
                raw = json.loads(self.stats_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    total_xp = max(0, int(raw.get("total_xp", 0)))
                    total_actions = max(0, int(raw.get("total_actions", 0)))
                    saved_seconds = max(0.0, float(raw.get("saved_seconds", 0.0)))
                    self.stats = {
                        "total_xp": total_xp,
                        "total_actions": total_actions,
                        "saved_seconds": round(saved_seconds, 2),
                        "rank": self.calculate_rank(total_xp),
                    }
                    return self.stats
            except (json.JSONDecodeError, OSError, TypeError, ValueError):
                pass

        self.stats["rank"] = self.calculate_rank(int(self.stats.get("total_xp", 0)))
        return self.stats

    def save_stats(self) -> Optional[Path]:
        """Güncel oyunlaştırma istatistiklerini stats.json dosyasına kaydeder."""
        self.stats["rank"] = self.calculate_rank(int(self.stats.get("total_xp", 0)))
        if not self.stats_path:
            return None
        try:
            self.stats_path.write_text(
                json.dumps(self.stats, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass
        return self.stats_path

    def _record_gamification_progress(
        self, executed_count: int, natural_duration: float
    ) -> None:
        """Oynatılan eylemlerden kazanılan XP, eylem sayısı ve süreyi günceller."""
        if executed_count <= 0:
            return
        gained_xp = executed_count * self.XP_PER_EVENT
        # Her otomatik eylem ayrıca en az 0.15s manuel efor tasarrufu sağlar
        estimated_saved = max(natural_duration, executed_count * 0.15)

        self.stats["total_xp"] = int(self.stats.get("total_xp", 0)) + gained_xp
        self.stats["total_actions"] = (
            int(self.stats.get("total_actions", 0)) + executed_count
        )
        self.stats["saved_seconds"] = round(
            float(self.stats.get("saved_seconds", 0.0)) + estimated_saved, 2
        )
        self.stats["rank"] = self.calculate_rank(self.stats["total_xp"])
        self.save_stats()

    # ------------------------------------------------------------------
    # Guardrails (Güvenlik Sınırları)
    # ------------------------------------------------------------------
    @classmethod
    def get_dynamic_screen_bounds(cls) -> Tuple[int, int]:
        """
        Tkinter ve işletim sistemi metrikleri ile anlık ekran boyutunu dinamik olarak alır;
        DPI ölçeklendirme ve çift/çoklu monitör kurulumlarında sağ/üst kenar kırpmasını
        önlemek için sınırları genişletir.
        """
        width, height = 0, 0

        # 1) Tkinter üzerinden dinamik ekran boyutu (mevcut root varsa onu kullan)
        try:
            default_root = getattr(tk, "_default_root", None)
            if default_root is not None:
                width = int(default_root.winfo_screenwidth())
                height = int(default_root.winfo_screenheight())
            else:
                root = tk.Tk()
                root.withdraw()
                width = int(root.winfo_screenwidth())
                height = int(root.winfo_screenheight())
                root.destroy()
        except Exception:
            pass

        # 2) Windows sanal ekran (çoklu monitör + fiziksel DPI) boyutu
        try:
            user32 = getattr(ctypes, "windll", None)
            if user32 is not None:
                virtual_w = int(user32.user32.GetSystemMetrics(78))  # SM_CXVIRTUALSCREEN
                virtual_h = int(user32.user32.GetSystemMetrics(79))  # SM_CYVIRTUALSCREEN
                primary_w = int(user32.user32.GetSystemMetrics(0))   # SM_CXSCREEN
                primary_h = int(user32.user32.GetSystemMetrics(1))   # SM_CYSCREEN
                width = max(width, virtual_w, primary_w)
                height = max(height, virtual_h, primary_h)
        except Exception:
            pass

        if width <= 0 or height <= 0:
            width, height = 1920, 1080

        # Çift monitör ve yüksek DPI ölçeklendirme (%125, %150, %200+) farklarında
        # mutlak koordinatların sağ kenara/köşelere %100 özgürce gitmesi için esnetme
        return (
            width * cls.DPI_AND_MULTIMONITOR_SCALE,
            height * cls.DPI_AND_MULTIMONITOR_SCALE,
        )

    def _expand_bounds_for_live_point(self, x: Any, y: Any) -> None:
        """Canlı fare kaydında fiziksel koordinat mevcut sınırı aşarsa sınırı esnetir."""
        try:
            ix, iy = int(float(x)), int(float(y))
            max_x, max_y = self.screen_bounds
            if ix > max_x or iy > max_y:
                self.screen_bounds = (max(max_x, ix), max(max_y, iy))
        except (TypeError, ValueError):
            pass

    def clamp_coordinates(self, x: Any, y: Any) -> Tuple[int, int]:
        """Ekran dışı (negatif veya aşırı büyük) koordinatları ekran sınırlarına kırpar."""
        max_x, max_y = self.screen_bounds
        try:
            ix = int(float(x))
        except (TypeError, ValueError):
            ix = 0
        try:
            iy = int(float(y))
        except (TypeError, ValueError):
            iy = 0

        clamped_x = max(0, min(ix, max_x))
        clamped_y = max(0, min(iy, max_y))
        return clamped_x, clamped_y

    @classmethod
    def sanitize_speed(cls, speed: Any) -> float:
        """Hız çarpanını güvenli aralığa (0 < speed <= MAX_SPEED) sınırlar."""
        try:
            speed_val = float(speed)
        except (TypeError, ValueError):
            return 1.0
        if speed_val <= 0:
            return 1.0
        return min(speed_val, cls.MAX_SPEED)

    @classmethod
    def is_safe_key(cls, key_str: Any) -> bool:
        """Tehlikeli sistem tuş kombinasyonlarını filtreler."""
        if not isinstance(key_str, str) or not key_str.strip():
            return False
        normalized = key_str.strip()
        if normalized in cls.BLOCKED_KEYS or normalized.lower() in cls.BLOCKED_KEYS:
            return False
        return True

    # ------------------------------------------------------------------
    # Kayıt (Recording)
    # ------------------------------------------------------------------
    def start_recording(
        self, on_stop_callback: Optional[Callable[[], None]] = None
    ) -> None:
        """Fare ve klavye olaylarını dinlemeye başlar. ESC ile durur."""
        if self.is_recording or self.is_playing:
            return

        self.events.clear()
        self._stop_event.clear()
        self.is_recording = True
        self._start_time = time.perf_counter()
        self._on_record_stop_callback = on_stop_callback

        self._mouse_listener = mouse.Listener(
            on_move=self._on_move,
            on_click=self._on_click,
            on_scroll=self._on_scroll,
        )
        self._keyboard_listener = keyboard.Listener(
            on_press=self._on_press,
            on_release=self._on_release,
        )
        self._mouse_listener.start()
        self._keyboard_listener.start()

    def stop_recording(self) -> List[Dict[str, Any]]:
        """Aktif kaydı durdurur ve kaydedilen olay listesini döndürür."""
        if not self.is_recording:
            return self.events

        self.is_recording = False
        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None

        if getattr(self, "_on_record_stop_callback", None):
            cb = self._on_record_stop_callback
            self._on_record_stop_callback = None
            try:
                cb()
            except Exception:
                pass

        return self.events

    def _elapsed(self) -> float:
        return round(max(0.0, time.perf_counter() - self._start_time), 6)

    def _on_move(self, x: int, y: int) -> None:
        if not self.is_recording:
            return
        self._expand_bounds_for_live_point(x, y)
        cx, cy = self.clamp_coordinates(x, y)
        self.events.append(
            {
                "type": "mouse_move",
                "timestamp": self._elapsed(),
                "x": cx,
                "y": cy,
            }
        )

    def _on_click(
        self, x: int, y: int, button: mouse.Button, pressed: bool
    ) -> None:
        if not self.is_recording:
            return
        self._expand_bounds_for_live_point(x, y)
        cx, cy = self.clamp_coordinates(x, y)
        btn_name = getattr(button, "name", str(button)).replace("Button.", "")
        self.events.append(
            {
                "type": "mouse_click",
                "timestamp": self._elapsed(),
                "x": cx,
                "y": cy,
                "button": btn_name,
                "pressed": bool(pressed),
            }
        )

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        if not self.is_recording:
            return
        self._expand_bounds_for_live_point(x, y)
        cx, cy = self.clamp_coordinates(x, y)
        self.events.append(
            {
                "type": "mouse_scroll",
                "timestamp": self._elapsed(),
                "x": cx,
                "y": cy,
                "dx": int(dx),
                "dy": int(dy),
            }
        )

    def _on_press(
        self, key: Union[keyboard.Key, keyboard.KeyCode, None]
    ) -> Optional[bool]:
        if not self.is_recording or key is None:
            return None

        # ESC acil durdurma: ESC olayını kaydetmeden çık
        if key == keyboard.Key.esc:
            self.stop_recording()
            return False

        serialized = self._serialize_key(key)
        if not self.is_safe_key(serialized):
            return None

        self.events.append(
            {
                "type": "key_press",
                "timestamp": self._elapsed(),
                "key": serialized,
            }
        )
        return None

    def _on_release(
        self, key: Union[keyboard.Key, keyboard.KeyCode, None]
    ) -> Optional[bool]:
        if not self.is_recording or key is None:
            return None
        if key == keyboard.Key.esc:
            return False

        serialized = self._serialize_key(key)
        if not self.is_safe_key(serialized):
            return None

        self.events.append(
            {
                "type": "key_release",
                "timestamp": self._elapsed(),
                "key": serialized,
            }
        )
        return None

    @staticmethod
    def _serialize_key(key: Union[keyboard.Key, keyboard.KeyCode, str]) -> str:
        if isinstance(key, str):
            return key
        if isinstance(key, keyboard.KeyCode):
            if key.char is not None:
                return key.char
            return f"vk:{key.vk}"
        if isinstance(key, keyboard.Key):
            return f"Key.{key.name}"
        return str(key)

    @staticmethod
    def _deserialize_key(
        key_str: str,
    ) -> Union[keyboard.Key, keyboard.KeyCode, str]:
        if key_str.startswith("Key."):
            name = key_str.split("Key.", 1)[1]
            if hasattr(keyboard.Key, name):
                return getattr(keyboard.Key, name)
        if key_str.startswith("vk:"):
            try:
                vk = int(key_str.split("vk:", 1)[1])
                return keyboard.KeyCode.from_vk(vk)
            except ValueError:
                pass
        return key_str

    # ------------------------------------------------------------------
    # JSON Kayıt ve Yükleme
    # ------------------------------------------------------------------
    def save_macro(self, file_path: Union[str, Path]) -> Path:
        """Kayıtlı makro olaylarını JSON dosyasına yazar."""
        path = Path(file_path)
        payload = {
            "version": "1.0",
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "metadata": {
                "event_count": len(self.events),
            },
            "events": self.events,
        }
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return path

    def load_macro(self, file_path: Union[str, Path]) -> List[Dict[str, Any]]:
        """JSON dosyasından makro olaylarını yükler; bozuk veriye karşı korumalıdır."""
        path = Path(file_path)
        if not path.exists():
            self.events = []
            return self.events

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            self.events = []
            return self.events

        if isinstance(raw, dict):
            raw_events = raw.get("events", [])
        elif isinstance(raw, list):
            raw_events = raw
        else:
            raw_events = []

        self.events = self._sanitize_events(raw_events)
        return self.events

    def _sanitize_events(self, raw_events: Any) -> List[Dict[str, Any]]:
        """Bozuk olayları filtreler, koordinatları kırpar ve tehlikeli tuşları engeller."""
        if not isinstance(raw_events, list):
            return []

        valid_types = {
            "mouse_move",
            "mouse_click",
            "mouse_scroll",
            "key_press",
            "key_release",
        }
        cleaned: List[Dict[str, Any]] = []
        for item in raw_events:
            if not isinstance(item, dict):
                continue
            ev_type = item.get("type")
            if ev_type not in valid_types:
                continue

            # Klavye olaylarında tehlikeli tuş guardrail kontrolü
            if ev_type in ("key_press", "key_release"):
                if not self.is_safe_key(item.get("key")):
                    continue

            try:
                ts = float(item.get("timestamp", 0.0))
            except (TypeError, ValueError):
                ts = 0.0

            ev_copy = dict(item)
            ev_copy["timestamp"] = max(0.0, ts)

            # Fare olaylarında ekran sınırı kırpma (coordinate clamping guardrail)
            if ev_type in ("mouse_move", "mouse_click", "mouse_scroll"):
                cx, cy = self.clamp_coordinates(
                    ev_copy.get("x", 0), ev_copy.get("y", 0)
                )
                ev_copy["x"] = cx
                ev_copy["y"] = cy

            cleaned.append(ev_copy)
        return cleaned

    # ------------------------------------------------------------------
    # Oynatma (Playback)
    # ------------------------------------------------------------------
    def stop_playback(self) -> None:
        """Aktif oynatmayı acil olarak durdurur."""
        self._stop_event.set()
        self.is_playing = False
        if self._play_esc_listener:
            try:
                self._play_esc_listener.stop()
            except Exception:
                pass
            self._play_esc_listener = None

    def play_macro(
        self,
        speed: float = 1.0,
        loops: int = 1,
        action_executor: Optional[Callable[[Dict[str, Any]], None]] = None,
        sleep_fn: Optional[Callable[[float], None]] = None,
        listen_esc: bool = False,
    ) -> float:
        """
        Makroyu belirtilen hız çarpanı (`speed`) ve tekrar sayısı (`loops`) ile oynatır.
        Toplam bekleme süresini (saniye) döndürür.
        """
        safe_events = self._sanitize_events(self.events)
        if not safe_events:
            return 0.0

        speed_val = self.sanitize_speed(speed)

        try:
            loops_val = int(loops)
        except (TypeError, ValueError):
            loops_val = 1

        if loops_val == 0:
            return 0.0

        executor = action_executor or self._action_executor
        sleeper = sleep_fn or self._sleep_fn

        self._stop_event.clear()
        self.is_playing = True
        total_wait_time = 0.0
        total_natural_duration = 0.0
        executed_count = 0

        if listen_esc:
            def _on_esc_press(key: Any) -> Optional[bool]:
                if key == keyboard.Key.esc:
                    self.stop_playback()
                    return False
                return None

            self._play_esc_listener = keyboard.Listener(on_press=_on_esc_press)
            self._play_esc_listener.start()

        try:
            iteration = 0
            # loops_val < 0 ise sürekli döngü (stop_playback çağrılana dek)
            while loops_val < 0 or iteration < loops_val:
                if self._stop_event.is_set():
                    break

                prev_ts = 0.0
                for event in safe_events:
                    if self._stop_event.is_set():
                        break

                    current_ts = float(event.get("timestamp", 0.0))
                    delta = max(0.0, current_ts - prev_ts)
                    wait_seconds = delta / speed_val

                    if wait_seconds > 0:
                        sleeper(wait_seconds)
                        total_wait_time += wait_seconds
                        total_natural_duration += delta

                    if self._stop_event.is_set():
                        break

                    try:
                        executor(event)
                        executed_count += 1
                    except Exception:
                        # Bozuk olay verisi oynatmayı çökertmemeli
                        pass

                    prev_ts = max(prev_ts, current_ts)

                iteration += 1
        finally:
            self.stop_playback()
            self._record_gamification_progress(
                executed_count, total_natural_duration
            )

        return round(total_wait_time, 6)

    def _default_execute_action(self, event: Dict[str, Any]) -> None:
        """Gerçek işletim sistemi fare/klavye tetikleyicisi."""
        ev_type = event.get("type")

        if ev_type == "mouse_move":
            x, y = self.clamp_coordinates(event.get("x", 0), event.get("y", 0))
            self._mouse_controller.position = (x, y)

        elif ev_type == "mouse_click":
            x, y = self.clamp_coordinates(event.get("x", 0), event.get("y", 0))
            self._mouse_controller.position = (x, y)
            btn_name = str(event.get("button", "left"))
            btn = getattr(mouse.Button, btn_name, mouse.Button.left)
            if event.get("pressed", True):
                self._mouse_controller.press(btn)
            else:
                self._mouse_controller.release(btn)

        elif ev_type == "mouse_scroll":
            x, y = self.clamp_coordinates(event.get("x", 0), event.get("y", 0))
            self._mouse_controller.position = (x, y)
            dx, dy = int(event.get("dx", 0)), int(event.get("dy", 0))
            self._mouse_controller.scroll(dx, dy)

        elif ev_type == "key_press":
            key_str = str(event.get("key", ""))
            if not self.is_safe_key(key_str):
                return
            key_obj = self._deserialize_key(key_str)
            if key_obj:
                self._keyboard_controller.press(key_obj)

        elif ev_type == "key_release":
            key_str = str(event.get("key", ""))
            if not self.is_safe_key(key_str):
                return
            key_obj = self._deserialize_key(key_str)
            if key_obj:
                self._keyboard_controller.release(key_obj)
