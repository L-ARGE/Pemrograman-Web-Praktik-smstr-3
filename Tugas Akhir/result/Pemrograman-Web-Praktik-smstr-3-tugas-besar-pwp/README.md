# E-Kos (DAIsuki) — Sistem Manajemen Operasional & Keluhan Rumah Kos

Aplikasi web berbasis **Python Flask**, **HTML + Bootstrap 5 (Jinja2)**, dan **PostgreSQL** untuk mengelola operasional rumah kos secara terpusat. Sistem ini mendukung halaman publik untuk **Pengunjung (Guest)** serta dua peran login terproteksi, yaitu **Pemilik Kos (Admin)** dan **Penghuni Kos (User)**, dengan registrasi mandiri berbasis token sekali pakai tanpa kolom *username* dan *email*.

> **Catatan Revisi v2:** Seluruh alur, aturan bisnis, skema database (`db_kost.sql`), dan kontrak REST API pada dokumen ini telah diselaraskan ke alur token terbaru tanpa *username* dan *email*.

---

## 1. Ringkasan Proyek

| Aspek | Keterangan |
| :--- | :--- |
| **Nama Sistem** | E-Kos (DAIsuki): Sistem Manajemen Operasional & Keluhan Rumah Kos |
| **Jenis Aplikasi** | Aplikasi web *hybrid* (Jinja2 SSR + REST API JSON) dengan dua peran login (Admin & User) dan halaman publik (Guest) |
| **Teknologi** | Python Flask (backend), HTML + Bootstrap 5 dengan template Jinja2 (frontend), PostgreSQL (basis data) |
| **Pengguna** | Pemilik Kos (Admin), Penghuni Kos (User), dan Calon Penghuni (Pengunjung/Guest) |
| **Sumber Kebutuhan** | Tugas Besar Pemrograman Web Praktik dan ketentuan revisi terbaru tim (registrasi token tanpa *username* & *email*) |

---

## 2. Latar Belakang Masalah dan Solusi

### 2.1 Kondisi Saat Ini
Pemilik kos umumnya mengelola operasional secara manual. Pembayaran sewa bulanan, ketersediaan kamar, dan laporan kerusakan fasilitas (keran bocor, Wi-Fi mati, dan sebagainya) dicatat di buku tulis atau tersebar di grup chat. Akibatnya, keluhan penghuni sering terlewat, data pembayaran sulit ditelusuri, dan status kamar sering tidak akurat.

### 2.2 Identifikasi Masalah dan Solusi

| Masalah Operasional | Dampak | Solusi di E-Kos (DAIsuki) |
| :--- | :--- | :--- |
| Ketersediaan dan lokasi kamar tidak terpusat | Calon penghuni harus bertanya berulang kali soal kamar kosong dan lokasi kos | Halaman publik menampilkan layout kamar, status (`kosong`/`terisi`), link Google Maps, dan tombol WhatsApp pemilik |
| Pendaftaran penghuni tidak terkontrol | Orang yang belum membayar dapat masuk ke dalam sistem | Registrasi dibatasi dengan token (`KOS-XXXXXXXX`) dari Admin setelah pembayaran awal diterima, tanpa kolom *username* dan *email* |
| Keluhan fasilitas dicatat di buku atau grup chat | Keluhan tenggelam, penanganan lambat, penghuni tidak tahu progresnya | Sistem tiket keluhan dengan foto bukti, pelacakan status berurutan, dan notifikasi balasan melalui **Inbox** |
| Pembayaran & perpanjangan sewa dicatat manual | Rekap sulit, penghuni lupa jatuh tempo, rawan sengketa | Pengingat otomatis **H-7** dan **H-1**, unggah bukti bayar, hitung mundur hari di UI Admin, riwayat, dan notifikasi ke **Inbox** |
| Data penghuni yang sudah keluar tidak rapi | Akun lama masih aktif dan status kamar tidak sinkron | Penghuni mengajukan keluar kos disertai alasan; setelah dikonfirmasi Admin, akun dinonaktifkan (*soft delete*) dan kamar kembali `kosong` |

