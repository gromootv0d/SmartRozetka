"""Управление автозапуском при входе в Windows через ключ реестра HKCU\\...\\Run."""

from __future__ import annotations

import sys
from pathlib import Path

from . import APP_NAME

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _launch_command() -> str:
    """Команда, которую пропишем в автозапуск.

    Если приложение собрано в .exe (PyInstaller) — это путь к exe.
    Иначе запускаем через pythonw.exe -m rozetka, чтобы не мелькала консоль.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    # Режим разработки: подменяем python.exe на pythonw.exe, если он рядом
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    runner = pyw if pyw.exists() else exe
    return f'"{runner}" -m rozetka'


def is_enabled() -> bool:
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable() -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, _launch_command())


def disable() -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
    except FileNotFoundError:
        pass


def set_enabled(value: bool) -> None:
    if value:
        enable()
    else:
        disable()
