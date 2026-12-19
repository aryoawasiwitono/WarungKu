# WarungKu - Sistem Kasir Kios 81A (versi final)

## Tautan penting
| Item | Tautan |
|---|---|
| Video demo aplikasi | (isi setelah video diunggah) |
| Video demo pemasangan | (isi setelah video diunggah) |
| Papan Trello (publik) | (isi dengan tautan board Trello) |
| Installer Windows (.exe) dan aplikasi HP (.apk) | Halaman **Releases** di repository ini |
| Alur aplikasi per role (PDF dan galeri) | [`docs/Flow-Aplikasi-WarungKu.pdf`](docs/Flow-Aplikasi-WarungKu.pdf), [`docs/flow/`](docs/flow/README.md) |

## Cuplikan alur
| Kasir: melayani penjualan | Kasir: buku kasbon | Pemilik: beranda |
|---|---|---|
| <img src="docs/flow/k05-pembayaran-tunai.png" width="220"> | <img src="docs/flow/k10-buku-kasbon.png" width="220"> | <img src="docs/flow/p01-beranda-pemilik.png" width="220"> |

| Pemilik: perlu restock | Pemilik: laporan harian | Pemilik: laba rugi |
|---|---|---|
| <img src="docs/flow/p05-perlu-restock.png" width="220"> | <img src="docs/flow/p18-laporan-harian.png" width="220"> | <img src="docs/flow/p19-laporan-laba-rugi.png" width="220"> |

Galeri lengkap semua langkah ada di [`docs/flow/`](docs/flow/README.md).

Seluruh 14 User Story di Product Backlog sudah berfungsi dan tersimpan di database.

| User Story | Fitur | Di aplikasi |
|---|---|---|
| US-01 | Akun pemilik dan kasir terpisah; kasir tidak bisa mengubah harga atau melihat laporan | Login, menu per peran (dijaga juga di server) |
| US-02 | Tambah, ubah, nonaktifkan barang (nama, harga beli, harga jual, satuan, stok awal) | Barang |
| US-03 | Transaksi beberapa barang, total dan kembalian otomatis, tercatat dengan tanggal, jam, kasir | Kasir |
| US-04 | Stok berkurang otomatis; penjualan melebihi stok ditolak | Kasir |
| US-05 | Barang masuk dari supplier; harga beli terbaru jadi acuan modal, riwayat harga lama tetap ada | Beranda > Barang Masuk |
| US-06 | Pengeluaran (Listrik/Air, Plastik/Kemasan, Gaji, Operasional Lainnya): catat, ubah, hapus | Beranda > Pengeluaran |
| US-07 | Batas minimum stok per barang dan daftar "Perlu Restock" | Barang > Ubah barang; Beranda |
| US-08 | Omzet, jumlah transaksi, dan barang terlaris per tanggal | Laporan > Harian |
| US-09 | Kasbon: bayar nanti atas nama pelanggan, cicilan, pelunasan, daftar yang berutang | Kasir > Bayar Nanti; Kasbon |
| US-10 | Laba bersih per minggu dan per bulan (penjualan - modal barang terjual - pengeluaran) | Laporan > Laba Rugi |
| US-11 | Riwayat per tanggal dan pembatalan transaksi (hanya pemilik, alasan wajib) | Beranda > Riwayat Transaksi |
| US-12 | Opname stok (selisih, penyesuaian, riwayat) dan barang rusak / pakai sendiri | Beranda > Opname Stok, Rusak / Pakai Sendiri |
| US-13 | Barang masuk "belum dibayar" dengan jatuh tempo; daftar utang supplier dan statusnya | Barang Masuk; Beranda > Utang Supplier |
| US-14 | Unduh laporan penjualan dan laba rugi sebagai PDF atau Excel | Laporan > Unduh PDF / Unduh Excel |

## Menjalankan di laptop (untuk pengembangan)
Perlu Python dan Node.js (LTS terbaru). Klik dua kali `start-dev.bat`, lalu buka http://localhost:8443.
Akun awal: `pemilik` / `pemilik123` dan `kasir` / `kasir123`. Data tersimpan di `backend/warungku.db`.

## Membuat installer Windows
Klik dua kali `build-windows.bat` (4 langkah: tampilan, backend, paket Electron, installer). Hasilnya `dist\WarungKu Setup 1.0.0.exe`.
Laptop kasir tidak perlu Python atau Node.js. Data aplikasi terpasang ada di `%APPDATA%\WarungKu\warungku.db` (salin file ini untuk backup).

## Aplikasi HP (APK)
APK adalah aplikasi HP yang terhubung ke server WarungKu di laptop lewat WiFi kios (satu database untuk pemilik dan kasir). Cara membuat dan memasangnya ada di `android/README.md`.

## Tes otomatis
`python backend/test_api.py` menjalankan 64 tes: satu atau lebih per Acceptance Criteria US-01 sampai US-14, ditambah migrasi database dan keamanan penyajian file.

## Aturan penting
- Semua tanggal dan jam memakai WIB (UTC+7), apa pun zona waktu laptop. Nominal disimpan sebagai angka murni.
- Hanya transaksi sah yang dihitung di omzet dan laba. Transaksi yang dibatalkan dikecualikan dan stoknya dikembalikan.
- Kasbon dihitung sebagai penjualan pada hari transaksinya (omzet dan laba), sebelum dibayar.
- Barang yang punya riwayat transaksi atau riwayat barang masuk tidak bisa dihapus, hanya dinonaktifkan.
- Transaksi kasbon tidak bisa dibatalkan jika pelanggan sudah membayar sebagian sehingga sisa utangnya lebih kecil dari nilai transaksi.
- Database lama dimigrasi otomatis saat server dijalankan; data tidak hilang.
