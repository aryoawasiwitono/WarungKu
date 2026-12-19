@echo off
REM Menjalankan WarungKu (tampilan Figma + backend) di laptop. Perlu Python dan Node.js terpasang.
cd /d "%~dp0"
if not exist "frontend\node_modules" (
  echo Pertama kali: memasang paket tampilan, mohon tunggu beberapa menit...
  pushd frontend
  call npm install
  if errorlevel 1 ( echo GAGAL memasang paket. & popd & pause & exit /b 1 )
  popd
)
start "WarungKu - Backend (jangan ditutup)" cmd /k python backend\server.py
start "WarungKu - Tampilan (jangan ditutup)" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 6 /nobreak >nul
start "" http://localhost:8443
