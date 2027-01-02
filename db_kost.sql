CREATE TABLE IF NOT EXISTS admin (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kamar (
    id SERIAL PRIMARY KEY,
    nomor_kamar VARCHAR(10) NOT NULL UNIQUE,
    harga INTEGER NOT NULL CHECK (harga > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'kosong'
        CHECK (status IN ('kosong', 'terisi')),
    fasilitas TEXT
);

CREATE TABLE IF NOT EXISTS token_registrasi (
    id SERIAL PRIMARY KEY,
    token VARCHAR(255) NOT NULL UNIQUE,
    kamar_id INTEGER NOT NULL,
    admin_id INTEGER NOT NULL,
    digunakan BOOLEAN NOT NULL DEFAULT FALSE,
    dibuat_pada TIMESTAMP NOT NULL DEFAULT NOW(),
    berlaku_sampai TIMESTAMP NOT NULL DEFAULT (NOW() + INTERVAL '7 days'),
    digunakan_pada TIMESTAMP,

    CHECK (berlaku_sampai > dibuat_pada),
    CHECK (
        (digunakan = FALSE AND digunakan_pada IS NULL)
        OR (digunakan = TRUE AND digunakan_pada IS NOT NULL)
    ),

    FOREIGN KEY (kamar_id)
        REFERENCES kamar(id)
        ON DELETE RESTRICT,

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS pengguna (
    id SERIAL PRIMARY KEY,
    nama_lengkap VARCHAR(100) NOT NULL,
    no_hp VARCHAR(20) NOT NULL,
    password TEXT NOT NULL,
    kamar_id INTEGER NOT NULL,
    token_id INTEGER NOT NULL UNIQUE,
    tanggal_mulai_huni DATE NOT NULL,
    tanggal_jatuh_tempo DATE NOT NULL,
    status_akun VARCHAR(20) NOT NULL DEFAULT 'aktif'
        CHECK (status_akun IN ('aktif', 'pengajuan_keluar', 'nonaktif')),
    alasan_keluar TEXT,
    dibuat_pada TIMESTAMP NOT NULL DEFAULT NOW(),

    CHECK (tanggal_jatuh_tempo >= tanggal_mulai_huni),
    CHECK (status_akun <> 'pengajuan_keluar' OR NULLIF(TRIM(alasan_keluar), '') IS NOT NULL),

    FOREIGN KEY (kamar_id)
        REFERENCES kamar(id)
        ON DELETE RESTRICT,

    FOREIGN KEY (token_id)
        REFERENCES token_registrasi(id)
        ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS keluhan (
    id SERIAL PRIMARY KEY,
    pengguna_id INTEGER NOT NULL,
    admin_id INTEGER,
    judul VARCHAR(100),
    kategori VARCHAR(50),
    isi_keluhan TEXT NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'belum_diperbaiki'
        CHECK (status IN ('belum_diperbaiki', 'proses', 'selesai')),
    foto1 VARCHAR(255), -- ubah ke NOT NULL jika foto wajib minimal 1
    foto2 VARCHAR(255),
    foto3 VARCHAR(255),
    catatan_admin TEXT,
    dibuat_pada TIMESTAMP NOT NULL DEFAULT NOW(),
    selesai_pada TIMESTAMP,

    CHECK (
        (status <> 'selesai' AND selesai_pada IS NULL)
        OR (status = 'selesai' AND selesai_pada IS NOT NULL)
    ),
    CHECK (
        (foto2 IS NULL OR foto1 IS NOT NULL)
        AND (foto3 IS NULL OR foto2 IS NOT NULL)
    ),

    FOREIGN KEY (pengguna_id)
        REFERENCES pengguna(id)
        ON DELETE CASCADE,

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS pembayaran (
    id SERIAL PRIMARY KEY,
    pengguna_id INTEGER NOT NULL,
    jumlah INTEGER NOT NULL CHECK (jumlah > 0),
    tanggal_pembayaran TIMESTAMP NOT NULL DEFAULT NOW(),
    metode_pembayaran VARCHAR(50) NOT NULL
        CHECK (metode_pembayaran IN ('tunai', 'non-tunai')),
    status VARCHAR(50) NOT NULL DEFAULT 'diproses'
        CHECK (status IN ('diproses', 'diterima', 'ditolak')),
    bukti_pembayaran VARCHAR(255) NOT NULL, -- hapus NOT NULL & aktifkan CHECK di bawah jika tunai boleh tanpa foto
    periode_bulan DATE NOT NULL,
    alasan_penolakan TEXT,
    diverifikasi_pada TIMESTAMP,
    admin_id INTEGER,

    CHECK (EXTRACT(DAY FROM periode_bulan) = 1),
    CHECK (
        (status = 'diproses' AND diverifikasi_pada IS NULL)
        OR (status IN ('diterima', 'ditolak') AND diverifikasi_pada IS NOT NULL)
    ),
    CHECK (status <> 'ditolak' OR NULLIF(TRIM(alasan_penolakan), '') IS NOT NULL),
    CHECK (status = 'ditolak' OR alasan_penolakan IS NULL),

    FOREIGN KEY (pengguna_id)
        REFERENCES pengguna(id)
        ON DELETE CASCADE,

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS inbox (
    id SERIAL PRIMARY KEY,
    pengguna_id INTEGER NOT NULL,
    kategori VARCHAR(30) NOT NULL
        CHECK (kategori IN ('keluhan', 'pembayaran', 'pengingat', 'keluar_kos')),
    keluhan_id INTEGER,
    pembayaran_id INTEGER,
    pesan TEXT NOT NULL,
    kunci_pengingat VARCHAR(50),
    dibaca BOOLEAN NOT NULL DEFAULT FALSE,
    dibuat_pada TIMESTAMP NOT NULL DEFAULT NOW(),

    CHECK (
        (kategori = 'keluhan' AND pembayaran_id IS NULL AND kunci_pengingat IS NULL)
        OR (kategori = 'pembayaran' AND keluhan_id IS NULL AND kunci_pengingat IS NULL)
        OR (kategori = 'pengingat' AND keluhan_id IS NULL AND pembayaran_id IS NULL AND kunci_pengingat IS NOT NULL)
        OR (kategori = 'keluar_kos' AND keluhan_id IS NULL AND pembayaran_id IS NULL AND kunci_pengingat IS NULL)
    ),

    FOREIGN KEY (pengguna_id)
        REFERENCES pengguna(id)
        ON DELETE CASCADE,

    FOREIGN KEY (keluhan_id)
        REFERENCES keluhan(id)
        ON DELETE SET NULL,

    FOREIGN KEY (pembayaran_id)
        REFERENCES pembayaran(id)
        ON DELETE SET NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS pengguna_kamar_aktif
ON pengguna(kamar_id)
WHERE status_akun IN ('aktif', 'pengajuan_keluar');

CREATE UNIQUE INDEX IF NOT EXISTS pengguna_no_hp_aktif
ON pengguna(no_hp)
WHERE status_akun IN ('aktif', 'pengajuan_keluar');

CREATE UNIQUE INDEX IF NOT EXISTS idx_inbox_pengingat_unik
ON inbox(pengguna_id, kunci_pengingat)
WHERE kunci_pengingat IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_pembayaran_periode_aktif
ON pembayaran(pengguna_id, periode_bulan)
WHERE status IN ('diproses', 'diterima');

CREATE INDEX IF NOT EXISTS idx_keluhan_pengguna
ON keluhan(pengguna_id);

CREATE INDEX IF NOT EXISTS idx_pembayaran_pengguna
ON pembayaran(pengguna_id);

CREATE INDEX IF NOT EXISTS idx_inbox_pengguna
ON inbox(pengguna_id);