@echo off
cd /d "%~dp0.."
if not exist "backend\.venv\Scripts\python.exe" (
  echo Lingkungan Python belum siap. Jalankan npm run setup di folder project.
  pause
  exit /b 1
)
"backend\.venv\Scripts\python.exe" "tools\license_admin.py" desk
if errorlevel 1 pause
