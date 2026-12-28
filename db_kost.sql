
CREATE TABLE IF NOT EXISTS admin (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS kamar (
    id SERIAL PRIMARY KEY,
    nomor_kamar VARCHAR(10) NOT NULL UNIQUE,
    harga INTEGER NOT NULL CHECK (harga > 0),
    status VARCHAR(20) DEFAULT 'kosong'
        CHECK (status IN ('kosong', 'terisi')),
    fasilitas TEXT
);


CREATE TABLE IF NOT EXISTS pengguna (
    id SERIAL PRIMARY KEY,
    nama_lengkap VARCHAR(100) NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    no_hp VARCHAR(20) NOT NULL,
    password TEXT NOT NULL,
    kamar_id INTEGER NOT NULL,
    tanggal_mulai_huni DATE NOT NULL,
    tanggal_jatuh_tempo DATE NOT NULL,
    status_akun VARCHAR(20) DEFAULT 'aktif'
        CHECK (status_akun IN ('aktif', 'pengajuan_keluar', 'nonaktif')),
    alasan_keluar TEXT,
    dibuat_pada TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (kamar_id)
        REFERENCES kamar(id)
        ON DELETE RESTRICT
);


CREATE TABLE IF NOT EXISTS token_registrasi (
    id SERIAL PRIMARY KEY,
    token VARCHAR(255) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL,
    kamar_id INTEGER NOT NULL,
    admin_id INTEGER NOT NULL,
    digunakan BOOLEAN DEFAULT FALSE,
    dibuat_pada TIMESTAMP DEFAULT NOW(),
    berlaku_sampai TIMESTAMP NOT NULL,
    digunakan_pada TIMESTAMP,

    FOREIGN KEY (kamar_id)
        REFERENCES kamar(id),

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
);


CREATE TABLE IF NOT EXISTS keluhan (
    token VARCHAR(255) PRIMARY KEY,
    isi_keluhan VARCHAR(255) NOT NULL,
    status VARCHAR(50) DEFAULT 'belum_diperbaiki'
        CHECK (status IN ('belum_diperbaiki', 'proses', 'selesai')),
    foto1 VARCHAR(255) NOT NULL,
    foto2 VARCHAR(255),
    foto3 VARCHAR(255),
    pengguna_id INTEGER NOT NULL,
    judul VARCHAR(100),
    kategori VARCHAR(50),
    catatan_admin TEXT,
    admin_id INTEGER,
    dibuat_pada TIMESTAMP DEFAULT NOW(),
    selesai_pada TIMESTAMP,

    FOREIGN KEY (token)
        REFERENCES token_registrasi(token),

    FOREIGN KEY (pengguna_id)
        REFERENCES pengguna(id)
        ON DELETE CASCADE,

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
);



DO $$
DECLARE
    jumlah_data INTEGER;
BEGIN

    IF NOT EXISTS (
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public'
        AND table_name = 'keluhan'
        AND column_name = 'token'
    ) THEN

        SELECT COUNT(*) INTO jumlah_data
        FROM keluhan;

        IF jumlah_data > 0 THEN
            RAISE EXCEPTION
            'Tabel keluhan memiliki % data. Migrasi dibatalkan agar data tidak hilang. Isi token untuk data lama terlebih dahulu.',
            jumlah_data;
        END IF;

        ALTER TABLE keluhan
        ADD COLUMN token VARCHAR(255);

        ALTER TABLE keluhan
        DROP CONSTRAINT IF EXISTS keluhan_pkey;

        ALTER TABLE keluhan
        DROP COLUMN IF EXISTS id;

        ALTER TABLE keluhan
        ALTER COLUMN token SET NOT NULL;

        ALTER TABLE keluhan
        ADD CONSTRAINT keluhan_pkey
        PRIMARY KEY (token);

        ALTER TABLE keluhan
        ADD CONSTRAINT fk_keluhan_token
        FOREIGN KEY (token)
        REFERENCES token_registrasi(token);

    END IF;

END $$;


CREATE TABLE IF NOT EXISTS pembayaran (
    id SERIAL PRIMARY KEY,
    pengguna_id INTEGER NOT NULL,
    jumlah INTEGER NOT NULL CHECK (jumlah > 0),
    tanggal_pembayaran TIMESTAMP DEFAULT NOW(),
    metode_pembayaran VARCHAR(50) NOT NULL,
    status VARCHAR(50) DEFAULT 'menunggu_verifikasi'
        CHECK (status IN ('menunggu_verifikasi', 'lunas', 'ditolak', 'terlambat')),
    bukti_pembayaran VARCHAR(255),
    periode_bulan DATE,
    alasan_penolakan TEXT,
    admin_id INTEGER,

    FOREIGN KEY (pengguna_id)
        REFERENCES pengguna(id)
        ON DELETE CASCADE,

    FOREIGN KEY (admin_id)
        REFERENCES admin(id)
);


CREATE TABLE IF NOT EXISTS inbox (
    token VARCHAR(255) PRIMARY KEY,
    pesan TEXT NOT NULL,
    dibaca BOOLEAN DEFAULT FALSE,
    dibuat_pada TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (token)
        REFERENCES keluhan(token)
        ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS pengguna_kamar_aktif
ON pengguna(kamar_id)
WHERE status_akun = 'aktif';


CREATE INDEX IF NOT EXISTS idx_keluhan_pengguna
ON keluhan(pengguna_id);


CREATE INDEX IF NOT EXISTS idx_pembayaran_pengguna
ON pembayaran(pengguna_id);


CREATE INDEX IF NOT EXISTS idx_token_email
ON token_registrasi(email);

DROP TABLE IF EXISTS pemilik_ost;


SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'public'
AND table_type = 'BASE TABLE'
ORDER BY table_name;
