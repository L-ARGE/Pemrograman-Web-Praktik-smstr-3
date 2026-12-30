import sys
from app.utils import generate_token_code
from database import get_db_connection  # sesuaikan nama fungsi di database.py


def buat_token_kamar(nomor_kamar: str, admin_username: str = "admin") -> None:
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM admin WHERE username = %s", (admin_username,))
            row_admin = cur.fetchone()
            if not row_admin:
                print(f"Admin '{admin_username}' tidak ditemukan. Jalankan seed.py terlebih dahulu.")
                return
            admin_id = row_admin[0] if isinstance(row_admin, tuple) else row_admin["id"]

            cur.execute("SELECT id, status FROM kamar WHERE nomor_kamar = %s", (nomor_kamar,))
            row_kamar = cur.fetchone()
            if not row_kamar:
                print(f"Kamar '{nomor_kamar}' tidak ditemukan.")
                return
            kamar_id = row_kamar[0] if isinstance(row_kamar, tuple) else row_kamar["id"]
            status_kamar = row_kamar[1] if isinstance(row_kamar, tuple) else row_kamar["status"]

            if status_kamar != "kosong":
                print(f"Kamar '{nomor_kamar}' saat ini berstatus '{status_kamar}'. Token dibatalkan.")
                return

            token = generate_token_code()
            cur.execute(
                """
                INSERT INTO token_registrasi (token, kamar_id, admin_id)
                VALUES (%s, %s, %s)
                RETURNING token, berlaku_sampai
                """,
                (token, kamar_id, admin_id),
            )
            hasil = cur.fetchone()
            kode = hasil[0] if isinstance(hasil, tuple) else hasil["token"]
            berlaku = hasil[1] if isinstance(hasil, tuple) else hasil["berlaku_sampai"]

        conn.commit()
        print(f"Token berhasil dibuat untuk kamar {nomor_kamar}: {kode}")
        print(f"Berlaku sampai: {berlaku}")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Penggunaan: python generate_token.py <nomor_kamar> [admin_username]")
        print("Contoh    : python generate_token.py A-01")
        sys.exit(1)

    adm = sys.argv[2] if len(sys.argv) >= 3 else "admin"
    buat_token_kamar(sys.argv[1], adm)