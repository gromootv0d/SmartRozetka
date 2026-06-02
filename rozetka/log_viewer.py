"""Окно просмотра журнала: последние N строк, обновление, открытие файла, очистка."""

from __future__ import annotations

import os
import sys

import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME
from .config import LOG_PATH
from .icon import ico_path


def _read_tail(n: int) -> str:
    """Возвращает последние n строк лог-файла."""
    try:
        with open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except FileNotFoundError:
        return "(журнал пока пуст)"
    except OSError as exc:
        return f"(не удалось прочитать журнал: {exc})"
    if not lines:
        return "(журнал пока пуст)"
    return "".join(lines[-n:])


class LogWindow:
    """Окно журнала. Создаётся в главном потоке Tk."""

    DEFAULT_N = 300

    def __init__(self, root: tk.Tk):
        self._root = root
        win = tk.Toplevel(root)
        self._win = win
        win.title(f"{APP_NAME} — журнал")
        win.geometry("820x500")
        win.minsize(560, 320)
        _ico = ico_path()
        if _ico:
            try:
                win.iconbitmap(_ico)
            except tk.TclError:
                pass

        frm = ttk.Frame(win, padding=10)
        frm.grid(row=0, column=0, sticky="nsew")
        win.rowconfigure(0, weight=1)
        win.columnconfigure(0, weight=1)
        frm.rowconfigure(1, weight=1)
        frm.columnconfigure(0, weight=1)

        # Панель инструментов
        bar = ttk.Frame(frm)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(bar, text="Показывать последних строк:").pack(side="left")
        self._n = tk.IntVar(value=self.DEFAULT_N)
        ttk.Spinbox(bar, from_=50, to=5000, increment=50, width=7,
                    textvariable=self._n, command=self.reload).pack(side="left", padx=(4, 12))
        ttk.Button(bar, text="Обновить", command=self.reload).pack(side="left", padx=2)
        ttk.Button(bar, text="Открыть файл журнала", command=self._open_file).pack(side="left", padx=2)
        ttk.Button(bar, text="Очистить", command=self._clear).pack(side="left", padx=2)
        ttk.Button(bar, text="Закрыть", command=win.destroy).pack(side="right")

        # Текстовое поле с моноширинным шрифтом
        self._text = tk.Text(frm, wrap="none", font=("Consolas", 9), state="disabled")
        self._text.grid(row=1, column=0, sticky="nsew")
        vsb = ttk.Scrollbar(frm, orient="vertical", command=self._text.yview)
        hsb = ttk.Scrollbar(frm, orient="horizontal", command=self._text.xview)
        self._text.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.grid(row=1, column=1, sticky="ns")
        hsb.grid(row=2, column=0, sticky="ew")

        ttk.Label(frm, text=str(LOG_PATH), foreground="#777").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.reload()
        self._center()
        win.focus_force()

    def _center(self) -> None:
        win = self._win
        win.update_idletasks()
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"+{(sw - w) // 2}+{(sh - h) // 3}")

    def reload(self) -> None:
        content = _read_tail(max(1, int(self._n.get())))
        self._text.config(state="normal")
        self._text.delete("1.0", "end")
        self._text.insert("1.0", content)
        self._text.config(state="disabled")
        self._text.see("end")  # прокрутка к свежим записям

    def _open_file(self) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(LOG_PATH))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f'open "{LOG_PATH}"')
            else:
                os.system(f'xdg-open "{LOG_PATH}"')
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Не удалось открыть файл: {exc}", parent=self._win)

    def _clear(self) -> None:
        if not messagebox.askyesno(APP_NAME, "Очистить журнал?", parent=self._win):
            return
        try:
            open(LOG_PATH, "w", encoding="utf-8").close()
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Не удалось очистить: {exc}", parent=self._win)
            return
        self.reload()
