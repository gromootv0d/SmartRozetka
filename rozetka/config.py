"""Загрузка и сохранение настроек в %APPDATA%\\RozetkaBattery\\config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import APP_NAME


def app_data_dir() -> Path:
    """Папка для конфига и логов. На Windows — %APPDATA%, иначе ~/.config (для отладки)."""
    base = os.environ.get("APPDATA")
    if base:
        path = Path(base) / APP_NAME
    else:
        path = Path.home() / ".config" / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


CONFIG_PATH = app_data_dir() / "config.json"
LOG_PATH = app_data_dir() / "rozetka.log"


@dataclass
class Config:
    # Доступ к API Яндекса
    token: str = ""
    device_id: str = ""

    # Пороги заряда (в процентах)
    low_threshold: int = 25   # ниже — включаем розетку (заряжаем)
    high_threshold: int = 80  # выше — выключаем розетку

    # Как часто проверять заряд, секунды
    interval_seconds: int = 60

    # Включён ли автоматический контроль
    enabled: bool = True

    def validate(self) -> list[str]:
        """Возвращает список проблем в настройках (пустой = всё ок)."""
        errors: list[str] = []
        if not self.token.strip():
            errors.append("Не указан OAuth-токен Яндекса.")
        if not self.device_id.strip():
            errors.append("Не указан ID устройства (розетки).")
        if not (1 <= self.low_threshold <= 99):
            errors.append("Нижний порог должен быть в диапазоне 1–99.")
        if not (1 <= self.high_threshold <= 100):
            errors.append("Верхний порог должен быть в диапазоне 1–100.")
        if self.low_threshold >= self.high_threshold:
            errors.append("Нижний порог должен быть меньше верхнего.")
        if self.interval_seconds < 5:
            errors.append("Интервал проверки не может быть меньше 5 секунд.")
        return errors


def load() -> Config:
    """Читает конфиг с диска; при отсутствии/ошибке возвращает значения по умолчанию."""
    if not CONFIG_PATH.exists():
        cfg = Config()
        save(cfg)
        return cfg
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return Config()
    # Берём только известные поля, чтобы не падать на лишних ключах
    known = {f for f in Config().__dataclass_fields__}  # type: ignore[attr-defined]
    clean = {k: v for k, v in data.items() if k in known}
    return Config(**clean)


def save(cfg: Config) -> None:
    """Атомарно записывает конфиг на диск."""
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_PATH)
