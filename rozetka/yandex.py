"""Клиент официального API умного дома Яндекса (api.iot.yandex.net/v1.0)."""

from __future__ import annotations

from typing import Optional

import requests

BASE_URL = "https://api.iot.yandex.net/v1.0"
ON_OFF_CAPABILITY = "devices.capabilities.on_off"


class YandexError(Exception):
    """Ошибка обращения к API Яндекса."""


class YandexHome:
    def __init__(self, token: str, timeout: float = 10.0):
        self._token = token.strip()
        self._timeout = timeout

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = f"{BASE_URL}{path}"
        try:
            resp = requests.request(
                method, url, headers=self._headers(), timeout=self._timeout, **kwargs
            )
        except requests.RequestException as exc:
            raise YandexError(f"Сетевая ошибка: {exc}") from exc

        if resp.status_code == 401:
            raise YandexError("Токен недействителен или истёк (401).")
        if resp.status_code == 403:
            raise YandexError("Недостаточно прав у токена (403). Нужны iot:control и iot:view.")
        if resp.status_code >= 400:
            raise YandexError(f"API вернул {resp.status_code}: {resp.text[:300]}")
        try:
            return resp.json()
        except ValueError:
            return {}

    def list_devices(self) -> list[dict]:
        """Список всех устройств пользователя (id, name, type ...)."""
        data = self._request("GET", "/user/info")
        return data.get("devices", [])

    def get_device(self, device_id: str) -> dict:
        """Полная информация об устройстве, включая текущие состояния (state)."""
        return self._request("GET", f"/devices/{device_id}")

    def get_on_off_state(self, device_id: str) -> Optional[bool]:
        """Текущее состояние вкл/выкл розетки. None — если узнать не удалось."""
        device = self.get_device(device_id)
        for cap in device.get("capabilities", []):
            if cap.get("type") == ON_OFF_CAPABILITY:
                state = cap.get("state") or {}
                value = state.get("value")
                if isinstance(value, bool):
                    return value
        return None

    def set_on_off(self, device_id: str, on: bool) -> None:
        """Включить (on=True) или выключить (on=False) розетку."""
        body = {
            "devices": [
                {
                    "id": device_id,
                    "actions": [
                        {
                            "type": ON_OFF_CAPABILITY,
                            "state": {"instance": "on", "value": bool(on)},
                        }
                    ],
                }
            ]
        }
        data = self._request("POST", "/devices/actions", json=body)
        # Проверяем статус действия, если Яндекс его вернул
        for dev in data.get("devices", []):
            for cap in dev.get("capabilities", []):
                action_result = (cap.get("state") or {}).get("action_result") or {}
                if action_result.get("status") == "ERROR":
                    raise YandexError(
                        f"Розетка не приняла команду: {action_result.get('error_message', 'неизвестно')}"
                    )
