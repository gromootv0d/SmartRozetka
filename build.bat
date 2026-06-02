@echo off
REM Сборка RozetkaBattery.exe (один файл, без консоли).
REM Запускать в папке проекта на Windows.

python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm RozetkaBattery.spec

echo.
echo Готово. Файл: dist\RozetkaBattery.exe
pause
