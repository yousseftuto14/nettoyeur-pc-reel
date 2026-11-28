@echo off
chcp 65001 >nul
title Build Youssef Tuto14 - Installateur
cd /d "%~dp0"

echo [1/3] Dependances...
python -m pip install -r requirements.txt

echo.
echo [2/3] Compilation de l'application (mode onedir = demarrage rapide)...
python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name "YoussefTuto14" main.py
if errorlevel 1 goto :fail

echo.
echo [3/3] Compilation de l'installateur a fichier unique...
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name "Installateur Youssef Tuto14" ^
  --add-data "dist\YoussefTuto14;_app_payload" installer.py
if errorlevel 1 goto :fail

echo.
if exist "dist\Installateur Youssef Tuto14.exe" (
    echo ============================================
    echo  TERMINE !
    echo  Installateur : dist\Installateur Youssef Tuto14.exe
    echo  Application  : dist\YoussefTuto14\YoussefTuto14.exe
    echo ============================================
    copy /Y "dist\Installateur Youssef Tuto14.exe" "Installateur Youssef Tuto14.exe" >nul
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