### 2.3 Solusi Sistem
E-Kos memusatkan tiga proses utama dalam satu aplikasi web:
1. Penempatan kamar yang dikendalikan melalui token registrasi sekali pakai dari Admin setelah pembayaran awal.
2. Siklus pembayaran/perpanjangan sewa bulanan beserta unggah bukti bayar dan pengingat H-7/H-1.
3. Pelaporan dan penanganan keluhan fasilitas yang terhubung ke fitur **Inbox**.

---

## 3. Tujuan dan Ruang Lingkup

### 3.1 Tujuan
- Mendigitalkan pencatatan status kamar, pembayaran/perpanjangan sewa, dan keluhan fasilitas.
- Memudahkan calon penghuni melihat layout kamar, ketersediaan, dan lokasi kos melalui link Google Maps.
- Membatasi registrasi akun hanya bagi calon penghuni yang telah menerima token dari Admin setelah pembayaran awal (tanpa kolom *username* dan *email*).
- Memastikan setiap keluhan dan pembayaran tercatat rapi, memiliki foto bukti, serta progresnya masuk ke **Inbox** penghuni.
- Mengurangi risiko keterlambatan bayar melalui pengingat otomatis **7 hari (H-7)** dan **1 hari (H-1)** sebelum jatuh tempo serta hitung mundur hari di sisi Admin.

### 3.2 Dalam Lingkup
- Halaman publik: layout E-Kos, status kamar (`kosong`/`terisi`), link Google Maps, dan tautan WhatsApp pemilik.
- Pembuatan token registrasi (`KOS-XXXXXXXX`) oleh Admin melalui panel Admin atau skrip CLI Python (`generate_token.py`).
- Registrasi mandiri menggunakan token, nama lengkap, nomor HP, password, dan pilihan kamar (tanpa *username* dan *email*).
- Login dan logout dua peran (`Admin` dan `User`).
- Dashboard User & Dashboard Admin.
- Fitur **Inbox** sebagai pusat notifikasi balasan keluhan, verifikasi pembayaran, pengingat jatuh tempo, dan keluar kos.
- Keluhan dengan foto bukti (maksimal 3 foto, 3 MB per foto, format JPG/JPEG/PNG/WEBP) dan status penanganan berurutan.
- Pengingat pembayaran (H-7 dan H-1), perpanjangan sewa, unggah bukti bayar (tunai/non-tunai via foto), serta hitung mundur hari jatuh tempo di UI Admin.
- Pengelolaan data dan status kamar oleh Admin melalui REST API.
- Pengajuan keluar kos oleh User dengan alasan logis dan verifikasi/penonaktifan akun oleh Admin.

### 3.3 Di Luar Lingkup (Rencana Pengembangan Berikutnya)
- Integrasi metode pembayaran otomatis langsung di website (QRIS, *m-banking*, *virtual account*).
- Fitur *chatbot real-time* untuk menjawab pertanyaan pengguna secara langsung.
- Aplikasi *mobile native*, tanda tangan kontrak digital, dan dukungan banyak pemilik atau banyak cabang kos.

---

## 4. Pembagian Hak Akses Pengguna

| Kemampuan | Pengunjung (Guest) | User (Penghuni) | Admin (Pemilik) |
| :--- | :---: | :---: | :---: |
| Melihat layout, daftar, dan status kamar | ✓ | ✓ | ✓ |
| Melihat lokasi kos (link Google Maps) | ✓ | ✓ | ✓ |
| Menghubungi pemilik via WhatsApp | ✓ | ✓ | – |
| Registrasi dengan token (tanpa *username* & *email*) | ✓ | – | – |
| Login & logout | – | ✓ | ✓ |
| Melihat Dashboard User & Inbox | ✗ | ✓ | ✗ |
| Membuat keluhan dan memantau statusnya | ✗ | ✓ | ✗ |
| Melihat pengingat (H-7 & H-1), mengirim bukti bayar/perpanjangan, dan riwayat | ✗ | ✓ | ✗ |
| Mengajukan keluar kos (dengan alasan) | ✗ | ✓ | ✗ |
| Melihat Dashboard Admin & hitung mundur hari jatuh tempo | ✗ | ✗ | ✓ |
| Membuat & mengirim token registrasi (`KOS-XXXXXXXX`) | ✗ | ✗ | ✓ |
| Mengelola data dan status kamar (API) | ✗ | ✗ | ✓ |
| Mengelola keluhan, mengubah status, & merespon ke Inbox User | ✗ | ✗ | ✓ |
| Memverifikasi pembayaran & mengirim notifikasi ke Inbox User | ✗ | ✗ | ✓ |
| Memverifikasi pengajuan keluar kos & menonaktifkan akun User | ✗ | ✗ | ✓ |

