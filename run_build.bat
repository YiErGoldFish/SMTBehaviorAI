@echo off
cd /d D:\Program\AIProgram\YoloTrain\BehaviorAI
call .venv\Scripts\activate.bat
echo === Starting PyInstaller build at %date% %time% >> build_full_log.txt
python -m PyInstaller BehaviorAI.spec --clean --noconfirm >> build_full_log.txt 2>&1
echo === Build finished at %date% %time% Exit: %ERRORLEVEL% >> build_full_log.txt
echo DONE
