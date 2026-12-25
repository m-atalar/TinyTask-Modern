from pathlib import Path
from typing import Any, Dict, List

import pytest

from core import TinyTaskEngine


def test_1_json_save_and_load_integrity(tmp_path: Path) -> None:
    """Test 1: JSON kayıt ve geri yükleme veri bütünlüğü (kayıpsız okuma/yazma)."""
    engine = TinyTaskEngine(stats_path=tmp_path / "stats.json")
    sample_events: List[Dict[str, Any]] = [
        {"type": "mouse_move", "timestamp": 0.10, "x": 150, "y": 250},
        {
            "type": "mouse_click",
            "timestamp": 0.35,
            "x": 150,
            "y": 250,
            "button": "left",
            "pressed": True,
        },
        {
            "type": "mouse_click",
            "timestamp": 0.45,
            "x": 150,
            "y": 250,
            "button": "left",
            "pressed": False,
        },
        {"type": "key_press", "timestamp": 0.80, "key": "a"},
        {"type": "key_release", "timestamp": 0.95, "key": "a"},
    ]
    engine.events = list(sample_events)

    json_file = tmp_path / "macro_test.json"
    engine.save_macro(json_file)

    assert json_file.exists()

    # Yeni bir motor örneğine geri yükle ve birebir eşleştiğini doğrula
    loaded_engine = TinyTaskEngine(stats_path=tmp_path / "stats.json")
    loaded_events = loaded_engine.load_macro(json_file)

    assert loaded_events == sample_events
    assert loaded_engine.events == sample_events


def test_2_speed_multiplier_halves_wait_time(tmp_path: Path) -> None:
    """Test 2: Hız çarpanı (2.0x hızda toplam bekleme süresinin yarıya düşmesi)."""
    events = [
        {"type": "mouse_move", "timestamp": 0.4, "x": 10, "y": 10},
        {"type": "key_press", "timestamp": 1.0, "key": "x"},
        {"type": "key_release", "timestamp": 2.0, "key": "x"},
    ]

    recorded_waits_1x: List[float] = []
    recorded_waits_2x: List[float] = []

    engine = TinyTaskEngine(
        action_executor=lambda ev: None,
        stats_path=tmp_path / "stats.json",
    )
    engine.events = list(events)

    total_1x = engine.play_macro(
        speed=1.0, loops=1, sleep_fn=lambda s: recorded_waits_1x.append(s)
    )
    total_2x = engine.play_macro(
        speed=2.0, loops=1, sleep_fn=lambda s: recorded_waits_2x.append(s)
    )

    assert pytest.approx(total_1x, rel=1e-5) == 2.0
    assert pytest.approx(total_2x, rel=1e-5) == 1.0
    assert (
        pytest.approx(sum(recorded_waits_2x), rel=1e-5)
        == sum(recorded_waits_1x) / 2.0
    )


def test_3_loop_execution_count_and_order(tmp_path: Path) -> None:
    """Test 3: Döngü (loop=3 verildiğinde olayların tam 3 kez sırayla tetiklenmesi)."""
    events = [
        {"type": "key_press", "timestamp": 0.1, "key": "1"},
        {"type": "key_press", "timestamp": 0.2, "key": "2"},
        {"type": "key_press", "timestamp": 0.3, "key": "3"},
    ]

    triggered_keys: List[str] = []

    engine = TinyTaskEngine(
        action_executor=lambda ev: triggered_keys.append(ev["key"]),
        sleep_fn=lambda _: None,
        stats_path=tmp_path / "stats.json",
    )
    engine.events = list(events)

    engine.play_macro(speed=1.0, loops=3)

    assert len(triggered_keys) == 9
    assert triggered_keys == ["1", "2", "3"] * 3


def test_4_edge_cases_empty_and_corrupted_data(tmp_path: Path) -> None:
    """Test 4: Uç durum (boş makro oynatıldığında veya bozuk veri geldiğinde çökmemesi)."""
    executed: List[Dict[str, Any]] = []
    waits: List[float] = []

    engine = TinyTaskEngine(
        action_executor=lambda ev: executed.append(ev),
        sleep_fn=lambda s: waits.append(s),
        stats_path=tmp_path / "stats.json",
    )

    # 1) Boş makro oynatma
    assert engine.play_macro(speed=1.0, loops=3) == 0.0
    assert executed == []

    # 2) Bozuk JSON dosyası yükleme
    corrupt_file = tmp_path / "corrupt.json"
    corrupt_file.write_text("{bozuk_json: [123, ", encoding="utf-8")
    assert engine.load_macro(corrupt_file) == []
    assert engine.play_macro() == 0.0

    # 3) Negatif zaman farkları, geçersiz tipler ve bozuk değerler içeren liste
    engine.events = [
        "gecersiz_eleman",  # type: ignore[list-item]
        {"type": "unknown_event", "timestamp": 1.0},
        {"type": "key_press", "timestamp": 1.0, "key": "a"},
        {"type": "key_release", "timestamp": 0.2, "key": "a"},  # Negatif delta (-0.8s)
        {"type": "mouse_move", "timestamp": "bozuk_sayi", "x": 0, "y": 0},
    ]

    total_wait = engine.play_macro(speed=-5.0, loops=1)
    # Sadece 3 geçerli olay çalışmalı ve negatif gecikme 0'a sabitlenmeli
    assert len(executed) == 3
    assert all(w >= 0.0 for w in waits)
    assert pytest.approx(total_wait, rel=1e-5) == 1.0