**Prinsip Akses:** User hanya dapat membaca dan mengubah data miliknya sendiri. Akun Admin dibuat langsung melalui proses *seeding* (`seed.py`) dan tidak tersedia pada registrasi publik. Seluruh halaman serta endpoint Admin dan User dilindungi pemeriksaan sesi dan *role* di sisi server.

---

## 5. Daftar Fitur Fungsional

### 5.1 Pengunjung (Guest)

| ID | Fitur | Keterangan |
| :--- | :--- | :--- |
| F-PUB-01 | Layout & Status Kamar | Melihat tata letak kamar E-Kos beserta status (`kosong`/`terisi`) |
| F-PUB-02 | Link Google Maps | Membuka lokasi rumah kos langsung di Google Maps dari halaman awal |
| F-PUB-03 | Tautan WhatsApp | Menghubungi pemilik kos via WhatsApp untuk negosiasi & pembayaran awal |

### 5.2 User (Penghuni Kos)

| ID | Fitur | Keterangan |
| :--- | :--- | :--- |
| F-USR-01 | Registrasi Token | Mengisi token dari Admin, nama lengkap, nomor HP, password, dan kamar (tanpa *username* dan *email*) |
| F-USR-02 | Login & Logout | Masuk menggunakan **nomor HP + password** akun aktif |
| F-USR-03 | Dashboard User | Ringkasan kamar, sisa hari jatuh tempo, status pembayaran, dan keluhan aktif/selesai |
| F-USR-04 | Inbox | Menerima pesan balasan keluhan, notifikasi status pembayaran, pengingat H-7/H-1, dan status keluar kos |
| F-USR-05 | Mengirim Keluhan | Mengirim laporan kerusakan (maks. 3 foto, 3 MB per foto, JPG/JPEG/PNG/WEBP) dengan status `Belum Diperbaiki`, `Proses`, `Selesai` |
| F-USR-06 | Pengingat Pembayaran | Notifikasi otomatis **H-7** dan **H-1** sebelum tanggal jatuh tempo |
| F-USR-07 | Pembayaran / Perpanjangan | Mengunggah foto bukti bayar (tunai/non-tunai) dengan status `Diproses`, `Diterima`, `Ditolak` beserta riwayat |
| F-USR-08 | Keluar Kos | Mengajukan pemberhentian sewa disertai alasan untuk diverifikasi Admin, lalu logout |

### 5.3 Admin (Pemilik Kos)

| ID | Fitur | Keterangan |
| :--- | :--- | :--- |
| F-ADM-01 | Login & Logout | Autentikasi khusus pemilik kos menggunakan *username* dan *password* |
| F-ADM-02 | Dashboard Admin | Ringkasan kamar kosong/terisi, pembayaran perlu diverifikasi, keluhan aktif/selesai, dan hitung mundur hari jatuh tempo |
| F-ADM-03 | Buat & Kirim Token | Membuat token registrasi (`KOS-XXXXXXXX`) terikat 1 kamar setelah pembayaran awal diterima, lalu dikirim via WhatsApp |
| F-ADM-04 | Kelola Kamar (API) | Menambah, mengecek, memperbarui status (`kosong`/`terisi`), dan menghapus kamar kosong melalui REST API |
| F-ADM-05 | Menerima & Mengelola Keluhan | Melihat foto/detail keluhan, mengubah status penanganan berurutan, dan mengirim respon ke Inbox User |
| F-ADM-06 | Verifikasi Pembayaran | Memeriksa bukti bayar, mengubah status (`Diterima`/`Ditolak` disertai alasan jika ditolak), mengirim notifikasi ke Inbox, dan melihat hitung mundur hari jatuh tempo |
| F-ADM-07 | Penonaktifan Akun Keluar Kos | Memeriksa alasan keluar kos dari User, menonaktifkan akun (*soft delete*), dan otomatis mengubah status kamar menjadi `kosong` |

---

## 6. Alur Kerja Utama Sistem

