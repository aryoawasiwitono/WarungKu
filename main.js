// WarungKu - pembungkus desktop (Electron).
// Menjalankan backend Python di latar belakang, lalu membuka tampilan kasir di jendela sendiri.
const { app, BrowserWindow, Menu, dialog } = require('electron');
const { spawn } = require('child_process');
const net = require('net');
const http = require('http');
const path = require('path');

let backend = null;
let win = null;

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.listen(0, '127.0.0.1', () => { const { port } = s.address(); s.close(() => resolve(port)); });
    s.on('error', reject);
  });
}

// Port tetap 8000 supaya alamat yang disimpan di HP tidak berubah tiap aplikasi dibuka.
// Jika 8000 sedang dipakai program lain, dipilih port bebas (alamat baru tampil di kartu "Hubungkan HP" di Beranda).
function canListen(port) {
  return new Promise((resolve) => {
    const s = net.createServer();
    s.once('error', () => resolve(false));
    s.listen(port, '0.0.0.0', () => s.close(() => resolve(true)));
  });
}
async function pickPort() { return (await canListen(8000)) ? 8000 : freePort(); }

function waitForServer(port, tries = 60) {
  return new Promise((resolve, reject) => {
    const attempt = (n) => {
      http.get({ host: '127.0.0.1', port, path: '/' }, (res) => { res.resume(); resolve(); })
        .on('error', () => (n <= 0 ? reject(new Error('Backend tidak merespons')) : setTimeout(() => attempt(n - 1), 250)));
    };
    attempt(tries);
  });
}

function startBackend(port) {
  const dbPath = path.join(app.getPath('userData'), 'warungku.db'); // data aman di folder user, tidak hilang saat update
  const env = { ...process.env, PORT: String(port), WARUNGKU_HOST: '0.0.0.0', WARUNGKU_DB: dbPath };
  let cmd, args;
  if (app.isPackaged) {
    env.WARUNGKU_INDEX = path.join(process.resourcesPath, 'app', 'index.html');
    cmd = path.join(process.resourcesPath, 'backend', 'warungku-server.exe');
    args = [];
  } else {
    env.WARUNGKU_INDEX = path.join(__dirname, 'frontend', 'dist', 'index.html'); // jalankan `npm run build:frontend` dulu
    cmd = process.platform === 'win32' ? 'python' : 'python3'; // mode pengembangan: pakai Python yang terpasang
    args = [path.join(__dirname, 'backend', 'server.py')];
  }
  backend = spawn(cmd, args, { env, windowsHide: true });
  backend.on('error', (e) => { dialog.showErrorBox('WarungKu', 'Backend gagal dijalankan: ' + e.message); app.quit(); });
  backend.stderr.on('data', (d) => console.error('[backend]', d.toString()));
}

function stopBackend() { if (backend) { backend.kill(); backend = null; } }

async function createWindow() {
  const port = await pickPort();
  startBackend(port);
  try { await waitForServer(port); }
  catch (e) { dialog.showErrorBox('WarungKu', 'Server kasir gagal dimulai.'); return app.quit(); }

  win = new BrowserWindow({ width: 1280, height: 800, minWidth: 900, minHeight: 600, title: 'WarungKu', autoHideMenuBar: true,
    webPreferences: { contextIsolation: true, nodeIntegration: false } });
  Menu.setApplicationMenu(null);
  win.loadURL(`http://127.0.0.1:${port}/`);
  win.on('closed', () => { win = null; });
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) app.quit();
else {
  app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });
  app.whenReady().then(createWindow);
  app.on('window-all-closed', () => app.quit());
  app.on('before-quit', stopBackend);
  process.on('exit', stopBackend);
}
