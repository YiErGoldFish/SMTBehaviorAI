@echo off
cd /d "d:\Program\AIProgram\YoloTrain\BehaviorAI"
echo ========================================
echo  FULL BUILD + SYNC + TEST
echo ========================================

echo.
echo [1/4] Cleaning...
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build
echo [OK] Cleaned

echo.
echo [2/4] Running PyInstaller (this takes 5-10 minutes)...
call .venv\Scripts\python.exe -m PyInstaller BehaviorAI.spec --noconfirm --log-level=WARN
echo.
echo Build exit code: %ERRORLEVEL%

echo.
echo [3/4] Syncing missing files...
call .venv\Scripts\python.exe _sync_build.py

echo.
echo [4/4] Verification:
if exist "dist\BehaviorAI\BehaviorAI.exe" (
    echo   [OK] EXE exists
) else (
    echo   [X] EXE MISSING
)
if exist "dist\BehaviorAI\_internal\base_library.zip" (
    echo   [OK] base_library.zip
) else (
    echo   [X] base_library.zip MISSING
)
if exist "dist\BehaviorAI\_internal\PySide6\QtCore.pyd" (
    echo   [OK] PySide6
) else (
    echo   [X] PySide6 MISSING
)

echo.
echo ========================================
echo  DONE! Test with: dist\BehaviorAI\BehaviorAI.exe
echo ========================================
pause
