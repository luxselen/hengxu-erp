@echo off
set "PATH=%SystemRoot%\System32;%SystemRoot%;%PATH%"
if exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" set "PATH=%PATH%;%SystemRoot%\System32\WindowsPowerShell\v1.0"
chcp 936 >nul
setlocal
title ERP系统 - 打包
for %%I in ("%~dp0.") do set "ROOT=%%~fI"
cd /d "%ROOT%"

echo ====================================
echo   ERP 系统打包程序
echo ====================================
echo.

echo [1/5] 检查 Python...
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未安装 Python 或未添加到 PATH
    pause
    exit /b 1
)
echo     OK
echo.

echo [2/5] 安装依赖...
pip install -r requirements.txt -q
if errorlevel 1 (
    echo [错误] 依赖安装失败
    pause
    exit /b 1
)
pip install -r requirements-dev.txt -q
echo     OK
echo.

echo [3/5] 清理旧的构建文件（先备份 dist 运行时文件）...
call :backup_dist
if errorlevel 1 (
    echo [错误] 备份 dist 运行时文件失败，已中止清理
    pause
    exit /b 1
)
if exist "%ROOT%\build" rmdir /s /q "%ROOT%\build" 2>nul
if exist "%ROOT%\dist" rmdir /s /q "%ROOT%\dist" 2>nul
echo     OK
echo.

echo [4/5] 正在打包（约 1-3 分钟）...
pyinstaller --onefile --windowed ^
  --name "ERP系统" ^
  --distpath "%ROOT%\dist" ^
  --workpath "%ROOT%\build" ^
  --specpath "%ROOT%" ^
  --add-data "templates;templates" ^
  --add-data "app/static;app/static" ^
  --hidden-import app ^
  --hidden-import app.config ^
  --hidden-import app.models ^
  --hidden-import app.security ^
  --hidden-import app.blueprints.auth ^
  --hidden-import app.blueprints.base ^
  --hidden-import app.blueprints.sales ^
  --hidden-import app.blueprints.purchase ^
  --hidden-import app.blueprints.finance ^
  --hidden-import app.blueprints.stock ^
  --hidden-import app.blueprints.stock_orders ^
  --hidden-import app.blueprints.report ^
  --hidden-import app.blueprints.invoice ^
  --hidden-import app.blueprints.voucher ^
  --hidden-import app.blueprints.advanced ^
  --hidden-import app.blueprints.ai ^
  --hidden-import app.blueprints.extras ^
  --hidden-import app.ai ^
  --hidden-import app.demo ^
  --hidden-import app.utils ^
  --hidden-import openpyxl ^
  --hidden-import openpyxl.workbook ^
  --hidden-import openpyxl.reader.excel ^
  --hidden-import webview ^
  --hidden-import webview.platforms.edgechromium ^
  --collect-all webview ^
  --collect-all openpyxl ^
  --exclude-module matplotlib ^
  --exclude-module numpy ^
  --exclude-module pandas ^
  --exclude-module tkinter ^
  --exclude-module PyQt5 ^
  --exclude-module PyQt6 ^
  --exclude-module PySide2 ^
  --exclude-module PySide6 ^
  "%ROOT%\main.py"

if errorlevel 1 (
    echo.
    echo [错误] 打包失败，请检查上面的错误信息
    call :restore_dist
    pause
    exit /b 1
)
call :restore_dist
if errorlevel 1 (
    echo [错误] 构建成功但 dist 运行时文件还原失败，请检查上方备份目录
    pause
    exit /b 1
)

echo.
echo [5/5] 完成！
echo.
echo ====================================
echo   打包成功
echo   输出目录: dist\ERP系统.exe
echo ====================================
echo.

:: 自动打开 dist 目录
explorer "%ROOT%\dist"
pause
exit /b 0

:: ---------- 备份/还原 dist 运行时文件（erp.db、.erp_secret.key、logs、uploads、*.demo_backup、说明等） ----------
:backup_dist
set "DIST_BAK="
if not exist "%ROOT%\dist" exit /b 0
set "DIST_BAK=%TEMP%\erp_dist_runtime_bak_%RANDOM%_%RANDOM%"
mkdir "%DIST_BAK%" >nul 2>&1
xcopy "%ROOT%\dist" "%DIST_BAK%" /E /I /Y /Q /H >nul
if errorlevel 2 (
    rmdir /s /q "%DIST_BAK%" >nul 2>&1
    set "DIST_BAK="
    exit /b 1
)
del /q "%DIST_BAK%\*.exe" >nul 2>&1
exit /b 0

:restore_dist
if not defined DIST_BAK exit /b 0
if not exist "%ROOT%\dist" mkdir "%ROOT%\dist" >nul 2>&1
xcopy "%DIST_BAK%" "%ROOT%\dist" /E /I /Y /Q /H >nul
if errorlevel 2 (
    echo [警告] dist 运行时文件还原失败，备份保留在：%DIST_BAK%
    exit /b 1
)
rmdir /s /q "%DIST_BAK%" >nul 2>&1
exit /b 0
