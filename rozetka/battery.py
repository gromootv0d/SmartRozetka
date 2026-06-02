"""Чтение статуса батареи через WinAPI GetSystemPowerStatus."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


@dataclass
class BatteryStatus:
    percent: int        # 0..100, или -1 если неизвестно
    on_ac: bool         # True — питание от сети
    has_battery: bool   # есть ли батарея вообще


def read_battery() -> BatteryStatus:
    """Возвращает текущий статус батареи. Работает только на Windows."""
    status = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):  # type: ignore[attr-defined]
        raise OSError("GetSystemPowerStatus вернул ошибку")

    percent = status.BatteryLifePercent
    if percent == 255:  # неизвестно
        percent = -1

    # BatteryFlag == 128 -> нет системной батареи; 255 -> неизвестно
    flag = status.BatteryFlag & 0xFF
    has_battery = flag not in (128, 255)

    on_ac = (status.ACLineStatus == 1)
    return BatteryStatus(percent=percent, on_ac=on_ac, has_battery=has_battery)
