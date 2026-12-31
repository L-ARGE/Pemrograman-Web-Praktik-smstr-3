import os
from app.utils import hash_password
from database import get_db_connection  # sesuaikan nama fungsi di database.py

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def seed_database() -> None:
    admin_username = os.getenv("SEED_ADMIN_USERNAME", "admin")
    admin_password = os.getenv("SEED_ADMIN_PASSWORD", "12345678")  # ganti lewat .env

    kamar_awal = [
        ("A-01", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("A-02", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("A-03", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("A-04", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("B-01", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("B-02", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("B-03", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
        ("B-04", 800000, "kosong", "Kasur, lemari, meja belajar, kipas angin, kamar mandi dalam"),
    ]

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # 1. Seed Admin (tidak lewat registrasi publik)
            cur.execute(
                """
                INSERT INTO admin (username, password)
                VALUES (%s, %s)
                ON CONFLICT (username) DO NOTHING
                """,
                (admin_username, hash_password(admin_password)),
            )

            # 2. Seed Kamar contoh
            for nomor_kamar, harga, status, fasilitas in kamar_awal:
                cur.execute(
                    """
                    INSERT INTO kamar (nomor_kamar, harga, status, fasilitas)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (nomor_kamar) DO NOTHING
                    """,
                    (nomor_kamar, harga, status, fasilitas),
                )

        conn.commit()
        print(f"Seeding selesai. Admin default: '{admin_username}' | Kamar dicek: {len(kamar_awal)}.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    seed_database()