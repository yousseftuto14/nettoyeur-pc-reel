@echo off
chcp 65001 >nul
title Build The Golden Clean - Installateur
cd /d "%~dp0"

echo [1/3] Dependances...
python -m pip install -r requirements.txt

echo.
echo [2/3] Compilation de l'application (mode onedir = demarrage rapide)...
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name "The Golden Clean" ^
  --icon "assets\app_icon.ico" ^
  --add-data "assets\app_icon.ico;assets" main.py
if errorlevel 1 goto :fail

echo.
echo [3/3] Compilation de l'installateur a fichier unique...
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name "Installateur The Golden Clean" ^
  --icon "assets\app_icon.ico" ^
  --add-data "dist\The Golden Clean;_app_payload" installer.py
if errorlevel 1 goto :fail

echo.
if exist "dist\Installateur The Golden Clean.exe" (
    echo ============================================
    echo  TERMINE !
    echo  Installateur : dist\Installateur The Golden Clean.exe
    echo  Application  : dist\The Golden Clean\The Golden Clean.exe
    echo ============================================
    copy /Y "dist\Installateur The Golden Clean.exe" "Installateur The Golden Clean.exe" >nul
) else (
    goto :fail
)
pause
exit /b 0

:fail
echo.
echo ECHEC DE COMPILATION.
pause
exit /b 1
