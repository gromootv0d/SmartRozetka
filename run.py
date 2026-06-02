"""Точка входа для PyInstaller и для запуска без установки пакета."""

import sys

from rozetka.app import main

if __name__ == "__main__":
    sys.exit(main())
