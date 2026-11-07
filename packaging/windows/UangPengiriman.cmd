@echo off
cd /d "%~dp0"
rem Jendela baru milik python.exe, bukan berkas .cmd.
rem Kalau database dinyalakan dari dalam .cmd, Windows menampilkan "Terminate batch job".
start "Uang Pengiriman" /D "%~dp0" "%~dp0python\python.exe" "%~dp0launcher.py"
