"""Точка входа: трей-приложение с окном настроек и фоновым монитором.

Архитектура потоков:
  - главный поток: Tk-цикл (root спрятан), обрабатывает очередь команд от трея;
  - фоновый поток: pystray-иконка;
  - фоновый поток: монитор заряда.
Трей не может трогать Tk напрямую, поэтому шлёт команды в очередь,
которую главный поток разбирает в root.after().
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
from logging.handlers import RotatingFileHandler

import tkinter as tk

import pystray

from . import APP_NAME, __version__
from . import autostart, config
from .config import LOG_PATH, Config
from .icon import ico_path, make_icon
from .log_viewer import LogWindow
from .monitor import Monitor, MonitorState
from .settings_ui import SettingsWindow

log = logging.getLogger("rozetka")


def _setup_logging() -> None:
    # Ротация: файл до ~512 КБ, храним 3 предыдущих — журнал не разрастается
    handler = RotatingFileHandler(
        LOG_PATH, maxBytes=512 * 1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def _single_instance() -> bool:
    """Гарантирует один экземпляр через именованный мьютекс Windows.

    Возвращает True, если запуск разрешён, False — если уже запущено.
    Вне Windows всегда True.
    """
    try:
        import ctypes
        from ctypes import wintypes
    except (ImportError, ValueError):
        return True
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    kernel32.CreateMutexW(None, wintypes.BOOL(True), f"Global\\{APP_NAME}_mutex")
    ERROR_ALREADY_EXISTS = 183
    return kernel32.GetLastError() != ERROR_ALREADY_EXISTS


class TrayApp:
    def __init__(self) -> None:
        self._cfg: Config = config.load()
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._latest: MonitorState = MonitorState(enabled=self._cfg.enabled)

        # Скрытый корень Tk — нужен для окна настроек и для цикла обработки очереди
        self._root = tk.Tk()
        self._root.withdraw()
        self._ico = ico_path()
        if self._ico:
            try:
                self._root.iconbitmap(self._ico)
            except tk.TclError:
                pass
        self._settings_open = False
        self._log_win: "LogWindow | None" = None

        self._monitor = Monitor(self._cfg, on_update=self._on_monitor_update)
        self._icon = pystray.Icon(
            APP_NAME,
            icon=make_icon(),
            title=self._build_title(self._latest),
            menu=self._build_menu(),
        )

    # ---------- меню трея ----------

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(lambda item: self._build_title(self._latest), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Настройки…", self._menu_settings, default=True),
            pystray.MenuItem("Журнал…", self._menu_logs),
            pystray.MenuItem("Проверить сейчас", self._menu_check_now),
            pystray.MenuItem(
                "Автоматический контроль",
                self._menu_toggle_enabled,
                checked=lambda item: self._cfg.enabled,
            ),
            pystray.MenuItem(
                "Запускать при входе в Windows",
                self._menu_toggle_autostart,
                checked=lambda item: autostart.is_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", self._menu_quit),
        )

    def _build_title(self, st: MonitorState) -> str:
        pct = "?" if st.battery_percent < 0 else f"{st.battery_percent}%"
        if st.plug_on is True:
            plug = "розетка ВКЛ"
        elif st.plug_on is False:
            plug = "розетка ВЫКЛ"
        else:
            plug = "розетка —"
        ctrl = "вкл" if self._cfg.enabled else "пауза"
        title = f"{APP_NAME} • {pct} • {plug} • контроль: {ctrl}"
        if st.last_error:
            title += f"\nОшибка: {st.last_error[:120]}"
        return title

    # ---------- обработчики меню (выполняются в потоке трея) ----------

    def _menu_settings(self, icon, item) -> None:
        self._queue.put("settings")

    def _menu_logs(self, icon, item) -> None:
        self._queue.put("logs")

    def _menu_check_now(self, icon, item) -> None:
        self._monitor.trigger_now()

    def _menu_toggle_enabled(self, icon, item) -> None:
        self._cfg.enabled = not self._cfg.enabled
        config.save(self._cfg)
        self._monitor.update_config(self._cfg)
        self._refresh_icon(self._latest)

    def _menu_toggle_autostart(self, icon, item) -> None:
        try:
            autostart.set_enabled(not autostart.is_enabled())
        except OSError:
            log.exception("Не удалось переключить автозапуск")

    def _menu_quit(self, icon, item) -> None:
        self._queue.put("quit")

    # ---------- обновления состояния ----------

    def _on_monitor_update(self, st: MonitorState) -> None:
        """Вызывается из потока монитора."""
        self._latest = st
        self._refresh_icon(st)

    def _refresh_icon(self, st: MonitorState) -> None:
        try:
            self._icon.icon = make_icon(st.battery_percent, st.plug_on, self._cfg.enabled)
            self._icon.title = self._build_title(st)
            self._icon.update_menu()
        except Exception:
            log.exception("Не удалось обновить иконку")

    # ---------- работа в главном потоке (Tk) ----------

    def _pump_queue(self) -> None:
        try:
            while True:
                cmd = self._queue.get_nowait()
                if cmd == "settings":
                    self._open_settings()
                elif cmd == "logs":
                    self._open_logs()
                elif cmd == "quit":
                    self._shutdown()
                    return
        except queue.Empty:
            pass
        self._root.after(150, self._pump_queue)

    def _open_settings(self) -> None:
        if self._settings_open:
            return
        self._settings_open = True

        def on_save(new_cfg: Config) -> None:
            self._cfg = new_cfg
            config.save(new_cfg)
            self._monitor.update_config(new_cfg)
            self._refresh_icon(self._latest)
            self._monitor.trigger_now()

        win = SettingsWindow(
            self._root,
            self._cfg,
            on_save=on_save,
            autostart_get=autostart.is_enabled,
            autostart_set=autostart.set_enabled,
        )

        def watch_closed() -> None:
            if win._win.winfo_exists():
                self._root.after(200, watch_closed)
            else:
                self._settings_open = False

        self._root.after(200, watch_closed)

    def _open_logs(self) -> None:
        # Если окно уже открыто — просто обновим и поднимем его
        if self._log_win is not None and self._log_win._win.winfo_exists():
            self._log_win.reload()
            self._log_win._win.deiconify()
            self._log_win._win.focus_force()
            return
        self._log_win = LogWindow(self._root)

    def _shutdown(self) -> None:
        log.info("Завершение работы")
        self._monitor.stop()
        try:
            self._icon.stop()
        except Exception:
            pass
        self._root.quit()

    # ---------- запуск ----------

    def run(self) -> None:
        self._monitor.start()
        # Трей в отдельном потоке, Tk-цикл — в главном
        threading.Thread(target=self._icon.run, name="rozetka-tray", daemon=True).start()
        self._root.after(150, self._pump_queue)
        try:
            self._root.mainloop()
        finally:
            self._monitor.stop()


def main() -> int:
    _setup_logging()
    if not _single_instance():
        log.info("Экземпляр уже запущен — выходим")
        return 0
    log.info("Запуск %s v%s", APP_NAME, __version__)
    try:
        TrayApp().run()
    except Exception:
        log.exception("Фатальная ошибка")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
