"""Окно настроек на Tkinter. Создаётся и живёт строго в главном потоке."""

from __future__ import annotations

import threading
from typing import Callable, Optional

import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME
from .config import Config
from .icon import ico_path
from .log_viewer import LogWindow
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
        frm.columnconfigure(1, weight=1)

        r = 0
        # --- Пороги ---
        ttk.Label(frm, text="Включать розетку при заряде ≤ (%)").grid(row=r, column=0, sticky="w", pady=4)
        self._low = tk.IntVar(value=cfg.low_threshold)
        ttk.Spinbox(frm, from_=1, to=99, textvariable=self._low, width=8).grid(row=r, column=1, sticky="e")
        r += 1

        ttk.Label(frm, text="Выключать розетку при заряде ≥ (%)").grid(row=r, column=0, sticky="w", pady=4)
        self._high = tk.IntVar(value=cfg.high_threshold)
        ttk.Spinbox(frm, from_=1, to=100, textvariable=self._high, width=8).grid(row=r, column=1, sticky="e")
        r += 1

        ttk.Label(frm, text="Проверять каждые (секунд)").grid(row=r, column=0, sticky="w", pady=4)
        self._interval = tk.IntVar(value=cfg.interval_seconds)
        ttk.Spinbox(frm, from_=5, to=3600, textvariable=self._interval, width=8).grid(row=r, column=1, sticky="e")
        r += 1

        ttk.Separator(frm, orient="horizontal").grid(row=r, column=0, columnspan=2, sticky="ew", pady=10)
        r += 1

        # --- Доступ к Яндексу ---
        ttk.Label(frm, text="OAuth-токен Яндекса").grid(row=r, column=0, sticky="w", pady=4)
        self._token = tk.StringVar(value=cfg.token)
        ttk.Entry(frm, textvariable=self._token, width=44, show="•").grid(row=r, column=1, sticky="e")
        r += 1

        ttk.Label(frm, text="ID устройства (розетки)").grid(row=r, column=0, sticky="w", pady=4)
        self._device = tk.StringVar(value=cfg.device_id)
        ttk.Entry(frm, textvariable=self._device, width=44).grid(row=r, column=1, sticky="e")
        r += 1

        ttk.Button(frm, text="🔎 Найти и выбрать устройство",
                   command=self._test_connection).grid(row=r, column=0, columnspan=2, sticky="ew", pady=(8, 2))
        r += 1

        # --- Тест управления ---
        test = ttk.LabelFrame(frm, text="Проверка управления розеткой", padding=8)
        test.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(6, 2))
        test.columnconfigure((0, 1, 2), weight=1)
        ttk.Button(test, text="Включить", command=lambda: self._test_switch(True)).grid(row=0, column=0, padx=3, sticky="ew")
        ttk.Button(test, text="Выключить", command=lambda: self._test_switch(False)).grid(row=0, column=1, padx=3, sticky="ew")
        ttk.Button(test, text="Узнать состояние", command=self._test_state).grid(row=0, column=2, padx=3, sticky="ew")
        self._test_status = ttk.Label(test, text="", foreground="#555")
        self._test_status.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        r += 1

        ttk.Separator(frm, orient="horizontal").grid(row=r, column=0, columnspan=2, sticky="ew", pady=10)
        r += 1

        # --- Флаги ---
        self._enabled = tk.BooleanVar(value=cfg.enabled)
        ttk.Checkbutton(frm, text="Автоматический контроль включён",
                        variable=self._enabled).grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
        r += 1

        self._autostart = tk.BooleanVar(value=autostart_get())
        ttk.Checkbutton(frm, text="Запускать при входе в Windows",
                        variable=self._autostart).grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
        r += 1

        # --- Кнопки ---
        btns = ttk.Frame(frm)
        btns.grid(row=r, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        btns.columnconfigure(0, weight=1)
        ttk.Button(btns, text="Журнал…", command=self._open_logs).grid(row=0, column=0, sticky="w")
        ttk.Button(btns, text="Отмена", command=self._close).grid(row=0, column=1, padx=4)
        ttk.Button(btns, text="Сохранить", command=self._save).grid(row=0, column=2, padx=4)

        win.protocol("WM_DELETE_WINDOW", self._close)
        win.update_idletasks()
        self._center(win)
        win.focus_force()

    # ---------- утилиты ----------

    @staticmethod
    def _center(win: tk.Misc) -> None:
        win.update_idletasks()
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - w) // 2}+{(sh - h) // 3}")

    def _set_test_status(self, text: str, ok: bool = True) -> None:
        self._test_status.config(text=text, foreground=("#2a7d2a" if ok else "#b22222"))

    def _collect(self) -> Config:
        return Config(
            token=self._token.get().strip(),
            device_id=self._device.get().strip(),
            low_threshold=int(self._low.get()),
            high_threshold=int(self._high.get()),
            interval_seconds=int(self._interval.get()),
            enabled=bool(self._enabled.get()),
        )

    # ---------- поиск и выбор устройства ----------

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
            self._root.after(0, lambda: self._show_device_picker(devices))

        threading.Thread(target=worker, daemon=True).start()

    def _show_device_picker(self, devices: list[dict]) -> None:
        if not devices:
            messagebox.showinfo(APP_NAME, "Устройства не найдены.", parent=self._win)
            return

        picker = tk.Toplevel(self._win)
        picker.title("Выбор устройства")
        picker.attributes("-topmost", True)
        picker.transient(self._win)

        frm = ttk.Frame(picker, padding=12)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frm, text="Дважды кликните по розетке (тип socket) или выберите и нажмите «Выбрать»:") \
            .grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        cols = ("name", "type", "id")
        tree = ttk.Treeview(frm, columns=cols, show="headings", height=min(10, len(devices)))
        tree.heading("name", text="Название")
        tree.heading("type", text="Тип")
        tree.heading("id", text="ID")
        tree.column("name", width=160, anchor="w")
        tree.column("type", width=140, anchor="w")
        tree.column("id", width=300, anchor="w")
        tree.grid(row=1, column=0, columnspan=2, sticky="nsew")

        vsb = ttk.Scrollbar(frm, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        vsb.grid(row=1, column=2, sticky="ns")

        id_by_item: dict[str, str] = {}
        first_socket = None
        for d in devices:
            dev_id = d.get("id", "")
            dev_type = (d.get("type") or "").replace("devices.types.", "")
            item = tree.insert("", "end", values=(d.get("name", "?"), dev_type, dev_id))
            id_by_item[item] = dev_id
            if first_socket is None and "socket" in dev_type:
                first_socket = item
        if first_socket:
            tree.selection_set(first_socket)
            tree.see(first_socket)

        def choose(_event=None):
            sel = tree.selection()
            if not sel:
                return
            self._device.set(id_by_item.get(sel[0], ""))
            picker.destroy()

        def copy_id():
            sel = tree.selection()
            if not sel:
                return
            dev_id = id_by_item.get(sel[0], "")
            self._root.clipboard_clear()
            self._root.clipboard_append(dev_id)
            self._set_test_status("ID скопирован в буфер обмена.")

        tree.bind("<Double-1>", choose)

        btns = ttk.Frame(frm)
        btns.grid(row=2, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(btns, text="Копировать ID", command=copy_id).grid(row=0, column=0, padx=4)
        ttk.Button(btns, text="Отмена", command=picker.destroy).grid(row=0, column=1, padx=4)
        ttk.Button(btns, text="Выбрать", command=choose).grid(row=0, column=2, padx=4)

        picker.update_idletasks()
        self._center(picker)
        picker.focus_force()

    # ---------- тест управления ----------

    def _fields_for_control(self) -> Optional[tuple[str, str]]:
        token = self._token.get().strip()
        device_id = self._device.get().strip()
        if not token:
            self._set_test_status("Сначала введите токен.", ok=False)
            return None
        if not device_id:
            self._set_test_status("Сначала укажите ID устройства (кнопка «Найти и выбрать»).", ok=False)
            return None
        return token, device_id

    def _test_switch(self, on: bool) -> None:
        creds = self._fields_for_control()
        if not creds:
            return
        token, device_id = creds
        self._set_test_status("Отправляю команду…")

        def worker():
            try:
                YandexHome(token).set_on_off(device_id, on)
                msg = f"Команда отправлена: розетка {'ВКЛ' if on else 'ВЫКЛ'}."
                self._root.after(0, lambda: self._set_test_status(msg, ok=True))
            except YandexError as exc:
                self._root.after(0, lambda: self._set_test_status(str(exc), ok=False))

        threading.Thread(target=worker, daemon=True).start()

    def _test_state(self) -> None:
        creds = self._fields_for_control()
        if not creds:
            return
        token, device_id = creds
        self._set_test_status("Запрашиваю состояние…")

        def worker():
            try:
                state = YandexHome(token).get_on_off_state(device_id)
                if state is None:
                    msg = "Не удалось определить состояние (у устройства нет on/off?)."
                    ok = False
                else:
                    msg = f"Сейчас розетка: {'ВКЛЮЧЕНА' if state else 'ВЫКЛЮЧЕНА'}."
                    ok = True
                self._root.after(0, lambda: self._set_test_status(msg, ok=ok))
            except YandexError as exc:
                self._root.after(0, lambda: self._set_test_status(str(exc), ok=False))

        threading.Thread(target=worker, daemon=True).start()

    # ---------- сохранение ----------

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

    def _open_logs(self) -> None:
        LogWindow(self._root)

    def _close(self) -> None:
        self._win.destroy()
