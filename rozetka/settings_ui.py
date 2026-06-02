"""Окно настроек на Tkinter. Создаётся и живёт строго в главном потоке."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME
from .config import Config
from .icon import ico_path
from .yandex import YandexError, YandexHome


class SettingsWindow:
    """Модальное (в рамках Tk) окно настроек. Открывается из главного потока."""

    def __init__(
        self,
        root: tk.Tk,
        cfg: Config,
        on_save: Callable[[Config], None],
        autostart_get: Callable[[], bool],
        autostart_set: Callable[[bool], None],
    ):
        self._root = root
        self._cfg = cfg
        self._on_save = on_save
        self._autostart_set = autostart_set

        win = tk.Toplevel(root)
        self._win = win
        win.title(f"{APP_NAME} — настройки")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        _ico = ico_path()
        if _ico:
            try:
                win.iconbitmap(_ico)
            except tk.TclError:
                pass

        frm = ttk.Frame(win, padding=16)
        frm.grid(row=0, column=0, sticky="nsew")

        # --- Пороги ---
        ttk.Label(frm, text="Включать розетку при заряде ≤ (%)").grid(row=0, column=0, sticky="w", pady=4)
        self._low = tk.IntVar(value=cfg.low_threshold)
        ttk.Spinbox(frm, from_=1, to=99, textvariable=self._low, width=8).grid(row=0, column=1, sticky="e")

        ttk.Label(frm, text="Выключать розетку при заряде ≥ (%)").grid(row=1, column=0, sticky="w", pady=4)
        self._high = tk.IntVar(value=cfg.high_threshold)
        ttk.Spinbox(frm, from_=1, to=100, textvariable=self._high, width=8).grid(row=1, column=1, sticky="e")

        ttk.Label(frm, text="Проверять каждые (секунд)").grid(row=2, column=0, sticky="w", pady=4)
        self._interval = tk.IntVar(value=cfg.interval_seconds)
        ttk.Spinbox(frm, from_=5, to=3600, textvariable=self._interval, width=8).grid(row=2, column=1, sticky="e")

        ttk.Separator(frm, orient="horizontal").grid(row=3, column=0, columnspan=2, sticky="ew", pady=10)

        # --- Доступ к Яндексу ---
        ttk.Label(frm, text="OAuth-токен Яндекса").grid(row=4, column=0, sticky="w", pady=4)
        self._token = tk.StringVar(value=cfg.token)
        token_entry = ttk.Entry(frm, textvariable=self._token, width=44, show="•")
        token_entry.grid(row=4, column=1, sticky="e")

        ttk.Label(frm, text="ID устройства (розетки)").grid(row=5, column=0, sticky="w", pady=4)
        self._device = tk.StringVar(value=cfg.device_id)
        ttk.Entry(frm, textvariable=self._device, width=44).grid(row=5, column=1, sticky="e")

        ttk.Button(frm, text="Проверить связь и показать устройства",
                   command=self._test_connection).grid(row=6, column=0, columnspan=2, sticky="ew", pady=(8, 4))

        ttk.Separator(frm, orient="horizontal").grid(row=7, column=0, columnspan=2, sticky="ew", pady=10)

        # --- Флаги ---
        self._enabled = tk.BooleanVar(value=cfg.enabled)
        ttk.Checkbutton(frm, text="Автоматический контроль включён",
                        variable=self._enabled).grid(row=8, column=0, columnspan=2, sticky="w", pady=2)

        self._autostart = tk.BooleanVar(value=autostart_get())
        ttk.Checkbutton(frm, text="Запускать при входе в Windows",
                        variable=self._autostart).grid(row=9, column=0, columnspan=2, sticky="w", pady=2)

        # --- Кнопки ---
        btns = ttk.Frame(frm)
        btns.grid(row=10, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(btns, text="Отмена", command=self._close).grid(row=0, column=0, padx=4)
        ttk.Button(btns, text="Сохранить", command=self._save).grid(row=0, column=1, padx=4)

        win.protocol("WM_DELETE_WINDOW", self._close)
        win.update_idletasks()
        self._center()
        win.focus_force()

    def _center(self) -> None:
        win = self._win
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - w) // 2}+{(sh - h) // 3}")

    def _collect(self) -> Config:
        return Config(
            token=self._token.get().strip(),
            device_id=self._device.get().strip(),
            low_threshold=int(self._low.get()),
            high_threshold=int(self._high.get()),
            interval_seconds=int(self._interval.get()),
            enabled=bool(self._enabled.get()),
        )

    def _test_connection(self) -> None:
        token = self._token.get().strip()
        if not token:
            messagebox.showwarning(APP_NAME, "Сначала введите токен.", parent=self._win)
            return

        def worker():
            try:
                devices = YandexHome(token).list_devices()
            except YandexError as exc:
                self._root.after(0, lambda: messagebox.showerror(APP_NAME, str(exc), parent=self._win))
                return
            lines = [f"{d.get('name', '?')}  —  {d.get('id', '?')}  ({d.get('type', '?')})"
                     for d in devices]
            text = "Найденные устройства:\n\n" + ("\n".join(lines) if lines else "(пусто)")
            text += "\n\nСкопируйте ID нужной розетки в поле «ID устройства»."
            self._root.after(0, lambda: messagebox.showinfo(APP_NAME, text, parent=self._win))

        threading.Thread(target=worker, daemon=True).start()

    def _save(self) -> None:
        cfg = self._collect()
        errors = cfg.validate()
        if errors:
            messagebox.showerror(APP_NAME, "\n".join(errors), parent=self._win)
            return
        try:
            self._autostart_set(bool(self._autostart.get()))
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Не удалось изменить автозапуск: {exc}", parent=self._win)
            return
        self._on_save(cfg)
        self._close()

    def _close(self) -> None:
        self._win.destroy()
