@echo off
setlocal
title ERP 系统 - 单机模式
cd /d "%~dp0"

set ERP_MODE=

if exist "dist\ERP系统.exe" (
    start "" "dist\ERP系统.exe"
) else if exist "ERP系统.exe" (
    start "" "ERP系统.exe"
) else if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" main.py
) else (
    start "" python main.py
)

exit
