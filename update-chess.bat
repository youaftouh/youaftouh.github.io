@echo off
setlocal
"%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -X utf8 -B "%~dp0scripts\update_content.py" chess
exit /b %errorlevel%
