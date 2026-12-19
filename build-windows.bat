@echo off
REM Build installer WarungKu (jalankan di Windows, dengan Python dan Node.js terpasang)
echo [1/4] Membangun tampilan (Vite)...
call npm run build:frontend || goto :error
echo [2/4] Membangun backend (PyInstaller)...
pip install pyinstaller || goto :error
call npm run build:backend || goto :error
echo [3/4] Memasang paket Electron...
call npm install || goto :error
echo [4/4] Membuat installer...
call npm run dist || goto :error
echo.
echo SELESAI. Installer ada di folder dist\
pause
exit /b 0
:error
echo GAGAL. Lihat pesan error di atas.
pause
exit /b 1
