"""Фоновый монитор заряда: включает/выключает розетку по порогам."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Callable, Optional

from .battery import BatteryStatus, read_battery
from .config import Config
from .yandex import YandexError, YandexHome

log = logging.getLogger("rozetka.monitor")


@dataclass
class MonitorState:
    """Снимок состояния для отображения в трее/окне."""
    battery_percent: int = -1
    on_ac: bool = False
    plug_on: Optional[bool] = None     # последнее известное состояние розетки
    enabled: bool = True
    last_action: str = "—"             # человекочитаемое описание последнего действия
    last_error: str = ""               # текст последней ошибки (если была)


class Monitor:
    """Опрашивает батарею в фоновом потоке и управляет розеткой.

    Логика (гистерезис):
      заряд <= low  -> розетку ВКЛ (заряжаем)
      заряд >= high -> розетку ВЫКЛ
      между         -> не трогаем
    Команда в API отправляется только при смене целевого состояния.
    """

    def __init__(self, cfg: Config, on_update: Optional[Callable[[MonitorState], None]] = None):
        self._cfg = cfg
        self._on_update = on_update
        self._state = MonitorState(enabled=cfg.enabled)
        self._target_on: Optional[bool] = None  # целевое состояние, которое мы хотим
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    # --- публичный API ---

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="rozetka-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=5)

    def update_config(self, cfg: Config) -> None:
        """Применить новые настройки без перезапуска потока."""
        with self._lock:
            self._cfg = cfg
            self._state.enabled = cfg.enabled
        # Сбрасываем цель, чтобы пересчитать с новыми порогами
        self._target_on = None
        self._wake.set()

    @property
    def state(self) -> MonitorState:
        with self._lock:
            # возвращаем копию, чтобы не было гонок при чтении из другого потока
            return MonitorState(**vars(self._state))

    def trigger_now(self) -> None:
        """Принудительно проверить прямо сейчас."""
        self._wake.set()

    # --- внутреннее ---

    def _emit(self) -> None:
        if self._on_update:
            try:
                self._on_update(self.state)
            except Exception:  # колбэк UI не должен ронять монитор
                log.exception("Ошибка в колбэке on_update")

    def _set_state(self, **kwargs) -> None:
        with self._lock:
            for k, v in kwargs.items():
                setattr(self._state, k, v)

    def _run(self) -> None:
        log.info("Монитор запущен")
        while not self._stop.is_set():
            with self._lock:
                cfg = self._cfg
            try:
                self._tick(cfg)
            except Exception as exc:  # никогда не падаем в фоне
                log.exception("Ошибка в цикле монитора")
                self._set_state(last_error=str(exc))
            self._emit()

            # Спим интервал, но просыпаемся на trigger/stop/update
            self._wake.wait(timeout=max(5, cfg.interval_seconds))
            self._wake.clear()
        log.info("Монитор остановлен")

    def _tick(self, cfg: Config) -> None:
        battery = self._read_battery_safe()
        if battery is None:
            return
        self._set_state(
            battery_percent=battery.percent,
            on_ac=battery.on_ac,
        )

        if not cfg.enabled:
            # Пауза — это не ошибка, чистим устаревший текст ошибки
            self._set_state(last_action="Контроль выключен", last_error="")
            return

        errors = cfg.validate()
        if errors:
            self._set_state(last_error="; ".join(errors))
            return

        if battery.percent < 0:
            self._set_state(last_error="Не удалось прочитать уровень заряда")
            return

        # Настройки валидны и заряд прочитан — сбрасываем устаревшую ошибку
        # (например, ту, что осталась с первого запуска при пустом конфиге)
        self._set_state(last_error="")

        # Определяем целевое состояние розетки по порогам
        desired = self._desired_target(battery.percent, cfg)
        if desired is None:
            # В «мёртвой зоне» между порогами — ничего не делаем
            return

        if desired == self._target_on:
            # Цель не изменилась — команду не шлём повторно
            return

        self._apply(cfg, desired, battery.percent)

    def _desired_target(self, percent: int, cfg: Config) -> Optional[bool]:
        if percent <= cfg.low_threshold:
            return True   # включить розетку — заряжать
        if percent >= cfg.high_threshold:
            return False  # выключить розетку
        return None       # между порогами — сохраняем текущее

    def _apply(self, cfg: Config, desired: bool, percent: int) -> None:
        client = YandexHome(cfg.token)
        try:
            client.set_on_off(cfg.device_id, desired)
        except YandexError as exc:
            self._set_state(last_error=str(exc))
            log.error("Не удалось переключить розетку: %s", exc)
            return

        self._target_on = desired
        action = "ВКЛ (заряжаю)" if desired else "ВЫКЛ (стоп зарядка)"
        self._set_state(
            plug_on=desired,
            last_action=f"{action} при {percent}%",
            last_error="",
        )
        log.info("Розетка -> %s при заряде %d%%", "ON" if desired else "OFF", percent)

    def _read_battery_safe(self) -> Optional[BatteryStatus]:
        try:
            return read_battery()
        except OSError as exc:
            self._set_state(last_error=f"Чтение батареи: {exc}")
            log.error("Ошибка чтения батареи: %s", exc)
            return None
