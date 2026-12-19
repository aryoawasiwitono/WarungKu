# Alur Aplikasi WarungKu per Role

Screenshot diambil dari aplikasi yang berjalan dengan data contoh Kios 81A. Versi PDF dengan penjelasan proses bisnis: [`../Flow-Aplikasi-WarungKu.pdf`](../Flow-Aplikasi-WarungKu.pdf).

## Alur Kasir

### K1. Layar login

<img src="k01-layar-login.png" width="260">

Kasir membuka aplikasi dan masuk dengan akun miliknya. Pemilik dan kasir memakai akun terpisah.

### K2. Login salah ditolak

<img src="k02-login-salah-ditolak.png" width="260">

Password yang salah ditolak dengan pesan yang jelas (US-01).

### K3. Layar Kasir

<img src="k03-layar-kasir.png" width="260">

Daftar barang aktif. Menu bawah kasir hanya Kasir dan Kasbon: tidak ada menu Barang atau Laporan (US-01).

### K4. Stok tidak cukup

<img src="k04-stok-tidak-cukup.png" width="260">

Menambah barang melebihi stok ditolak dengan pesan sisa stok. Stok tidak bisa menjadi minus (US-04).

### K5. Pembayaran tunai

<img src="k05-pembayaran-tunai.png" width="260">

Rincian belanja dan total dihitung otomatis. Kasir memilih metode Tunai dan mengisi uang yang diterima (US-03).

### K6. Kembalian otomatis

<img src="k06-kembalian-otomatis.png" width="260">

Setelah nominal dipilih, kembalian langsung dihitung. Tombol Simpan aktif bila uang cukup.

### K7. Transaksi berhasil

<img src="k07-transaksi-berhasil.png" width="260">

Transaksi tersimpan dengan tanggal, jam, dan nama kasir. Stok otomatis berkurang (US-03, US-04).

### K8. Bayar nanti (kasbon)

<img src="k08-bayar-nanti-kasbon.png" width="260">

Jika pelanggan belum membayar, kasir memilih Bayar Nanti dan mengisi nama pelanggan (US-09).

### K9. Kasbon tersimpan

<img src="k09-kasbon-tersimpan.png" width="260">

Transaksi tersimpan, stok tetap berkurang, dan nilainya masuk ke buku kasbon pelanggan.

### K10. Buku Kasbon

<img src="k10-buku-kasbon.png" width="260">

Daftar pelanggan yang masih berutang beserta nominalnya (US-09).

### K11. Catat cicilan

<img src="k11-catat-cicilan.png" width="260">

Pada detail pelanggan, kasir mengisi jumlah yang dibayar. Pembayaran melebihi sisa utang ditolak.

### K12. Sisa utang diperbarui

<img src="k12-sisa-utang-diperbarui.png" width="260">

Sisa utang otomatis berkurang dan riwayat catatan bertambah. Jika lunas, pelanggan hilang dari daftar (US-09).

## Alur Pemilik

### P1. Beranda pemilik

<img src="p01-beranda-pemilik.png" width="260">

Ringkasan omzet hari ini, jumlah transaksi, peringatan Perlu Restock, dan semua menu pemilik. Transaksi kasir tadi sudah tampil di sini (US-08).

### P2. Daftar barang

<img src="p02-daftar-barang.png" width="260">

Pemilik melihat harga beli, harga jual, dan stok tiap barang. Barang di bawah batas minimum ditandai Menipis, misalnya Teh Celup di bagian bawah daftar (US-02, US-07).

### P3. Tambah barang

<img src="p03-tambah-barang.png" width="260">

Form barang baru: nama, harga beli, harga jual, stok awal, batas minimum, dan satuan. Semua kolom wajib diisi (US-02).

### P4. Ubah barang

<img src="p04-ubah-barang.png" width="260">

Harga dan batas minimum bisa diubah. Stok dikunci di sini; stok berubah lewat Barang Masuk atau Opname (US-02).

### P5. Perlu Restock

<img src="p05-perlu-restock.png" width="260">

Barang yang stoknya di bawah batas minimum muncul otomatis. Pemilik langsung bisa mencatat barang masuk (US-07).

### P6. Barang masuk dari supplier

<img src="p06-barang-masuk-dari-supplier.png" width="260">

Pemilik mengisi jumlah, harga beli terbaru, supplier, dan tanggal. Jika belum dibayar, centang Belum dibayar dan isi jatuh tempo (US-05, US-13).

### P7. Riwayat barang masuk

<img src="p07-riwayat-barang-masuk.png" width="260">

Stok bertambah, harga beli terbaru jadi acuan modal, dan harga lama tetap tercatat di riwayat (US-05).

### P8. Utang supplier

<img src="p08-utang-supplier.png" width="260">

Tagihan yang belum dibayar tampil dengan status dan tanggal jatuh tempo. Tombol Tandai Lunas dipakai saat sudah dibayar (US-13).

### P9. Catat pengeluaran

<img src="p09-catat-pengeluaran.png" width="260">

Pengeluaran dicatat dengan salah satu dari 4 kategori baku, nominal, tanggal, dan catatan (US-06).

### P10. Daftar pengeluaran

<img src="p10-daftar-pengeluaran.png" width="260">

Pengeluaran tersimpan dan bisa diubah atau dihapus oleh pemilik (US-06).

### P11. Riwayat transaksi

<img src="p11-riwayat-transaksi.png" width="260">

Semua transaksi pada tanggal yang dipilih, termasuk dari kasir. Pemilik bisa memeriksa dan membatalkan transaksi (US-11).

### P12. Batalkan transaksi

<img src="p12-batalkan-transaksi.png" width="260">

Transaksi yang salah input dibatalkan oleh pemilik. Alasan pembatalan wajib diisi (US-11).

### P13. Transaksi dibatalkan

<img src="p13-transaksi-dibatalkan.png" width="260">

Transaksi bertanda DIBATALKAN beserta alasannya. Stok kembali dan omzet berkurang (US-11).

### P14. Opname stok

<img src="p14-opname-stok.png" width="260">

Pemilik mengisi stok fisik di rak. Sistem langsung menampilkan selisih terhadap stok di aplikasi (US-12).

### P15. Hasil opname

<img src="p15-hasil-opname.png" width="260">

Stok aplikasi disesuaikan dengan stok fisik dan riwayat penyesuaian tersimpan (US-12).

### P16. Barang rusak atau kedaluwarsa

<img src="p16-barang-rusak-atau-kedaluwarsa.png" width="260">

Stok dikurangi dalam 3 langkah: pilih barang, isi jumlah, pilih alasan (US-12).

### P17. Riwayat penyesuaian stok

<img src="p17-riwayat-penyesuaian-stok.png" width="260">

Barang rusak tercatat bersama hasil opname di riwayat terakhir (US-12).

### P18. Laporan harian

<img src="p18-laporan-harian.png" width="260">

Omzet, jumlah transaksi, dan barang terlaris pada tanggal yang dipilih. Transaksi yang dibatalkan tidak dihitung (US-08).

### P19. Laporan laba rugi

<img src="p19-laporan-laba-rugi.png" width="260">

Laba bersih per minggu atau bulan: penjualan dikurangi modal barang terjual dan pengeluaran (US-10).

### P20. Beranda setelah semua proses

<img src="p20-beranda-setelah-semua-proses.png" width="260">

Omzet, kasbon, utang supplier, dan Perlu Restock sudah diperbarui oleh proses-proses sebelumnya.