### 6.1 Alur Penempatan Kamar & Registrasi Token
1. **Eksplorasi:** Pengunjung membuka halaman awal E-Kos untuk melihat layout kamar, status ketersediaan (`kosong`/`terisi`), dan link Google Maps.
2. **Negosiasi & Pembayaran Awal:** Pengunjung menghubungi pemilik kos melalui tombol WhatsApp, melakukan negosiasi, dan membayar biaya awal di luar sistem.
3. **Penerbitan Token:** Setelah pembayaran awal terkonfirmasi, Admin membuat token registrasi berformat `KOS-XXXXXXXX` (berlaku 1 kali pakai, masa berlaku default 7 hari, terikat pada 1 kamar) melalui panel Admin atau skrip CLI `generate_token.py`, lalu mengirimkannya via WhatsApp.
4. **Registrasi Mandiri:** Calon penghuni membuka halaman registrasi dan mengisi token, nama lengkap, nomor HP, password, dan kamar (tanpa *username* dan *email*).
5. **Validasi Sistem:** Sistem memeriksa dalam satu transaksi database bahwa token ada, belum kedaluwarsa, belum terpakai, nomor HP belum dipakai akun aktif lain, dan kamar masih `kosong`. Jika valid, akun User dibuat (*password* di-*hash*), token ditandai terpakai (`digunakan = TRUE` + `digunakan_pada = NOW()`), status kamar berubah menjadi `terisi`, serta `tanggal_mulai_huni` dan `tanggal_jatuh_tempo` pertama dicatat.
6. **Login:** Penghuni login menggunakan nomor HP dan password untuk masuk ke Dashboard User.

### 6.2 Alur Pembayaran & Perpanjangan Kos
1. Sistem menetapkan jatuh tempo bulanan berdasarkan tanggal mulai huni dan menampilkan hitung mundur sisa hari di UI Admin.
2. Pada **7 hari (H-7)** dan **1 hari (H-1)** sebelum jatuh tempo, sistem menampilkan pengingat kepada User dan mencatat notifikasi unik ke tabel `inbox`.
3. User melakukan pembayaran/perpanjangan (tunai atau non-tunai) di luar sistem lalu mengunggah foto bukti pembayaran. Status tercatat sebagai `diproses` (`Diproses`) dan masuk ke Inbox.
4. Admin memeriksa bukti pembayaran, lalu mengubah status menjadi `diterima` (`Diterima`) atau `ditolak` (`Ditolak`, wajib disertai `alasan_penolakan`).
5. Notifikasi hasil verifikasi dikirim ke Inbox User. Jika `diterima`, `tanggal_jatuh_tempo` diperpanjang 1 bulan berikutnya; jika `ditolak`, User dapat mengunggah ulang bukti bayar untuk periode yang sama.

### 6.3 Alur Pelaporan Keluhan hingga Selesai
1. User membuka form keluhan, mengisi uraian masalah, dan mengunggah foto bukti (maksimal 3 foto, 3 MB per foto, format JPG/JPEG/PNG/WEBP).
2. Sistem memvalidasi berkas di sisi server. Jika valid, keluhan tercatat dengan status awal `belum_diperbaiki` (`Belum Diperbaiki`) dan notifikasi masuk ke Inbox.
3. Admin memeriksa keluhan dan foto, mengubah status menjadi `proses` (`Proses`) saat perbaikan berjalan, lalu mengirim balasan ke Inbox User.
4. Setelah perbaikan tuntas, Admin mengubah status menjadi `selesai` (`Selesai`, mencatat `selesai_pada`) dan kembali mengirim pembaruan ke Inbox User.

### 6.4 Alur Keluar Kos (Berhenti Berlangganan)
1. Saat ingin berhenti menyewa, User membuka fitur Keluar Kos dan mengirim pengajuan disertai alasan yang logis (`status_akun` berubah menjadi `pengajuan_keluar`, kamar tetap terlindungi dari pendaftaran baru).
2. Admin menerima pengajuan, lalu memeriksa alasan, kewajiban pembayaran, dan kondisi fisik kamar.
3. Jika disetujui, Admin menonaktifkan akun User (*soft delete*: `status_akun = 'nonaktif'`) sehingga riwayat pembayaran, keluhan, dan Inbox tetap terjaga.
4. Sistem otomatis mengubah status kamar kembali menjadi `kosong` agar tampil lagi di halaman publik.
5. User mengakhiri sesi dengan menekan Logout.

