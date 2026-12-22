@echo off
chcp 65001 >nul
echo Khoi dong may chu Python Flask (NihonGo) tai http://127.0.0.1:5000 ...
if exist "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" (
    "%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe" app.py
) else (
    python app.py
)
pause
