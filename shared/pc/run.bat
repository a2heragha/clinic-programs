@echo off
chcp 65001 >nul
title فهو يشفين
cd /d "%~dp0"
rem first start: a shortcut on the desktop
if not exist "%USERPROFILE%\Desktop\فهو يشفين.lnk" (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\فهو يشفين.lnk');$s.TargetPath='%~dp0تشغيل فهو يشفين.bat';$s.WorkingDirectory='%~dp0';$s.IconLocation='%~dp0app\static\icon.ico';$s.Save()" >nul 2>&1
)
"%~dp0python\python.exe" "%~dp0app\server.py"
if errorlevel 1 pause