---

## 7. Aturan Bisnis

| Kode | Aturan Bisnis |
| :--- | :--- |
| BR-01 | Akun User hanya dapat dibuat melalui halaman registrasi dengan token valid yang diterbitkan Admin setelah pembayaran awal. |
| BR-02 | Token hanya berlaku 1 kali pakai, terikat pada 1 kamar, memiliki batas waktu berlaku default 7 hari, dan berformat `KOS-XXXXXXXX` (tanpa ikatan *email*). |
| BR-03 | Kolom `username` dan `email` tidak digunakan pada formulir registrasi User maupun tabel `pengguna` dan `token_registrasi`. |
| BR-04 | Satu kamar hanya dapat ditempati oleh satu akun User dengan status `aktif` atau `pengajuan_keluar` pada waktu bersamaan. |
| BR-05 | Satu keluhan memuat maksimal 3 foto (JPG, JPEG, PNG, WEBP) dengan ukuran maksimal 3 MB per foto. |
| BR-06 | Pengingat pembayaran tampil otomatis pada **H-7** dan **H-1** sebelum jatuh tempo (dijaga agar tidak duplikat per periode). |
| BR-07 | Status keluhan berjalan berurutan: `belum_diperbaiki` → `proses` → `selesai`. |
| BR-08 | Status pembayaran berjalan: `diproses` → `diterima` / `ditolak` (penolakan wajib disertai `alasan_penolakan`). |
| BR-09 | Password wajib disimpan dalam bentuk *hash*, dan User hanya dapat mengakses data miliknya sendiri. |
| BR-10 | Penonaktifan akun User oleh Admin otomatis mengembalikan status kamar menjadi `kosong` tanpa menghapus riwayat transaksi. |

---

## 8. Skema Database & Keputusan Desain Final (`db_kost.sql`)

Empat keputusan desain sebelum implementasi ERD dan database telah dikunci sebagai berikut:
- **Identitas login User:** Nomor HP + password (nomor HP unik selama `status_akun` bernilai `aktif` atau `pengajuan_keluar`).
- **Strategi penghapusan akun keluar kos:** *Soft delete* (`status_akun = 'nonaktif'`) agar riwayat pembayaran, keluhan, dan Inbox tetap utuh.
- **Penyimpanan Inbox:** Menggunakan tabel `inbox` tersendiri agar riwayat balasan keluhan, verifikasi bayar, pengingat H-7/H-1, dan keluar kos tersimpan rapi.
- **Primary key tabel `keluhan` dan `inbox`:** Menggunakan `id SERIAL PRIMARY KEY` (bukan `token`) agar satu penghuni dapat mengirim banyak keluhan dan menerima banyak pesan.

| Tabel | Primary Key | Kolom & Constraint Penting |
| :--- | :--- | :--- |
| `admin` | `id` | `username` (UNIQUE), `password` (*hash*) |
| `kamar` | `id` | `nomor_kamar` (UNIQUE), `harga` (> 0), `status` (`kosong`/`terisi`), `fasilitas` |
| `token_registrasi` | `id` | `token` (UNIQUE, tanpa *email*), `kamar_id`, `admin_id`, `digunakan`, `berlaku_sampai` (default +7 hari), `digunakan_pada` (sinkron dengan `digunakan`) |
| `pengguna` | `id` | `nama_lengkap`, `no_hp` (unik untuk akun aktif/pengajuan keluar), `password` (*hash*), `kamar_id`, `token_id` (UNIQUE), `tanggal_mulai_huni`, `tanggal_jatuh_tempo`, `status_akun` (`aktif`/`pengajuan_keluar`/`nonaktif`), `alasan_keluar` |
| `keluhan` | `id` | `pengguna_id`, `admin_id`, `judul`, `kategori`, `isi_keluhan`, `status` (`belum_diperbaiki`/`proses`/`selesai`), `foto1`–`foto3`, `catatan_admin`, `selesai_pada` (wajib terisi saat `selesai`) |
| `pembayaran` | `id` | `pengguna_id`, `jumlah` (> 0), `metode_pembayaran` (`tunai`/`non-tunai`), `status` (`diproses`/`diterima`/`ditolak`), `bukti_pembayaran`, `periode_bulan`, `alasan_penolakan` (wajib saat `ditolak`), `diverifikasi_pada`, `admin_id`; indeks unik mencegah duplikasi periode saat `diproses`/`diterima` |
| `inbox` | `id` | `pengguna_id`, `kategori` (`keluhan`/`pembayaran`/`pengingat`/`keluar_kos`), `keluhan_id`/`pembayaran_id` (saling eksklusif), `pesan`, `kunci_pengingat` (unik per pengguna untuk cegah duplikasi H-7/H-1), `dibaca` |

