# WarungKu untuk HP (APK)

Aplikasi HP ini adalah "jendela" ke server WarungKu yang berjalan di laptop kios. Tampilan dan data semuanya datang dari server,
jadi pemilik dan kasir memakai **database yang sama**, dan tampilan baru otomatis ikut tanpa memasang ulang APK.

```
HP pemilik ─┐
            ├─ WiFi kios ─ Laptop (aplikasi WarungKu / EXE) ─ database
HP kasir  ──┘
```

Syarat: laptop menyala dengan aplikasi WarungKu terbuka, dan HP memakai WiFi yang sama. Android 10 ke atas.

## 1. Membuat APK (cara termudah: GitHub, tanpa Android Studio)
1. Push proyek ini ke repository GitHub-mu (folder `android` dan `.github` harus ikut).
2. Buka repository di GitHub, tab **Actions**, pilih **Build APK**, klik **Run workflow**.
3. Tunggu sampai centang hijau (sekitar 3-6 menit), buka hasil build, lalu unduh **WarungKu-APK** di bagian *Artifacts*.
   File zip itu berisi `WarungKu.apk`.

Jika build merah, buka langkah yang gagal, salin pesan error-nya, dan kirim untuk diperbaiki.

### Cara lain: Android Studio
Buka folder `android` di Android Studio, tunggu sinkronisasi Gradle selesai, lalu menu **Build > Build Bundle(s) / APK(s) > Build APK(s)**.
APK ada di `android/app/build/outputs/apk/debug/app-debug.apk`.

## 2. Memasang di HP
1. Kirim `WarungKu.apk` ke HP (WhatsApp ke diri sendiri, Google Drive, atau kabel USB).
2. Buka file-nya. Jika diminta, izinkan *Pasang aplikasi dari sumber ini* untuk aplikasi yang kamu pakai membuka file.
3. Jika Play Protect memberi peringatan "aplikasi tidak dikenal", pilih *Tetap instal*. Itu normal untuk aplikasi buatan sendiri.

## 3. Menghubungkan ke laptop
1. Di laptop, buka aplikasi WarungKu (EXE) dan login sebagai pemilik. Di **Beranda**, kartu **Hubungkan HP** menampilkan alamat server, misalnya `http://192.168.1.10:8000`.
2. Di HP, buka WarungKu, isi alamat itu (cukup `192.168.1.10:8000`), lalu **Sambungkan**.
3. Login seperti biasa. Alamat tersimpan; lain kali langsung masuk ke layar login.
4. Alamat salah atau berubah? Di layar login ketuk **Ganti alamat server**.

**Windows Firewall:** saat pertama kali aplikasi WarungKu dibuka di laptop, Windows menanyakan izin jaringan. Centang **Jaringan pribadi** lalu **Izinkan akses**. Jika terlewat: Windows Defender Firewall > *Allow an app through firewall* > izinkan WarungKu.

**Alamat laptop bisa berubah** setelah router mati atau laptop ganti WiFi. Agar tetap, atur *DHCP reservation* / IP tetap untuk laptop di router.

## Catatan
- Laporan PDF/Excel dari HP disimpan di folder **Download** HP lalu langsung dibuka.
- Tombol Kembali di HP tidak menutup aplikasi (aplikasi tetap hidup di latar belakang) agar login dan keranjang tidak hilang.
- **Keamanan:** siapa pun di WiFi yang sama bisa membuka alamat server. Pakai WiFi pribadi kios (bukan WiFi umum) dan ganti password awal begitu fitur ganti password tersedia.
- Akses dari luar WiFi kios (misalnya pemilik di rumah) belum didukung; itu butuh server yang bisa diakses lewat internet.
