"""Позволяет запускать пакет как `python -m rozetka`."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