---

## 9. Spesifikasi REST API (`/api/*`)

Aplikasi memakai arsitektur *hybrid* (template Jinja2 untuk kerangka halaman + endpoint JSON REST API di sisi Flask). Endpoint terproteksi menggunakan *session cookie* dan mengembalikan JSON `401`/`403` (bukan *redirect* HTML) saat otorisasi gagal.

**Format respons standar:**
```json
{
  "success": true,
  "message": "Pesan ringkas hasil proses.",
  "data": {}
}
```

### A. Publik & Autentikasi

| Metode & Endpoint | Akses | Request Body / Query | Respon | Fungsi |
| :--- | :--- | :--- | :--- | :--- |
| `GET /api/kamar` | Guest, User, Admin | Opsional: `?status=kosong\|terisi` | `200`, `400` | Daftar & status kamar untuk halaman publik/layout |
| `GET /api/kamar/<id>` | Guest, User, Admin | Path: `id` | `200`, `404` | Detail satu kamar |
| `POST /api/auth/register` | Guest | JSON: `token`, `nama_lengkap`, `no_hp`, `password`, `kamar_id` | `201`, `400`, `409` | Registrasi mandiri dengan token sekali pakai |
| `POST /api/auth/login` | Guest | JSON: `no_hp` (User) atau `username` (Admin), `password` | `200`, `401`, `403` | Login User/Admin |
| `POST /api/auth/logout` | User, Admin | – | `200`, `401` | Mengakhiri sesi |

### B. Admin (`role: admin`)

| Metode & Endpoint | Request Body / Query | Respon | Fungsi |
| :--- | :--- | :--- | :--- |
| `POST /api/kamar` | JSON: `nomor_kamar`, `harga`, `status`, `fasilitas` | `201`, `400`, `409` | Tambah data kamar (`F-ADM-04`) |
| `PUT` / `PATCH /api/kamar/<id>` | JSON: `nomor_kamar`, `harga`, `status`, `fasilitas` (`PATCH` parsial) | `200`, `400`, `404` | Perbarui data/status kamar (`F-ADM-04`) |
| `DELETE /api/kamar/<id>` | Path: `id` | `200`, `404`, `409` | Hapus kamar yang tidak berpenghuni (`F-ADM-04`) |
| `GET /api/admin/dashboard` | – | `200` | Ringkasan operasional & hitung mundur hari jatuh tempo |
| `GET /api/token` | Opsional: `?digunakan=false` | `200` | Daftar token registrasi |
| `POST /api/token` | JSON: `kamar_id` | `201`, `404`, `409` | Terbitkan token `KOS-XXXXXXXX` (`F-ADM-03`) |
| `GET /api/admin/keluhan` | Opsional: `?status=belum_diperbaiki\|proses\|selesai` | `200` | Daftar seluruh keluhan masuk |
| `PATCH /api/admin/keluhan/<id>` | JSON: `status` (`proses`/`selesai`), `catatan_admin` | `200`, `400`, `404` | Ubah status berurutan & kirim respon ke Inbox (`F-ADM-05`) |
| `GET /api/admin/pembayaran` | Opsional: `?status=diproses\|diterima\|ditolak` | `200` | Antrean verifikasi pembayaran |
| `PATCH /api/admin/pembayaran/<id>` | JSON: `status` (`diterima`/`ditolak`), `alasan_penolakan` (wajib saat `ditolak`) | `200`, `400`, `404` | Verifikasi bayar, perpanjang jatuh tempo, & kirim ke Inbox (`F-ADM-06`) |
| `GET /api/admin/keluar-kos` | – | `200` | Daftar akun dengan `status_akun = 'pengajuan_keluar'` |
| `PATCH /api/admin/keluar-kos/<pengguna_id>` | JSON: `aksi` (`setujui`/`tolak`), `pesan_inbox` | `200`, `404`, `409` | Setujui (*soft delete* + kamar jadi `kosong`) atau tolak keluar kos (`F-ADM-07`) |

