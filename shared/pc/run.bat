@echo off
title Fahu Yashfin
cd /d "%~dp0"
"%~dp0python\python.exe" "%~dp0app\server.py"
if errorlevel 1 pause
