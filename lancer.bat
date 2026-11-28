@echo off
chcp 65001 >nul
title The Golden Clean
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo Une erreur est survenue. Verifiez que Python et les dependances sont installes :
    echo   python -m pip install -r requirements.txt
    pause
)