### C. User (`role: user` — terisolasi per `pengguna_id`)

| Metode & Endpoint | Request Body / Query | Respon | Fungsi |
| :--- | :--- | :--- | :--- |
| `GET /api/user/dashboard` | – | `200` | Ringkasan kamar, sisa hari jatuh tempo, & pengingat H-7/H-1 |
| `GET /api/user/inbox` | Opsional: `?kategori=keluhan\|pembayaran\|pengingat\|keluar_kos` | `200` | Daftar pesan Inbox & jumlah belum dibaca (`F-USR-04`) |
| `PATCH /api/user/inbox/<id>/baca` | Path: `id` | `200`, `403`, `404` | Tandai pesan telah dibaca |
| `GET /api/user/keluhan` | – | `200` | Riwayat & status keluhan milik User sendiri |
| `POST /api/user/keluhan` | `multipart/form-data`: `judul`, `kategori`, `isi_keluhan`, `foto` (maks. 3 file, 3 MB/file) | `201`, `400` | Kirim keluhan baru (`F-USR-05`) |
| `GET /api/user/pembayaran` | – | `200` | Riwayat pembayaran & status verifikasi |
| `POST /api/user/pembayaran` | `multipart/form-data`: `jumlah`, `metode_pembayaran` (`tunai`/`non-tunai`), `periode_bulan`, `bukti_pembayaran` | `201`, `400`, `409` | Unggah bukti bayar/perpanjangan (`F-USR-07`) |
| `POST /api/user/keluar-kos` | JSON: `alasan_keluar` | `201`, `400`, `409` | Ajukan keluar kos (`F-USR-08`) |

**Kode Status HTTP:** `200 OK`, `201 Created`, `400 Bad Request`, `401 Unauthorized`, `403 Forbidden`, `404 Not Found`, `409 Conflict`.

---

## 10. Struktur Proyek

```text
Pemrograman-Web-Praktik-smstr-3/
├── app/
│   ├── static/          # Aset CSS, JavaScript, gambar, dan folder unggahan berkas
│   ├── templates/       # Template halaman HTML dengan Jinja2 (Bootstrap 5)
│   ├── __init__.py      # Inisialisasi aplikasi Flask dan konfigurasi
│   ├── decorators.py    # Decorator pemeriksaan sesi login dan role
│   ├── routes.py        # Rute halaman HTML, autentikasi, dan endpoint REST API
│   └── utils.py         # Helper hash password, token, validasi unggahan, & hitung H-7/H-1
├── .env.example         # Contoh variabel lingkungan untuk konfigurasi lokal
├── .gitignore           # Daftar berkas dan folder yang diabaikan Git
├── README.md            # Dokumentasi proyek, alur sistem, & kontrak REST API
├── config.py            # Pembacaan konfigurasi dari berkas .env
├── database.py          # Fungsi koneksi ke database PostgreSQL
├── db_kost.sql          # Skema tabel, constraint, indeks, dan relasi PostgreSQL
├── generate_token.py    # (Opsional/CLI) Skrip pembuat token KOS-XXXXXXXX di luar panel Admin
├── requirements.txt     # Daftar pustaka Python yang dibutuhkan
├── run.py               # Berkas utama untuk menjalankan server Flask
└── seed.py              # Skrip seeding awal akun Admin dan data kamar contoh
```

---

## 11. Cara Menjalankan di Lokal

1. **Pasang dependensi Python:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Atur konfigurasi environment:** Salin `.env.example` menjadi `.env`, lalu sesuaikan kredensial PostgreSQL dan `SECRET_KEY`.
3. **Buat skema database:** Buat database di PostgreSQL (misalnya via pgAdmin 4), lalu jalankan `db_kost.sql` (jika ada tabel versi lama tanpa struktur Revisi v2, hapus tabel lama terlebih dahulu).
4. **Isi data awal (seeding):**
   ```bash
   python seed.py
   ```
5. **Jalankan server Flask:**
   ```bash
   python run.py
   ```
