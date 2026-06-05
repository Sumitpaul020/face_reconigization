@echo off
echo ================================================
echo  Attendance System v2.0 — Full Upgrade
echo  MIET BCA Group 12
echo ================================================
echo.
echo Installing dependencies...
pip install -r requirements.txt -q
echo.
echo Launching...
python main.py
pause