def test_5_guardrail_coordinate_clamping(tmp_path: Path) -> None:
    """Test 5: Guardrail — Ekran dışı negatif veya aşırı büyük koordinatların kırpılması."""
    executed: List[Dict[str, Any]] = []
    engine = TinyTaskEngine(
        action_executor=lambda ev: executed.append(ev),
        sleep_fn=lambda _: None,
        stats_path=tmp_path / "stats.json",
        screen_bounds=(1920, 1080),
    )

    engine.events = [
        {"type": "mouse_move", "timestamp": 0.1, "x": -500, "y": -250},
        {"type": "mouse_click", "timestamp": 0.2, "x": 99999, "y": 54321, "button": "left", "pressed": True},
        {"type": "mouse_scroll", "timestamp": 0.3, "x": "bozuk_x", "y": 500, "dx": 0, "dy": -1},
    ]

    engine.play_macro(speed=1.0, loops=1)

    assert len(executed) == 3
    assert (executed[0]["x"], executed[0]["y"]) == (0, 0)
    assert (executed[1]["x"], executed[1]["y"]) == (1920, 1080)
    assert (executed[2]["x"], executed[2]["y"]) == (0, 500)


def test_6_guardrail_max_speed_and_dangerous_keys(tmp_path: Path) -> None:
    """Test 6: Guardrail — Maksimum hız sınırı (10x) ve tehlikeli sistem tuşlarının engellenmesi."""
    executed: List[Dict[str, Any]] = []
    waits: List[float] = []

    engine = TinyTaskEngine(
        action_executor=lambda ev: executed.append(ev),
        sleep_fn=lambda s: waits.append(s),
        stats_path=tmp_path / "stats.json",
    )

    engine.events = [
        {"type": "key_press", "timestamp": 1.0, "key": "ctrl+alt+del"},
        {"type": "key_press", "timestamp": 2.0, "key": "alt+f4"},
        {"type": "key_press", "timestamp": 3.0, "key": "Key.power"},
        {"type": "key_press", "timestamp": 10.0, "key": "a"},
    ]

    # 100x hız istense bile MAX_SPEED (10.0x) sınırına çekilmeli (10.0s / 10.0x = 1.0s)
    total_wait = engine.play_macro(speed=100.0, loops=1)

    assert len(executed) == 1
    assert executed[0]["key"] == "a"
    assert pytest.approx(total_wait, rel=1e-5) == 1.0


def test_7_gamification_xp_and_rank_progression(tmp_path: Path) -> None:
    """Test 7: Oyunlaştırma — XP kazanımı, eylem sayacı ve rütbe (Rank) terfi sistemi."""
    engine = TinyTaskEngine(
        action_executor=lambda _: None,
        sleep_fn=lambda _: None,
        stats_path=tmp_path / "stats.json",
    )

    assert engine.stats["total_xp"] == 0
    assert engine.stats["rank"] == "Çırak Otomasyoncu"

    # 4 olay * 5 döngü = 20 eylem -> 20 * 5 XP = 100 XP ("Makro Ustası")
    engine.events = [
        {"type": "key_press", "timestamp": 0.2, "key": "w"},
        {"type": "key_release", "timestamp": 0.4, "key": "w"},
        {"type": "mouse_click", "timestamp": 0.6, "x": 100, "y": 100, "button": "left", "pressed": True},
        {"type": "mouse_click", "timestamp": 0.8, "x": 100, "y": 100, "button": "left", "pressed": False},
    ]
    engine.play_macro(speed=2.0, loops=5)

    assert engine.stats["total_actions"] == 20
    assert engine.stats["total_xp"] == 100
    assert engine.stats["rank"] == "Makro Ustası"
    assert engine.stats["saved_seconds"] > 0.0

    # 4 olay * 20 döngü = 80 eylem daha -> +400 XP -> Toplam 500 XP ("Zombi Avcısı")
    engine.play_macro(speed=2.0, loops=20)
    assert engine.stats["total_actions"] == 100
    assert engine.stats["total_xp"] == 500
    assert engine.stats["rank"] == "Zombi Avcısı"


def test_8_stats_persistence_json(tmp_path: Path) -> None:
    """Test 8: Oyunlaştırma — stats.json kalıcılığı ve bozuk istatistik dosyası koruması."""
    stats_file = tmp_path / "stats.json"

    engine_1 = TinyTaskEngine(
        action_executor=lambda _: None,
        sleep_fn=lambda _: None,
        stats_path=stats_file,
    )
    engine_1.events = [
        {"type": "key_press", "timestamp": 0.5, "key": "space"},
        {"type": "key_release", "timestamp": 1.0, "key": "space"},
    ]
    engine_1.play_macro(speed=1.0, loops=3)  # 6 eylem -> 30 XP

    assert stats_file.exists()

    # Yeni bir motor başlatıldığında stats.json'dan kaldığı yerden devam etmeli
    engine_2 = TinyTaskEngine(
        action_executor=lambda _: None,
        sleep_fn=lambda _: None,
        stats_path=stats_file,
    )
    assert engine_2.stats["total_xp"] == 30
    assert engine_2.stats["total_actions"] == 6
    assert engine_2.stats["rank"] == "Çırak Otomasyoncu"

    # Bozuk stats.json yazıldığında çökmemeli
    stats_file.write_text("{bozuk_istatistik", encoding="utf-8")
    engine_3 = TinyTaskEngine(stats_path=stats_file)
    assert engine_3.stats["total_xp"] == 0
    assert engine_3.stats["rank"] == "Çırak Otomasyoncu"
