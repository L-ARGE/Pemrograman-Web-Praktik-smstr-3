import os
from datetime import date, datetime
from flask import (
    render_template, request, redirect,
    url_for, session, flash, jsonify
)
from psycopg.rows import dict_row
from app import app
from app.decorators import (
    login_required,
    admin_required,
    user_required,
    api_login_required,
    api_admin_required,
    api_user_required,
)
from app.utils import (
    cek_pengingat_jatuh_tempo,
    generate_token_code,
    hapus_file_upload,
    hapus_gambar_upload,
    hash_password,
    hitung_sisa_hari,
    normalisasi_periode_bulan,
    simpan_gambar_upload,
    simpan_gambar_valid,
    tambah_satu_bulan,
    verify_password,
)
from database import get_db_connection

TRANSISI_STATUS_KELUHAN = {
    "belum_diperbaiki": {"belum_diperbaiki", "proses"},
    "proses": {"proses", "selesai"},
    "selesai": {"selesai"},
}

LABEL_STATUS_KELUHAN = {
    "belum_diperbaiki": "Belum Diperbaiki",
    "proses": "Proses",
    "selesai": "Selesai",
}

NAMA_BULAN_ID = (
    "",
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)

METODE_PEMBAYARAN_VALID = {"tunai", "non-tunai"}
STATUS_PEMBAYARAN_VALID = {"diproses", "diterima", "ditolak"}
STATUS_AKUN_VALID = {"aktif", "pengajuan_keluar", "nonaktif"}
KATEGORI_INBOX_VALID = {"keluhan", "pembayaran", "pengingat", "keluar_kos"}
MAX_DURASI_TOKEN_JAM = 8760  # 1 tahun


@app.context_processor
def inject_global_config():
    return {
        "nomor_wa": app.config.get("NOMOR_WA_ADMIN", "6281234567890"),
        "link_maps": app.config.get("LINK_MAPS", "https://maps.google.com"),
    }


@app.errorhandler(413)
def file_terlalu_besar(_err):
    pesan = "Ukuran unggahan melebihi batas server (maksimal 3 MB per foto)."
    if request.path.startswith("/api/"):
        return api_error(pesan, 400)
    flash(pesan, "danger")
    return redirect(request.referrer or url_for("dashboard"))


# ---------------------------------------------------------
# HELPER UMUM
# ---------------------------------------------------------
def api_ok(data=None, message="Berhasil.", status_code=200):
    return jsonify({
        "success": True,
        "message": message,
        "data": serialisasi_json(data),
    }), status_code


def api_error(message="Permintaan gagal.", status_code=400, errors=None):
    return jsonify({
        "success": False,
        "message": message,
        "errors": errors,
    }), status_code


def get_json_object(required: bool = False) -> tuple[dict | None, str | None]:
    """Mengambil body JSON dan memastikan tipenya object."""
    raw = request.get_json(silent=True)
    if raw is None:
        if required:
            return None, "Data JSON tidak ditemukan atau tidak valid."
        return {}, None
    if not isinstance(raw, dict):
        return None, "Body JSON harus berupa object."
    return raw, None


def serialisasi_json(obj):
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    if isinstance(obj, list):
        return [serialisasi_json(item) for item in obj]
    if isinstance(obj, dict):
        return {k: serialisasi_json(v) for k, v in obj.items()}
    return obj


def is_valid_int(value) -> bool:
    """Menolak bool karena bool merupakan turunan int di Python."""
    return isinstance(value, int) and not isinstance(value, bool)


def format_bulan_id(tgl: date) -> str:
    return f"{NAMA_BULAN_ID[tgl.month]} {tgl.year}"


def parse_periode_bulan(raw: str) -> date:
    """Menerima format YYYY-MM atau YYYY-MM-DD dan mengunci ke tanggal 1."""
    nilai = (raw or "").strip()
    if len(nilai) == 7:
        tgl = datetime.strptime(nilai + "-01", "%Y-%m-%d").date()
    else:
        tgl = datetime.strptime(nilai, "%Y-%m-%d").date()
    return normalisasi_periode_bulan(tgl)


def hitung_pengingat(tanggal_jatuh_tempo: date | None) -> dict | None:
    """Membungkus helper utils.py agar ambang H-7/H-1/Terlambat konsisten."""
    if not tanggal_jatuh_tempo:
        return None
    label, kunci = cek_pengingat_jatuh_tempo(tanggal_jatuh_tempo)
    if not label or not kunci:
        return None

    sisa = hitung_sisa_hari(tanggal_jatuh_tempo)
    tgl_teks = tanggal_jatuh_tempo.strftime("%d-%m-%Y")

    if label == "Terlambat":
        return {
            "label": label,
            "sisa_hari": sisa,
            "level": "danger",
            "kunci": kunci,
            "pesan": (
                f"Pembayaran sewa melewati jatuh tempo ({tgl_teks}) "
                f"selama {abs(sisa)} hari. Segera lakukan perpanjangan dan unggah bukti bayar."
            ),
        }
    if label == "H-1":
        return {
            "label": label,
            "sisa_hari": sisa,
            "level": "danger",
            "kunci": kunci,
            "pesan": (
                f"Pengingat H-1: jatuh tempo pembayaran sewa Anda pada "
                f"{tgl_teks} ({'hari ini' if sisa == 0 else 'besok'})."
            ),
        }
    return {
        "label": label,
        "sisa_hari": sisa,
        "level": "warning",
        "kunci": kunci,
        "pesan": f"Pengingat H-7: jatuh tempo pembayaran sewa Anda tersisa {sisa} hari ({tgl_teks}).",
    }


def sinkronkan_pengingat_inbox(cur, pengguna_id: int, tanggal_jatuh_tempo: date | None):
    """Mencatat pengingat H-7 / H-1 / Terlambat ke Inbox tanpa duplikasi per periode."""
    pengingat = hitung_pengingat(tanggal_jatuh_tempo)
    if pengingat:
        cur.execute(
            """
            INSERT INTO inbox (pengguna_id, kategori, pesan, kunci_pengingat)
            VALUES (%s, 'pengingat', %s, %s)
            ON CONFLICT (pengguna_id, kunci_pengingat)
            WHERE kunci_pengingat IS NOT NULL
            DO NOTHING
            """,
            (pengguna_id, pengingat["pesan"], pengingat["kunci"]),
        )
    return pengingat


def tambah_inbox(cur, pengguna_id: int, kategori: str, pesan: str,
                 keluhan_id: int | None = None, pembayaran_id: int | None = None):
    cur.execute(
        """
        INSERT INTO inbox (pengguna_id, kategori, keluhan_id, pembayaran_id, pesan)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (pengguna_id, kategori, keluhan_id, pembayaran_id, pesan),
    )


def proses_autentikasi(identitas: str, password: str):
    """
    Mengecek akun Admin (berdasarkan username) terlebih dahulu,
    lalu akun User (berdasarkan no_hp, memprioritaskan akun aktif/pengajuan_keluar).
    """
    with get_db_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT id, username, password FROM admin WHERE username = %s",
                (identitas,),
            )
            admin = cur.fetchone()
            if admin and verify_password(password, admin["password"]):
                return "admin", admin, None, 200

            cur.execute(
                """
                SELECT id, nama_lengkap, no_hp, password, status_akun
                FROM pengguna
                WHERE no_hp = %s
                ORDER BY
                    CASE WHEN status_akun IN ('aktif', 'pengajuan_keluar') THEN 0 ELSE 1 END,
                    id DESC
                LIMIT 1
                """,
                (identitas,),
            )
            user = cur.fetchone()

    if not user or not verify_password(password, user["password"]):
        return None, None, "Nomor HP/username atau password salah.", 401

    if user["status_akun"] == "nonaktif":
        return None, None, "Akun penghuni Anda sudah dinonaktifkan.", 403

    return "user", user, None, 200


def simpan_session_login(role: str, akun: dict):
    session.clear()
    session["user_id"] = akun["id"]
    session["role"] = role
    if role == "admin":
        session["nama_lengkap"] = akun["username"]
        session["username"] = akun["username"]
    else:
        session["nama_lengkap"] = akun["nama_lengkap"]
        session["no_hp"] = akun["no_hp"]


def proses_registrasi_token(token_raw, nama_lengkap, no_hp, password, kamar_id_opsional=None):
    """Transaksi atomik registrasi mandiri memakai token sekali pakai (tanpa username/email)."""
    kode_token = str(token_raw or "").strip().upper()
    nama = str(nama_lengkap or "").strip()
    hp = str(no_hp or "").strip()
    pwd = password if isinstance(password, str) else ""

    if not kode_token or not nama or not hp or not pwd:
        return None, "Token, nama lengkap, nomor HP, dan password wajib diisi.", 400
    if len(kode_token) > 255:
        return None, "Kode token registrasi terlalu panjang.", 400
    if len(nama) > 100:
        return None, "Nama lengkap maksimal 100 karakter.", 400
    if len(hp) > 20:
        return None, "Nomor HP maksimal 20 karakter.", 400
    if len(pwd) < 8:
        return None, "Password minimal 8 karakter.", 400

    kamar_id_input = None
    if kamar_id_opsional is not None and str(kamar_id_opsional).strip() != "":
        if isinstance(kamar_id_opsional, bool) or not str(kamar_id_opsional).strip().isdigit():
            return None, "Pilihan kamar tidak valid.", 400
        kamar_id_input = int(str(kamar_id_opsional).strip())

    with get_db_connection() as connection:
        with connection.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, token, kamar_id, digunakan,
                       (berlaku_sampai < NOW()::timestamp) AS kedaluwarsa
                FROM token_registrasi
                WHERE token = %s
                FOR UPDATE
                """,
                (kode_token,),
            )
            token_data = cur.fetchone()

            if not token_data:
                return None, "Kode token registrasi tidak ditemukan.", 400
            if token_data["digunakan"]:
                return None, "Kode token registrasi sudah pernah digunakan.", 409
            if token_data["kedaluwarsa"]:
                return None, "Kode token registrasi sudah kedaluwarsa.", 400
            if kamar_id_input is not None and kamar_id_input != token_data["kamar_id"]:
                return None, "Kamar yang dipilih tidak sesuai dengan kamar pada token.", 400

            cur.execute(
                """
                SELECT id, nomor_kamar, status
                FROM kamar
                WHERE id = %s
                FOR UPDATE
                """,
                (token_data["kamar_id"],),
            )
            kamar_data = cur.fetchone()
            if not kamar_data or kamar_data["status"] != "kosong":
                return None, "Kamar yang terhubung dengan token ini sudah terisi.", 409

            cur.execute(
                """
                SELECT id FROM pengguna
                WHERE no_hp = %s AND status_akun IN ('aktif', 'pengajuan_keluar')
                """,
                (hp,),
            )
            if cur.fetchone():
                return None, "Nomor HP sudah terdaftar pada akun penghuni aktif.", 409

            tanggal_mulai = date.today()
            tanggal_jatuh_tempo = tambah_satu_bulan(tanggal_mulai)

            cur.execute(
                """
                INSERT INTO pengguna (
                    nama_lengkap, no_hp, password, kamar_id, token_id,
                    tanggal_mulai_huni, tanggal_jatuh_tempo
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id, nama_lengkap, no_hp, kamar_id,
                          tanggal_mulai_huni, tanggal_jatuh_tempo, status_akun
                """,
                (
                    nama,
                    hp,
                    hash_password(pwd),
                    token_data["kamar_id"],
                    token_data["id"],
                    tanggal_mulai,
                    tanggal_jatuh_tempo,
                ),
            )
            user_baru = cur.fetchone()

            cur.execute(
                """
                UPDATE token_registrasi
                SET digunakan = TRUE, digunakan_pada = NOW()
                WHERE id = %s
                """,
                (token_data["id"],),
            )
            cur.execute(
                "UPDATE kamar SET status = 'terisi' WHERE id = %s",
                (token_data["kamar_id"],),
            )
            user_baru["nomor_kamar"] = kamar_data["nomor_kamar"]
            return user_baru, "Registrasi penghuni berhasil.", 201


def buat_token_kamar(cur, kamar_id: int, admin_id: int, durasi_jam: int = 168):
    cur.execute(
        "SELECT id, nomor_kamar, status FROM kamar WHERE id = %s FOR UPDATE",
        (kamar_id,),
    )
    kamar = cur.fetchone()
    if not kamar:
        return None, "Kamar tidak ditemukan.", 404
    if kamar["status"] != "kosong":
        return None, f"Kamar {kamar['nomor_kamar']} sudah terisi.", 409

    cur.execute(
        """
        SELECT id FROM token_registrasi
        WHERE kamar_id = %s AND digunakan = FALSE AND berlaku_sampai > NOW()::timestamp
        """,
        (kamar_id,),
    )
    if cur.fetchone():
        return None, f"Kamar {kamar['nomor_kamar']} masih memiliki token aktif yang belum digunakan.", 409

    jam = min(max(1, int(durasi_jam)), MAX_DURASI_TOKEN_JAM)
    kode_token = generate_token_code()

    cur.execute(
        """
        INSERT INTO token_registrasi (token, kamar_id, admin_id, digunakan, berlaku_sampai)
        VALUES (%s, %s, %s, FALSE, (NOW() + make_interval(hours => %s))::timestamp)
        RETURNING id, token, kamar_id, digunakan, dibuat_pada, berlaku_sampai
        """,
        (kode_token, kamar["id"], admin_id, jam),
    )
    hasil = cur.fetchone()
    hasil["nomor_kamar"] = kamar["nomor_kamar"]
    return hasil, "Token registrasi berhasil dibuat.", 201


def proses_pembayaran_tunai(cur, pengguna_id: int, tanggal_periode: date, nama_bukti: str, admin_id: int):
    cur.execute(
        """
        SELECT pg.id, km.harga::int AS harga
        FROM pengguna pg
        JOIN kamar km ON pg.kamar_id = km.id
        WHERE pg.id = %s AND pg.status_akun != 'nonaktif'
        FOR UPDATE OF pg
        """,
        (pengguna_id,),
    )
    penghuni = cur.fetchone()
    if not penghuni:
        return None, "Data penghuni aktif tidak ditemukan.", 404

    cur.execute(
        """
        SELECT id, status FROM pembayaran
        WHERE pengguna_id = %s
          AND periode_bulan = %s
          AND status IN ('diproses', 'diterima')
        """,
        (pengguna_id, tanggal_periode),
    )
    pembayaran_ada = cur.fetchone()
    if pembayaran_ada:
        if pembayaran_ada["status"] == "diterima":
            return None, "Pembayaran untuk periode tersebut sudah diterima.", 409
        return (
            None,
            "Ada bukti bayar untuk periode tersebut yang sedang diproses. Verifikasi terlebih dahulu.",
            409,
        )

    cur.execute(
        """
        INSERT INTO pembayaran (
            pengguna_id, jumlah, metode_pembayaran, status,
            bukti_pembayaran, periode_bulan, diverifikasi_pada, admin_id
        )
        VALUES (%s, %s, 'tunai', 'diterima', %s, %s, NOW(), %s)
        RETURNING id, pengguna_id, jumlah::int AS jumlah, metode_pembayaran,
                  status, bukti_pembayaran, periode_bulan, diverifikasi_pada
        """,
        (pengguna_id, penghuni["harga"], nama_bukti, tanggal_periode, admin_id),
    )
    hasil = cur.fetchone()

    cur.execute(
        """
        UPDATE pengguna
        SET tanggal_jatuh_tempo = (tanggal_jatuh_tempo + INTERVAL '1 month')::date
        WHERE id = %s
        RETURNING tanggal_jatuh_tempo
        """,
        (pengguna_id,),
    )
    jt_baru = cur.fetchone()["tanggal_jatuh_tempo"]
    hasil["tanggal_jatuh_tempo_baru"] = jt_baru

    tambah_inbox(
        cur,
        pengguna_id,
        "pembayaran",
        (
            f"Pembayaran tunai periode {format_bulan_id(tanggal_periode)} telah dicatat dan Diterima. "
            f"Jatuh tempo hingga {jt_baru.strftime('%d-%m-%Y')}."
        ),
        pembayaran_id=hasil["id"],
    )
    return hasil, "Pembayaran tunai berhasil dicatat dan jatuh tempo diperpanjang 1 bulan.", 201


# ---------------------------------------------------------
# RUTE HALAMAN HTML (SSR JINJA2)
# ---------------------------------------------------------
@app.route("/")
def index():
    daftar_kamar = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, nomor_kamar, harga::int AS harga, fasilitas, status
                    FROM kamar
                    ORDER BY nomor_kamar ASC
                    """
                )
                daftar_kamar = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat daftar kamar publik")
        flash("Gagal memuat ketersediaan kamar.", "danger")

    return render_template("beranda.html", daftar_kamar=daftar_kamar)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identitas = (
            request.form.get("no_hp")
            or request.form.get("username")
            or ""
        ).strip()
        password = request.form.get("password", "")

        if not identitas or not password:
            flash("Nomor HP/username dan password wajib diisi.", "danger")
            return render_template("login.html")

        try:
            role, akun, err, _code = proses_autentikasi(identitas, password)
            if err:
                flash(err, "danger")
                return render_template("login.html")

            simpan_session_login(role, akun)
            return redirect(url_for("dashboard"))
        except Exception:
            app.logger.exception("Kesalahan saat login")
            flash("Koneksi database gagal.", "danger")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    form = {}
    daftar_kamar_kosong = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, nomor_kamar, harga::int AS harga
                    FROM kamar
                    WHERE status = 'kosong'
                    ORDER BY nomor_kamar ASC
                    """
                )
                daftar_kamar_kosong = cur.fetchall()
    except Exception:
        app.logger.exception("Gagal memuat pilihan kamar kosong di registrasi")

    if request.method == "POST":
        form = {
            "token": request.form.get("token", "").strip().upper(),
            "nama_lengkap": request.form.get("nama_lengkap", "").strip(),
            "no_hp": request.form.get("no_hp", "").strip(),
            "kamar_id": request.form.get("kamar_id", "").strip(),
        }
        password = request.form.get("password", "")
        konfirmasi = request.form.get("konfirmasi_password", "")

        if password != konfirmasi:
            flash("Konfirmasi password tidak cocok.", "danger")
        else:
            try:
                _user_baru, pesan, status_code = proses_registrasi_token(
                    form["token"],
                    form["nama_lengkap"],
                    form["no_hp"],
                    password,
                    form["kamar_id"] or None,
                )
                if status_code >= 400:
                    flash(pesan, "danger")
                else:
                    flash("Registrasi penghuni berhasil. Silakan login menggunakan nomor HP dan password.", "success")
                    return redirect(url_for("login"))
            except Exception as e:
                app.logger.exception("Kesalahan saat registrasi")
                if getattr(e, "sqlstate", None) == "23505":
                    flash("Nomor HP, token, atau kamar tersebut sudah terpakai.", "danger")
                else:
                    flash("Registrasi gagal. Periksa kembali data dan koneksi database.", "danger")

    return render_template("register.html", form=form, daftar_kamar_kosong=daftar_kamar_kosong)


@app.route("/dashboard")
@login_required
def dashboard():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if session.get("role") == "admin":
                    cur.execute("SELECT COUNT(*) AS total FROM kamar WHERE status = 'kosong'")
                    total_kosong = cur.fetchone()["total"]

                    cur.execute("SELECT COUNT(*) AS total FROM kamar WHERE status = 'terisi'")
                    total_terisi = cur.fetchone()["total"]

                    cur.execute("SELECT COUNT(*) AS total FROM pembayaran WHERE status = 'diproses'")
                    bayar_pending = cur.fetchone()["total"]

                    cur.execute("SELECT COUNT(*) AS total FROM keluhan WHERE status = 'belum_diperbaiki'")
                    keluhan_baru = cur.fetchone()["total"]

                    cur.execute(
                        "SELECT COUNT(*) AS total FROM keluhan WHERE status IN ('belum_diperbaiki', 'proses')"
                    )
                    keluhan_aktif = cur.fetchone()["total"]

                    cur.execute("SELECT COUNT(*) AS total FROM keluhan WHERE status = 'selesai'")
                    keluhan_selesai = cur.fetchone()["total"]

                    cur.execute("SELECT COUNT(*) AS total FROM pengguna WHERE status_akun = 'pengajuan_keluar'")
                    pengajuan_keluar = cur.fetchone()["total"]

                    cur.execute(
                        """
                        SELECT pg.id, pg.nama_lengkap, pg.no_hp, km.nomor_kamar,
                               pg.tanggal_jatuh_tempo,
                               (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                               pg.status_akun
                        FROM pengguna pg
                        JOIN kamar km ON pg.kamar_id = km.id
                        WHERE pg.status_akun IN ('aktif', 'pengajuan_keluar')
                        ORDER BY pg.tanggal_jatuh_tempo ASC, km.nomor_kamar ASC
                        """
                    )
                    daftar_jatuh_tempo = cur.fetchall()

                    return render_template(
                        "dashboard_admin.html",
                        total_kosong=total_kosong,
                        total_terisi=total_terisi,
                        bayar_pending=bayar_pending,
                        keluhan_baru=keluhan_baru,
                        keluhan_aktif=keluhan_aktif,
                        keluhan_selesai=keluhan_selesai,
                        pengajuan_keluar=pengajuan_keluar,
                        daftar_jatuh_tempo=daftar_jatuh_tempo,
                    )

                cur.execute(
                    """
                    SELECT k.nomor_kamar, k.harga::int AS harga, k.fasilitas,
                           p.tanggal_mulai_huni, p.tanggal_jatuh_tempo,
                           (p.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           p.status_akun, p.alasan_keluar
                    FROM pengguna p
                    JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                info_hunian = cur.fetchone()
                pengingat = None
                if info_hunian and info_hunian["tanggal_jatuh_tempo"]:
                    pengingat = sinkronkan_pengingat_inbox(
                        cur, session["user_id"], info_hunian["tanggal_jatuh_tempo"]
                    )

                cur.execute(
                    "SELECT COUNT(*) AS total FROM inbox WHERE pengguna_id = %s AND dibaca = FALSE",
                    (session["user_id"],),
                )
                inbox_belum_dibaca = cur.fetchone()["total"]

                cur.execute(
                    """
                    SELECT id, jumlah::int AS jumlah, tanggal_pembayaran, metode_pembayaran,
                           status, periode_bulan, alasan_penolakan, diverifikasi_pada
                    FROM pembayaran
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    LIMIT 5
                    """,
                    (session["user_id"],),
                )
                riwayat_pembayaran = cur.fetchall()
                pembayaran_terakhir = riwayat_pembayaran[0] if riwayat_pembayaran else None

                cur.execute(
                    """
                    SELECT id, judul, kategori, status, catatan_admin, dibuat_pada, selesai_pada
                    FROM keluhan
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    LIMIT 5
                    """,
                    (session["user_id"],),
                )
                daftar_keluhan = cur.fetchall()

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM keluhan
                    WHERE pengguna_id = %s AND status IN ('belum_diperbaiki', 'proses')
                    """,
                    (session["user_id"],),
                )
                keluhan_aktif = cur.fetchone()["total"]

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM keluhan
                    WHERE pengguna_id = %s AND status = 'selesai'
                    """,
                    (session["user_id"],),
                )
                keluhan_selesai = cur.fetchone()["total"]

                return render_template(
                    "dashboard_penghuni.html",
                    info_hunian=info_hunian,
                    pengingat=pengingat,
                    inbox_belum_dibaca=inbox_belum_dibaca,
                    pembayaran_terakhir=pembayaran_terakhir,
                    riwayat_pembayaran=riwayat_pembayaran,
                    daftar_keluhan=daftar_keluhan,
                    keluhan_aktif=keluhan_aktif,
                    keluhan_selesai=keluhan_selesai,
                )
    except Exception:
        app.logger.exception("Kesalahan saat memuat dashboard")
        flash("Gagal memuat data dashboard.", "danger")
        template_dashboard = (
            "dashboard_admin.html"
            if session.get("role") == "admin"
            else "dashboard_penghuni.html"
        )
        return render_template(
            template_dashboard,
            total_kosong=0,
            total_terisi=0,
            bayar_pending=0,
            keluhan_baru=0,
            keluhan_aktif=0,
            keluhan_selesai=0,
            pengajuan_keluar=0,
            daftar_jatuh_tempo=[],
            info_hunian=None,
            pengingat=None,
            inbox_belum_dibaca=0,
            pembayaran_terakhir=None,
            riwayat_pembayaran=[],
            daftar_keluhan=[],
        )


# --- INBOX PENGHUNI (HTML) ---
@app.route("/inbox", methods=["GET"])
@user_required
def inbox_penghuni():
    daftar_pesan = []
    belum_dibaca = 0
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT tanggal_jatuh_tempo FROM pengguna WHERE id = %s",
                    (session["user_id"],),
                )
                row = cur.fetchone()
                if row and row["tanggal_jatuh_tempo"]:
                    sinkronkan_pengingat_inbox(cur, session["user_id"], row["tanggal_jatuh_tempo"])

                cur.execute(
                    """
                    SELECT id, kategori, keluhan_id, pembayaran_id,
                           pesan, kunci_pengingat, dibaca, dibuat_pada
                    FROM inbox
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    """,
                    (session["user_id"],),
                )
                daftar_pesan = cur.fetchall()
                belum_dibaca = sum(1 for p in daftar_pesan if not p["dibaca"])
    except Exception:
        app.logger.exception("Kesalahan saat memuat inbox penghuni")
        flash("Gagal memuat pesan Inbox.", "danger")

    return render_template(
        "inbox.html",
        daftar_pesan=daftar_pesan,
        belum_dibaca=belum_dibaca,
    )


@app.route("/inbox/<int:inbox_id>/baca", methods=["POST"])
@user_required
def tandai_inbox_dibaca(inbox_id):
    try:
        with get_db_connection() as connection:
            with connection.cursor() as cur:
                cur.execute(
                    """
                    UPDATE inbox
                    SET dibaca = TRUE
                    WHERE id = %s AND pengguna_id = %s
                    """,
                    (inbox_id, session["user_id"]),
                )
    except Exception:
        app.logger.exception("Kesalahan saat menandai pesan inbox dibaca")
        flash("Gagal memperbarui status baca pesan.", "danger")

    return redirect(url_for("inbox_penghuni"))


# --- ADMIN: KELOLA KAMAR (HTML) ---
@app.route("/admin/kamar", methods=["GET", "POST"])
@admin_required
def admin_kamar():
    if request.method == "POST":
        nomor_kamar = request.form.get("nomor_kamar", "").strip().upper()
        harga = request.form.get("harga", "").strip()
        fasilitas = request.form.get("fasilitas", "").strip() or None

        if not nomor_kamar or not harga:
            flash("Nomor kamar dan harga sewa wajib diisi.", "danger")
        elif len(nomor_kamar) > 10:
            flash("Nomor kamar maksimal 10 karakter.", "danger")
        elif not harga.isdigit() or int(harga) <= 0:
            flash("Harga sewa harus berupa angka positif.", "danger")
        else:
            try:
                with get_db_connection() as connection:
                    with connection.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO kamar (nomor_kamar, harga, status, fasilitas)
                            VALUES (%s, %s, 'kosong', %s)
                            """,
                            (nomor_kamar, int(harga), fasilitas),
                        )
                flash(f"Kamar {nomor_kamar} berhasil ditambahkan.", "success")
                return redirect(url_for("admin_kamar"))
            except Exception as e:
                app.logger.exception("Kesalahan saat menambahkan kamar")
                if getattr(e, "sqlstate", None) == "23505":
                    flash(f"Kamar {nomor_kamar} sudah ada.", "danger")
                else:
                    flash("Gagal menambahkan kamar.", "danger")

    daftar_kamar = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT k.id, k.nomor_kamar, k.harga::int AS harga, k.status, k.fasilitas,
                           p.nama_lengkap AS nama_penghuni
                    FROM kamar k
                    LEFT JOIN pengguna p
                        ON p.kamar_id = k.id
                        AND p.status_akun IN ('aktif', 'pengajuan_keluar')
                    ORDER BY k.nomor_kamar ASC
                    """
                )
                daftar_kamar = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat daftar kamar")
        flash("Gagal memuat data kamar.", "danger")

    return render_template("kelola-kamar_admin.html", daftar_kamar=daftar_kamar)


@app.route("/admin/kamar/<int:kamar_id>/status", methods=["POST"])
@admin_required
def ubah_status_kamar(kamar_id):
    status_baru = request.form.get("status", "").strip()
    if status_baru not in ("kosong", "terisi"):
        flash("Status kamar tidak valid.", "danger")
        return redirect(url_for("admin_kamar"))

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if status_baru == "kosong":
                    cur.execute(
                        """
                        SELECT id FROM pengguna
                        WHERE kamar_id = %s
                          AND status_akun IN ('aktif', 'pengajuan_keluar')
                        """,
                        (kamar_id,),
                    )
                    if cur.fetchone():
                        flash(
                            "Kamar masih ditempati penghuni aktif atau sedang mengajukan keluar. "
                            "Nonaktifkan akun penghuni terlebih dahulu.",
                            "warning",
                        )
                        return redirect(url_for("admin_kamar"))

                cur.execute(
                    "UPDATE kamar SET status = %s WHERE id = %s",
                    (status_baru, kamar_id),
                )
                if cur.rowcount == 0:
                    flash("Kamar tidak ditemukan.", "danger")
                    return redirect(url_for("admin_kamar"))

        flash("Status kamar berhasil diperbarui.", "success")
    except Exception:
        app.logger.exception("Kesalahan saat mengubah status kamar")
        flash("Gagal memperbarui status kamar.", "danger")

    return redirect(url_for("admin_kamar"))


# --- ADMIN: BUAT & KELOLA TOKEN (TANPA EMAIL) ---
@app.route("/admin/token", methods=["GET", "POST"])
@admin_required
def admin_token():
    token_baru = None

    if request.method == "POST":
        kamar_id = request.form.get("kamar_id", "").strip()
        durasi_hari = request.form.get("durasi_hari", "").strip()
        durasi_jam = request.form.get("durasi_jam", "").strip()

        if not kamar_id.isdigit():
            flash("Pilihan kamar kosong wajib diisi.", "danger")
        else:
            jam = 168
            durasi_valid = True
            if durasi_hari:
                if not durasi_hari.isdigit() or int(durasi_hari) < 1:
                    flash("Durasi hari harus berupa angka bulat minimal 1.", "danger")
                    durasi_valid = False
                else:
                    jam = int(durasi_hari) * 24
                    if jam > MAX_DURASI_TOKEN_JAM:
                        flash(f"Durasi token maksimal {MAX_DURASI_TOKEN_JAM // 24} hari.", "danger")
                        durasi_valid = False
            elif durasi_jam:
                if not durasi_jam.isdigit() or int(durasi_jam) < 1:
                    flash("Durasi jam harus berupa angka bulat minimal 1.", "danger")
                    durasi_valid = False
                else:
                    jam = int(durasi_jam)
                    if jam > MAX_DURASI_TOKEN_JAM:
                        flash(f"Durasi token maksimal {MAX_DURASI_TOKEN_JAM} jam.", "danger")
                        durasi_valid = False

            if durasi_valid:
                try:
                    with get_db_connection() as connection:
                        with connection.cursor(row_factory=dict_row) as cur:
                            hasil, pesan, code = buat_token_kamar(
                                cur, int(kamar_id), session["user_id"], jam
                            )
                            if code >= 400:
                                flash(pesan, "warning" if code == 409 else "danger")
                            else:
                                token_baru = {
                                    "kode": hasil["token"],
                                    "nomor_kamar": hasil["nomor_kamar"],
                                    "berlaku_sampai": hasil["berlaku_sampai"].strftime("%d-%m-%Y %H:%M"),
                                }
                                flash(pesan, "success")
                except Exception:
                    app.logger.exception("Kesalahan saat membuat token")
                    flash("Gagal menerbitkan token registrasi.", "danger")

    kamar_kosong = []
    riwayat_token = []
    waktu_sekarang = datetime.now()
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT NOW()::timestamp AS sekarang")
                waktu_sekarang = cur.fetchone()["sekarang"]

                cur.execute(
                    """
                    SELECT id, nomor_kamar, harga::int AS harga
                    FROM kamar
                    WHERE status = 'kosong'
                    ORDER BY nomor_kamar ASC
                    """
                )
                kamar_kosong = cur.fetchall()

                cur.execute(
                    """
                    SELECT t.id, t.token, t.digunakan, t.dibuat_pada,
                           t.berlaku_sampai, t.digunakan_pada,
                           (t.berlaku_sampai < NOW()::timestamp) AS kedaluwarsa,
                           k.nomor_kamar
                    FROM token_registrasi t
                    JOIN kamar k ON t.kamar_id = k.id
                    ORDER BY t.id DESC
                    LIMIT 20
                    """
                )
                riwayat_token = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat data token")
        flash("Gagal memuat data token dan kamar.", "danger")

    return render_template(
        "token-registrasi_admin.html",
        kamar_kosong=kamar_kosong,
        riwayat_token=riwayat_token,
        token_baru=token_baru,
        waktu_sekarang=waktu_sekarang,
    )


# --- USER: KELUHAN ---
@app.route("/keluhan", methods=["GET", "POST"])
@user_required
def keluhan_penghuni():
    if request.method == "POST":
        judul = request.form.get("judul", "").strip()
        kategori = request.form.get("kategori", "").strip()
        isi_keluhan = request.form.get("isi_keluhan", "").strip()
        daftar_file = request.files.getlist("foto")

        if not judul or not isi_keluhan:
            flash("Judul dan isi keluhan wajib diisi.", "danger")
        elif len(judul) > 100:
            flash("Judul keluhan maksimal 100 karakter.", "danger")
        elif len(kategori) > 50:
            flash("Kategori keluhan maksimal 50 karakter.", "danger")
        else:
            folder_upload = os.path.join(app.root_path, "static", "uploads", "keluhan")
            nama_foto, pesan_error_file = simpan_gambar_valid(daftar_file, folder_upload, max_files=3)

            if pesan_error_file:
                flash(pesan_error_file, "danger")
            else:
                foto1 = nama_foto[0] if len(nama_foto) > 0 else None
                foto2 = nama_foto[1] if len(nama_foto) > 1 else None
                foto3 = nama_foto[2] if len(nama_foto) > 2 else None

                try:
                    with get_db_connection() as connection:
                        with connection.cursor(row_factory=dict_row) as cur:
                            cur.execute(
                                """
                                INSERT INTO keluhan (
                                    pengguna_id, judul, kategori, isi_keluhan,
                                    foto1, foto2, foto3, status
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, %s, 'belum_diperbaiki')
                                RETURNING id
                                """,
                                (
                                    session["user_id"],
                                    judul,
                                    kategori or None,
                                    isi_keluhan,
                                    foto1,
                                    foto2,
                                    foto3,
                                ),
                            )
                            keluhan_id = cur.fetchone()["id"]
                            tambah_inbox(
                                cur,
                                session["user_id"],
                                "keluhan",
                                f"Keluhan '{judul}' telah diterima dengan status Belum Diperbaiki.",
                                keluhan_id=keluhan_id,
                            )

                    flash("Laporan keluhan berhasil dikirim dan masuk ke Inbox.", "success")
                    return redirect(url_for("keluhan_penghuni"))
                except Exception:
                    hapus_file_upload(nama_foto, folder_upload)
                    app.logger.exception("Kesalahan saat menyimpan keluhan penghuni")
                    flash("Gagal mengirim laporan keluhan.", "danger")

    info_hunian = None
    daftar_keluhan = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT k.nomor_kamar
                    FROM pengguna p
                    JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                info_hunian = cur.fetchone()

                cur.execute(
                    """
                    SELECT id, judul, kategori, isi_keluhan, status,
                           foto1, foto2, foto3, catatan_admin,
                           dibuat_pada, selesai_pada
                    FROM keluhan
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    """,
                    (session["user_id"],),
                )
                daftar_keluhan = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat daftar keluhan penghuni")
        flash("Gagal memuat riwayat keluhan.", "danger")

    return render_template(
        "keluhan_penghuni.html",
        info_hunian=info_hunian,
        daftar_keluhan=daftar_keluhan,
    )


# --- ADMIN: KELOLA KELUHAN ---
@app.route("/admin/keluhan", methods=["GET"])
@admin_required
def admin_keluhan():
    daftar_keluhan = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT kl.id, kl.judul, kl.kategori, kl.isi_keluhan, kl.status,
                           kl.foto1, kl.foto2, kl.foto3, kl.catatan_admin,
                           kl.dibuat_pada, kl.selesai_pada,
                           p.nama_lengkap AS nama_penghuni,
                           km.nomor_kamar
                    FROM keluhan kl
                    JOIN pengguna p ON kl.pengguna_id = p.id
                    JOIN kamar km ON p.kamar_id = km.id
                    ORDER BY
                        CASE kl.status
                            WHEN 'belum_diperbaiki' THEN 1
                            WHEN 'proses' THEN 2
                            ELSE 3
                        END,
                        kl.id DESC
                    """
                )
                daftar_keluhan = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat keluhan admin")
        flash("Gagal memuat data keluhan.", "danger")

    return render_template("keluhan_admin.html", daftar_keluhan=daftar_keluhan)


@app.route("/admin/keluhan/<int:keluhan_id>/update", methods=["POST"])
@admin_required
def update_keluhan_admin(keluhan_id):
    status_baru = request.form.get("status", "").strip()
    catatan_admin = request.form.get("catatan_admin", "").strip()

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id, pengguna_id, judul, status FROM keluhan WHERE id = %s FOR UPDATE",
                    (keluhan_id,),
                )
                keluhan = cur.fetchone()

                if not keluhan:
                    flash("Data keluhan tidak ditemukan.", "danger")
                    return redirect(url_for("admin_keluhan"))

                status_lama = keluhan["status"]
                if status_lama == "selesai":
                    flash("Keluhan sudah berstatus Selesai dan tidak dapat diubah lagi.", "info")
                    return redirect(url_for("admin_keluhan"))

                if status_baru not in TRANSISI_STATUS_KELUHAN.get(status_lama, set()):
                    flash(
                        "Perubahan status tidak valid. Urutan wajib: Belum Diperbaiki -> Proses -> Selesai.",
                        "warning",
                    )
                    return redirect(url_for("admin_keluhan"))

                cur.execute(
                    """
                    UPDATE keluhan
                    SET status = %s,
                        catatan_admin = COALESCE(%s, catatan_admin),
                        admin_id = %s,
                        selesai_pada = CASE
                            WHEN %s = 'selesai' THEN COALESCE(selesai_pada, NOW())
                            ELSE NULL
                        END
                    WHERE id = %s
                    """,
                    (status_baru, catatan_admin or None, session["user_id"], status_baru, keluhan_id),
                )

                label = LABEL_STATUS_KELUHAN.get(status_baru, status_baru)
                judul_teks = keluhan["judul"] or f"#{keluhan_id}"
                pesan_inbox = f"Status keluhan '{judul_teks}' diperbarui menjadi {label}."
                if catatan_admin:
                    pesan_inbox += f" Catatan Admin: {catatan_admin}"
                tambah_inbox(
                    cur,
                    keluhan["pengguna_id"],
                    "keluhan",
                    pesan_inbox,
                    keluhan_id=keluhan_id,
                )

        flash("Status, catatan keluhan, dan notifikasi Inbox berhasil diperbarui.", "success")
    except Exception:
        app.logger.exception("Kesalahan saat memperbarui keluhan")
        flash("Gagal memperbarui data keluhan.", "danger")

    return redirect(url_for("admin_keluhan"))


# --- USER: PEMBAYARAN & PERPANJANGAN ---
@app.route("/pembayaran", methods=["GET", "POST"])
@user_required
def pembayaran_penghuni():
    folder_bukti = os.path.join(app.root_path, "static", "uploads", "pembayaran")

    if request.method == "POST":
        periode_bulan = request.form.get("periode_bulan", "").strip()
        metode_pembayaran = request.form.get("metode_pembayaran", "non-tunai").strip().lower()
        bukti_file = request.files.get("bukti_pembayaran")

        if metode_pembayaran not in METODE_PEMBAYARAN_VALID:
            metode_pembayaran = "non-tunai"

        if not periode_bulan:
            flash("Periode bulan pembayaran wajib dipilih.", "danger")
            return redirect(url_for("pembayaran_penghuni"))

        try:
            tanggal_periode = parse_periode_bulan(periode_bulan)
        except ValueError:
            flash("Format periode bulan tidak valid.", "danger")
            return redirect(url_for("pembayaran_penghuni"))

        nama_bukti, error_upload = simpan_gambar_upload(bukti_file, folder_bukti)
        if error_upload:
            flash(error_upload, "danger")
            return redirect(url_for("pembayaran_penghuni"))

        try:
            with get_db_connection() as connection:
                with connection.cursor(row_factory=dict_row) as cur:
                    cur.execute(
                        """
                        SELECT p.id, k.harga::int AS harga
                        FROM pengguna p
                        JOIN kamar k ON p.kamar_id = k.id
                        WHERE p.id = %s
                        """,
                        (session["user_id"],),
                    )
                    data_penghuni = cur.fetchone()
                    if not data_penghuni:
                        hapus_gambar_upload(folder_bukti, nama_bukti)
                        flash("Data hunian tidak ditemukan.", "danger")
                        return redirect(url_for("pembayaran_penghuni"))

                    cur.execute(
                        """
                        SELECT id FROM pembayaran
                        WHERE pengguna_id = %s
                          AND periode_bulan = %s
                          AND status IN ('diproses', 'diterima')
                        """,
                        (session["user_id"], tanggal_periode),
                    )
                    if cur.fetchone():
                        hapus_gambar_upload(folder_bukti, nama_bukti)
                        flash("Pembayaran untuk periode tersebut sedang diproses atau sudah diterima.", "warning")
                        return redirect(url_for("pembayaran_penghuni"))

                    cur.execute(
                        """
                        INSERT INTO pembayaran (
                            pengguna_id, jumlah, metode_pembayaran,
                            status, bukti_pembayaran, periode_bulan
                        )
                        VALUES (%s, %s, %s, 'diproses', %s, %s)
                        RETURNING id
                        """,
                        (
                            session["user_id"],
                            data_penghuni["harga"],
                            metode_pembayaran,
                            nama_bukti,
                            tanggal_periode,
                        ),
                    )
                    pembayaran_id = cur.fetchone()["id"]
                    tambah_inbox(
                        cur,
                        session["user_id"],
                        "pembayaran",
                        f"Bukti pembayaran periode {format_bulan_id(tanggal_periode)} telah diunggah dengan status Diproses.",
                        pembayaran_id=pembayaran_id,
                    )

            flash("Bukti pembayaran berhasil diunggah (status Diproses) dan masuk ke Inbox.", "success")
            return redirect(url_for("pembayaran_penghuni"))
        except Exception as e:
            hapus_gambar_upload(folder_bukti, nama_bukti)
            app.logger.exception("Kesalahan saat mengunggah bukti pembayaran")
            if getattr(e, "sqlstate", None) == "23505":
                flash("Pembayaran untuk periode tersebut sudah ada.", "warning")
            else:
                flash("Gagal menyimpan data pembayaran.", "danger")

    info_tagihan = None
    pengingat = None
    jatuh_tempo_berikutnya = None
    riwayat_pembayaran = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT p.tanggal_jatuh_tempo,
                           (p.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           k.nomor_kamar, k.harga::int AS harga
                    FROM pengguna p
                    JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                info_tagihan = cur.fetchone()
                if info_tagihan and info_tagihan["tanggal_jatuh_tempo"]:
                    pengingat = sinkronkan_pengingat_inbox(
                        cur, session["user_id"], info_tagihan["tanggal_jatuh_tempo"]
                    )
                    jatuh_tempo_berikutnya = tambah_satu_bulan(info_tagihan["tanggal_jatuh_tempo"])

                cur.execute(
                    """
                    SELECT id, jumlah::int AS jumlah, tanggal_pembayaran, metode_pembayaran,
                           status, bukti_pembayaran, periode_bulan,
                           alasan_penolakan, diverifikasi_pada
                    FROM pembayaran
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    """,
                    (session["user_id"],),
                )
                riwayat_pembayaran = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat riwayat pembayaran")
        flash("Gagal memuat data pembayaran.", "danger")

    return render_template(
        "pembayaran_penghuni.html",
        info_tagihan=info_tagihan,
        pengingat=pengingat,
        jatuh_tempo_berikutnya=jatuh_tempo_berikutnya,
        riwayat_pembayaran=riwayat_pembayaran,
    )


# --- ADMIN: VERIFIKASI PEMBAYARAN & CATAT TUNAI ---
@app.route("/admin/pembayaran", methods=["GET"])
@admin_required
def admin_pembayaran():
    daftar_pembayaran = []
    penghuni_aktif = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT pb.id, pb.jumlah::int AS jumlah, pb.tanggal_pembayaran,
                           pb.metode_pembayaran, pb.status, pb.bukti_pembayaran,
                           pb.periode_bulan, pb.alasan_penolakan, pb.diverifikasi_pada,
                           pg.nama_lengkap AS nama_penghuni,
                           pg.tanggal_jatuh_tempo,
                           (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           km.nomor_kamar
                    FROM pembayaran pb
                    JOIN pengguna pg ON pb.pengguna_id = pg.id
                    JOIN kamar km ON pg.kamar_id = km.id
                    ORDER BY
                        CASE pb.status
                            WHEN 'diproses' THEN 1
                            WHEN 'ditolak' THEN 2
                            ELSE 3
                        END,
                        pb.id DESC
                    """
                )
                daftar_pembayaran = cur.fetchall()

                cur.execute(
                    """
                    SELECT pg.id, pg.nama_lengkap, km.nomor_kamar, km.harga::int AS harga,
                           pg.tanggal_jatuh_tempo,
                           (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari
                    FROM pengguna pg
                    JOIN kamar km ON pg.kamar_id = km.id
                    WHERE pg.status_akun IN ('aktif', 'pengajuan_keluar')
                    ORDER BY km.nomor_kamar ASC
                    """
                )
                penghuni_aktif = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat pembayaran admin")
        flash("Gagal memuat data pembayaran.", "danger")

    return render_template(
        "pembayaran_admin.html",
        daftar_pembayaran=daftar_pembayaran,
        penghuni_aktif=penghuni_aktif,
    )


@app.route("/admin/pembayaran/<int:pembayaran_id>/verifikasi", methods=["POST"])
@admin_required
def verifikasi_pembayaran(pembayaran_id):
    aksi = request.form.get("aksi", "").strip()
    alasan_penolakan = request.form.get("alasan_penolakan", "").strip()

    if aksi not in ("setujui", "tolak"):
        flash("Aksi verifikasi tidak valid.", "danger")
        return redirect(url_for("admin_pembayaran"))

    if aksi == "tolak" and not alasan_penolakan:
        flash("Alasan penolakan wajib diisi agar penghuni dapat mengunggah ulang.", "warning")
        return redirect(url_for("admin_pembayaran"))

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT pb.id, pb.pengguna_id, pb.periode_bulan, pb.status, pg.status_akun
                    FROM pembayaran pb
                    JOIN pengguna pg ON pb.pengguna_id = pg.id
                    WHERE pb.id = %s
                    FOR UPDATE OF pb, pg
                    """,
                    (pembayaran_id,),
                )
                pembayaran = cur.fetchone()

                if not pembayaran:
                    flash("Data pembayaran tidak ditemukan.", "danger")
                    return redirect(url_for("admin_pembayaran"))

                if pembayaran["status_akun"] == "nonaktif":
                    flash("Akun penghuni sudah nonaktif, verifikasi pembayaran tidak dapat diproses.", "warning")
                    return redirect(url_for("admin_pembayaran"))

                if pembayaran["status"] != "diproses":
                    flash("Hanya pembayaran berstatus Diproses yang dapat diverifikasi.", "info")
                    return redirect(url_for("admin_pembayaran"))

                periode_teks = format_bulan_id(pembayaran["periode_bulan"])

                if aksi == "setujui":
                    cur.execute(
                        """
                        UPDATE pembayaran
                        SET status = 'diterima',
                            alasan_penolakan = NULL,
                            diverifikasi_pada = NOW(),
                            admin_id = %s
                        WHERE id = %s
                        """,
                        (session["user_id"], pembayaran_id),
                    )
                    cur.execute(
                        """
                        UPDATE pengguna
                        SET tanggal_jatuh_tempo = (tanggal_jatuh_tempo + INTERVAL '1 month')::date
                        WHERE id = %s
                        RETURNING tanggal_jatuh_tempo
                        """,
                        (pembayaran["pengguna_id"],),
                    )
                    jt_baru = cur.fetchone()["tanggal_jatuh_tempo"]
                    tambah_inbox(
                        cur,
                        pembayaran["pengguna_id"],
                        "pembayaran",
                        f"Pembayaran periode {periode_teks} telah Diterima. Jatuh tempo diperpanjang hingga {jt_baru.strftime('%d-%m-%Y')}.",
                        pembayaran_id=pembayaran_id,
                    )
                    flash("Pembayaran Diterima dan jatuh tempo diperpanjang 1 bulan.", "success")
                else:
                    cur.execute(
                        """
                        UPDATE pembayaran
                        SET status = 'ditolak',
                            alasan_penolakan = %s,
                            diverifikasi_pada = NOW(),
                            admin_id = %s
                        WHERE id = %s
                        """,
                        (alasan_penolakan, session["user_id"], pembayaran_id),
                    )
                    tambah_inbox(
                        cur,
                        pembayaran["pengguna_id"],
                        "pembayaran",
                        f"Pembayaran periode {periode_teks} Ditolak. Alasan: {alasan_penolakan}. Silakan unggah ulang bukti bayar.",
                        pembayaran_id=pembayaran_id,
                    )
                    flash("Bukti pembayaran Ditolak dan notifikasi telah dikirim ke Inbox penghuni.", "warning")
    except Exception:
        app.logger.exception("Kesalahan saat verifikasi pembayaran")
        flash("Gagal memproses verifikasi pembayaran.", "danger")

    return redirect(url_for("admin_pembayaran"))


@app.route("/admin/pembayaran/tunai", methods=["POST"])
@admin_required
def catat_pembayaran_tunai():
    pengguna_id = request.form.get("pengguna_id", "").strip()
    periode_bulan = request.form.get("periode_bulan", "").strip()
    bukti_file = request.files.get("bukti_pembayaran")

    if not pengguna_id.isdigit() or not periode_bulan:
        flash("Penghuni dan periode bulan wajib dipilih.", "danger")
        return redirect(url_for("admin_pembayaran"))

    try:
        tanggal_periode = parse_periode_bulan(periode_bulan)
    except ValueError:
        flash("Format periode bulan tidak valid.", "danger")
        return redirect(url_for("admin_pembayaran"))

    folder_bukti = os.path.join(app.root_path, "static", "uploads", "pembayaran")
    nama_bukti, error_upload = simpan_gambar_upload(bukti_file, folder_bukti)
    if error_upload:
        flash(f"Foto bukti pembayaran tunai wajib diunggah. ({error_upload})", "danger")
        return redirect(url_for("admin_pembayaran"))

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                hasil, pesan, code = proses_pembayaran_tunai(
                    cur, int(pengguna_id), tanggal_periode, nama_bukti, session["user_id"]
                )
        if code >= 400 or not hasil:
            hapus_gambar_upload(folder_bukti, nama_bukti)
            flash(pesan, "warning" if code == 409 else "danger")
        else:
            flash(pesan, "success")
    except Exception as e:
        hapus_gambar_upload(folder_bukti, nama_bukti)
        app.logger.exception("Kesalahan saat mencatat pembayaran tunai")
        if getattr(e, "sqlstate", None) == "23505":
            flash("Pembayaran untuk periode tersebut sudah ada.", "warning")
        else:
            flash("Gagal mencatat pembayaran tunai.", "danger")

    return redirect(url_for("admin_pembayaran"))


# --- USER: PENGAJUAN KELUAR KOS ---
@app.route("/keluar-kos", methods=["GET", "POST"])
@user_required
def ajukan_keluar_kos():
    if request.method == "POST":
        alasan_keluar = request.form.get("alasan_keluar", "").strip()
        if not alasan_keluar:
            flash("Alasan keluar kos wajib diisi.", "danger")
            return redirect(url_for("ajukan_keluar_kos"))

        try:
            with get_db_connection() as connection:
                with connection.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE pengguna
                        SET status_akun = 'pengajuan_keluar',
                            alasan_keluar = %s
                        WHERE id = %s AND status_akun = 'aktif'
                        """,
                        (alasan_keluar, session["user_id"]),
                    )
                    berhasil_update = cur.rowcount > 0
                    if berhasil_update:
                        tambah_inbox(
                            cur,
                            session["user_id"],
                            "keluar_kos",
                            "Pengajuan keluar kos Anda telah dikirim dan menunggu konfirmasi Admin.",
                        )

            if berhasil_update:
                flash("Pengajuan keluar kos berhasil dikirim dan menunggu konfirmasi Admin.", "success")
            else:
                flash("Pengajuan keluar kos sudah dikirim sebelumnya atau akun tidak aktif.", "warning")
        except Exception:
            app.logger.exception("Kesalahan saat mengajukan keluar kos")
            flash("Gagal mengirim pengajuan keluar kos.", "danger")

        return redirect(url_for("ajukan_keluar_kos"))

    info_hunian = None
    pengingat = None
    bayar_pending = 0
    bayar_terlambat = 0
    keluhan_aktif = 0
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT k.nomor_kamar, k.harga::int AS harga, k.fasilitas,
                           p.tanggal_mulai_huni, p.tanggal_jatuh_tempo,
                           (p.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           p.status_akun, p.alasan_keluar
                    FROM pengguna p
                    JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                info_hunian = cur.fetchone()
                if info_hunian and info_hunian["tanggal_jatuh_tempo"]:
                    pengingat = hitung_pengingat(info_hunian["tanggal_jatuh_tempo"])
                    if (info_hunian["sisa_hari"] or 0) < 0:
                        bayar_terlambat = 1

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM pembayaran
                    WHERE pengguna_id = %s AND status = 'diproses'
                    """,
                    (session["user_id"],),
                )
                bayar_pending = cur.fetchone()["total"]

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM keluhan
                    WHERE pengguna_id = %s AND status IN ('belum_diperbaiki', 'proses')
                    """,
                    (session["user_id"],),
                )
                keluhan_aktif = cur.fetchone()["total"]
    except Exception:
        app.logger.exception("Kesalahan saat memuat halaman keluar kos")
        flash("Gagal memuat informasi hunian.", "danger")

    return render_template(
        "keluar_kos_penghuni.html",
        info_hunian=info_hunian,
        pengingat=pengingat,
        bayar_pending=bayar_pending,
        bayar_terlambat=bayar_terlambat,
        keluhan_aktif=keluhan_aktif,
    )


# --- ADMIN: KELOLA PENGHUNI & KELUAR KOS ---
@app.route("/admin/penghuni", methods=["GET"])
@admin_required
def admin_penghuni():
    daftar_penghuni = []
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT pg.id, pg.nama_lengkap, pg.no_hp,
                           pg.tanggal_mulai_huni, pg.tanggal_jatuh_tempo,
                           (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           pg.status_akun, pg.alasan_keluar,
                           km.nomor_kamar
                    FROM pengguna pg
                    JOIN kamar km ON pg.kamar_id = km.id
                    ORDER BY
                        CASE pg.status_akun
                            WHEN 'pengajuan_keluar' THEN 1
                            WHEN 'aktif' THEN 2
                            ELSE 3
                        END,
                        km.nomor_kamar ASC
                    """
                )
                daftar_penghuni = cur.fetchall()
    except Exception:
        app.logger.exception("Kesalahan saat memuat daftar penghuni")
        flash("Gagal memuat data penghuni.", "danger")

    return render_template("penghuni_admin.html", daftar_penghuni=daftar_penghuni)


@app.route("/admin/penghuni/<int:pengguna_id>/nonaktifkan", methods=["POST"])
@admin_required
def nonaktifkan_penghuni(pengguna_id):
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id, kamar_id, status_akun FROM pengguna WHERE id = %s FOR UPDATE",
                    (pengguna_id,),
                )
                penghuni = cur.fetchone()

                if not penghuni:
                    flash("Data penghuni tidak ditemukan.", "danger")
                    return redirect(url_for("admin_penghuni"))

                if penghuni["status_akun"] == "nonaktif":
                    flash("Akun penghuni sudah berstatus nonaktif.", "info")
                    return redirect(url_for("admin_penghuni"))

                cur.execute(
                    "UPDATE pengguna SET status_akun = 'nonaktif' WHERE id = %s",
                    (pengguna_id,),
                )
                cur.execute(
                    "UPDATE kamar SET status = 'kosong' WHERE id = %s",
                    (penghuni["kamar_id"],),
                )
                tambah_inbox(
                    cur,
                    pengguna_id,
                    "keluar_kos",
                    "Pengajuan keluar kos telah disetujui. Akun dinonaktifkan dan kamar dikembalikan ke status kosong.",
                )
        flash("Akun penghuni berhasil dinonaktifkan dan status kamar kembali kosong.", "success")
    except Exception:
        app.logger.exception("Kesalahan saat menonaktifkan penghuni")
        flash("Gagal menutup akun penghuni.", "danger")

    return redirect(url_for("admin_penghuni"))


@app.route("/admin/penghuni/<int:pengguna_id>/tolak-keluar", methods=["POST"])
@admin_required
def tolak_keluar_penghuni(pengguna_id):
    pesan_inbox = request.form.get("pesan_inbox", "").strip()
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id, status_akun FROM pengguna WHERE id = %s FOR UPDATE",
                    (pengguna_id,),
                )
                penghuni = cur.fetchone()

                if not penghuni:
                    flash("Data penghuni tidak ditemukan.", "danger")
                    return redirect(url_for("admin_penghuni"))

                if penghuni["status_akun"] != "pengajuan_keluar":
                    flash("Akun penghuni tidak sedang mengajukan keluar kos.", "warning")
                    return redirect(url_for("admin_penghuni"))

                cur.execute(
                    """
                    UPDATE pengguna
                    SET status_akun = 'aktif', alasan_keluar = NULL
                    WHERE id = %s
                    """,
                    (pengguna_id,),
                )
                tambah_inbox(
                    cur,
                    pengguna_id,
                    "keluar_kos",
                    pesan_inbox or "Pengajuan keluar kos ditolak. Akun Anda tetap aktif.",
                )
        flash("Pengajuan keluar kos ditolak dan akun penghuni kembali aktif.", "success")
    except Exception:
        app.logger.exception("Kesalahan saat menolak pengajuan keluar kos")
        flash("Gagal menolak pengajuan keluar kos.", "danger")

    return redirect(url_for("admin_penghuni"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("login"))


# =========================================================
# REST API ENDPOINTS (/api/*) — JSON STANDARD
# =========================================================

# --- A. PUBLIK & AUTENTIKASI ---
@app.route("/api/kamar", methods=["GET"])
def api_list_kamar():
    status_filter = request.args.get("status", "").strip().lower()
    if status_filter and status_filter not in ("kosong", "terisi"):
        return api_error("Filter status harus 'kosong' atau 'terisi'.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if status_filter:
                    cur.execute(
                        """
                        SELECT id, nomor_kamar, harga::int AS harga, status, fasilitas
                        FROM kamar
                        WHERE status = %s
                        ORDER BY nomor_kamar ASC
                        """,
                        (status_filter,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, nomor_kamar, harga::int AS harga, status, fasilitas
                        FROM kamar
                        ORDER BY nomor_kamar ASC
                        """
                    )
                data = cur.fetchall()
        return api_ok(data, "Daftar kamar berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API list kamar")
        return api_error("Gagal mengambil daftar kamar.", 500)


@app.route("/api/kamar/<int:kamar_id>", methods=["GET"])
def api_detail_kamar(kamar_id):
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, nomor_kamar, harga::int AS harga, status, fasilitas
                    FROM kamar
                    WHERE id = %s
                    """,
                    (kamar_id,),
                )
                kamar = cur.fetchone()
        if not kamar:
            return api_error("Kamar tidak ditemukan.", 404)
        return api_ok(kamar, "Detail kamar berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API detail kamar")
        return api_error("Gagal mengambil detail kamar.", 500)


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    try:
        user_baru, pesan, code = proses_registrasi_token(
            data.get("token"),
            data.get("nama_lengkap"),
            data.get("no_hp"),
            data.get("password"),
            data.get("kamar_id"),
        )
        if code >= 400:
            return api_error(pesan, code)
        return api_ok(user_baru, pesan, 201)
    except Exception as e:
        app.logger.exception("Kesalahan API registrasi")
        if getattr(e, "sqlstate", None) == "23505":
            return api_error("Nomor HP, token, atau kamar sudah terpakai.", 409)
        return api_error("Terjadi kesalahan pada server.", 500)


@app.route("/api/auth/login", methods=["POST"])
@app.route("/api/login", methods=["POST"])
def api_login():
    data, err_json = get_json_object(required=True)
    if err_json:
        return api_error(err_json, 400)
    if not data:
        return api_error("Data JSON tidak ditemukan.", 400)

    identitas = str(data.get("no_hp") or data.get("username") or "").strip()
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    if not identitas or not password:
        return api_error("Nomor HP/username dan password wajib diisi.", 400)

    try:
        role, akun, err, code = proses_autentikasi(identitas, password)
        if err:
            return api_error(err, code)

        simpan_session_login(role, akun)
        payload = {
            "id": akun["id"],
            "role": role,
            "redirect_url": url_for("dashboard"),
        }
        if role == "admin":
            payload["username"] = akun["username"]
        else:
            payload["nama_lengkap"] = akun["nama_lengkap"]
            payload["no_hp"] = akun["no_hp"]

        return api_ok(payload, "Login berhasil.", 200)
    except Exception:
        app.logger.exception("Kesalahan saat login API")
        return api_error("Terjadi kesalahan pada server.", 500)


@app.route("/api/auth/logout", methods=["POST"])
@api_login_required
def api_auth_logout():
    session.clear()
    return api_ok(None, "Logout berhasil.", 200)


# --- B. ADMIN API ---
@app.route("/api/kamar", methods=["POST"])
@api_admin_required
def api_tambah_kamar():
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    nomor_kamar = str(data.get("nomor_kamar") or "").strip().upper()
    harga = data.get("harga")
    status_kamar = (
        str(data.get("status") or "").strip().lower()
        if "status" in data
        else "kosong"
    )
    fasilitas_raw = data.get("fasilitas")

    if not nomor_kamar or len(nomor_kamar) > 10:
        return api_error("nomor_kamar wajib diisi (maksimal 10 karakter).", 400)
    if not is_valid_int(harga) or harga <= 0:
        return api_error("harga harus bilangan bulat > 0.", 400)
    if status_kamar not in ("kosong", "terisi"):
        return api_error("Status kamar harus 'kosong' atau 'terisi'.", 400)
    if fasilitas_raw is not None and not isinstance(fasilitas_raw, str):
        return api_error("fasilitas harus berupa teks.", 400)
    fasilitas = fasilitas_raw.strip() or None if isinstance(fasilitas_raw, str) else None

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO kamar (nomor_kamar, harga, status, fasilitas)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id, nomor_kamar, harga::int AS harga, status, fasilitas
                    """,
                    (nomor_kamar, harga, status_kamar, fasilitas),
                )
                kamar_baru = cur.fetchone()
        return api_ok(kamar_baru, "Kamar berhasil ditambahkan.", 201)
    except Exception as e:
        app.logger.exception("Kesalahan API tambah kamar")
        if getattr(e, "sqlstate", None) == "23505":
            return api_error(f"Kamar {nomor_kamar} sudah terdaftar.", 409)
        return api_error("Gagal menambahkan kamar.", 500)


@app.route("/api/kamar/<int:kamar_id>", methods=["PUT", "PATCH"])
@api_admin_required
def api_ubah_kamar(kamar_id):
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, nomor_kamar, harga::int AS harga, status, fasilitas
                    FROM kamar WHERE id = %s
                    FOR UPDATE
                    """,
                    (kamar_id,),
                )
                lama = cur.fetchone()
                if not lama:
                    return api_error("Kamar tidak ditemukan.", 404)

                if request.method == "PUT":
                    nomor_kamar = str(data.get("nomor_kamar") or "").strip().upper()
                    harga = data.get("harga")
                    status_baru = (
                        str(data.get("status") or "").strip().lower()
                        if "status" in data
                        else lama["status"]
                    )
                    fasilitas_raw = data.get("fasilitas")
                    if not nomor_kamar or len(nomor_kamar) > 10:
                        return api_error("PUT membutuhkan nomor_kamar (maksimal 10 karakter).", 400)
                    if not is_valid_int(harga) or harga <= 0:
                        return api_error("PUT membutuhkan harga berupa bilangan bulat > 0.", 400)
                    if fasilitas_raw is not None and not isinstance(fasilitas_raw, str):
                        return api_error("fasilitas harus berupa teks.", 400)
                    fasilitas = fasilitas_raw.strip() or None if isinstance(fasilitas_raw, str) else None
                else:
                    nomor_kamar = (
                        str(data.get("nomor_kamar") or "").strip().upper()
                        if "nomor_kamar" in data
                        else lama["nomor_kamar"]
                    )
                    harga = data.get("harga", lama["harga"])
                    status_baru = (
                        str(data.get("status") or "").strip().lower()
                        if "status" in data
                        else lama["status"]
                    )
                    if "fasilitas" in data:
                        fasilitas_raw = data.get("fasilitas")
                        if fasilitas_raw is not None and not isinstance(fasilitas_raw, str):
                            return api_error("fasilitas harus berupa teks.", 400)
                        fasilitas = fasilitas_raw.strip() or None if isinstance(fasilitas_raw, str) else None
                    else:
                        fasilitas = lama["fasilitas"]
                    if not nomor_kamar or len(nomor_kamar) > 10:
                        return api_error("nomor_kamar tidak valid (maksimal 10 karakter).", 400)
                    if not is_valid_int(harga) or harga <= 0:
                        return api_error("harga harus bilangan bulat > 0.", 400)

                if status_baru not in ("kosong", "terisi"):
                    return api_error("Status kamar harus 'kosong' atau 'terisi'.", 400)

                if status_baru == "kosong":
                    cur.execute(
                        """
                        SELECT id FROM pengguna
                        WHERE kamar_id = %s AND status_akun IN ('aktif', 'pengajuan_keluar')
                        """,
                        (kamar_id,),
                    )
                    if cur.fetchone():
                        return api_error(
                            "Kamar masih dihuni akun aktif atau sedang pengajuan keluar.",
                            409,
                        )

                cur.execute(
                    """
                    UPDATE kamar
                    SET nomor_kamar = %s, harga = %s, status = %s, fasilitas = %s
                    WHERE id = %s
                    RETURNING id, nomor_kamar, harga::int AS harga, status, fasilitas
                    """,
                    (nomor_kamar, harga, status_baru, fasilitas, kamar_id),
                )
                hasil = cur.fetchone()
        return api_ok(hasil, "Data kamar berhasil diperbarui.")
    except Exception as e:
        app.logger.exception("Kesalahan API ubah kamar")
        if getattr(e, "sqlstate", None) == "23505":
            return api_error("Nomor kamar sudah dipakai.", 409)
        return api_error("Gagal memperbarui kamar.", 500)


@app.route("/api/kamar/<int:kamar_id>", methods=["DELETE"])
@api_admin_required
def api_hapus_kamar(kamar_id):
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT id, nomor_kamar FROM kamar WHERE id = %s", (kamar_id,))
                kamar = cur.fetchone()
                if not kamar:
                    return api_error("Kamar tidak ditemukan.", 404)

                cur.execute(
                    """
                    SELECT id FROM pengguna
                    WHERE kamar_id = %s AND status_akun IN ('aktif', 'pengajuan_keluar')
                    """,
                    (kamar_id,),
                )
                if cur.fetchone():
                    return api_error("Kamar masih dihuni penghuni aktif dan tidak dapat dihapus.", 409)

                cur.execute("DELETE FROM kamar WHERE id = %s", (kamar_id,))
        return api_ok({"id": kamar_id}, f"Kamar {kamar['nomor_kamar']} berhasil dihapus.")
    except Exception as e:
        app.logger.exception("Kesalahan API hapus kamar")
        if getattr(e, "sqlstate", None) == "23503":
            return api_error(
                "Kamar memiliki riwayat token atau penghuni sehingga tidak bisa dihapus permanen.",
                409,
            )
        return api_error("Gagal menghapus kamar.", 500)


@app.route("/api/admin/dashboard", methods=["GET"])
@api_admin_required
def api_admin_dashboard():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT COUNT(*) AS total FROM kamar WHERE status = 'kosong'")
                kamar_kosong = cur.fetchone()["total"]
                cur.execute("SELECT COUNT(*) AS total FROM kamar WHERE status = 'terisi'")
                kamar_terisi = cur.fetchone()["total"]
                cur.execute("SELECT COUNT(*) AS total FROM pembayaran WHERE status = 'diproses'")
                pembayaran_diproses = cur.fetchone()["total"]
                cur.execute(
                    "SELECT COUNT(*) AS total FROM keluhan WHERE status IN ('belum_diperbaiki', 'proses')"
                )
                keluhan_aktif = cur.fetchone()["total"]
                cur.execute("SELECT COUNT(*) AS total FROM keluhan WHERE status = 'selesai'")
                keluhan_selesai = cur.fetchone()["total"]
                cur.execute(
                    """
                    SELECT pg.id, pg.nama_lengkap, pg.no_hp, km.nomor_kamar,
                           pg.tanggal_jatuh_tempo,
                           (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           pg.status_akun
                    FROM pengguna pg
                    JOIN kamar km ON pg.kamar_id = km.id
                    WHERE pg.status_akun IN ('aktif', 'pengajuan_keluar')
                    ORDER BY pg.tanggal_jatuh_tempo ASC
                    """
                )
                penghuni = cur.fetchall()
        return api_ok({
            "kamar_kosong": kamar_kosong,
            "kamar_terisi": kamar_terisi,
            "pembayaran_diproses": pembayaran_diproses,
            "keluhan_aktif": keluhan_aktif,
            "keluhan_selesai": keluhan_selesai,
            "daftar_jatuh_tempo": penghuni,
        }, "Ringkasan Dashboard Admin berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API admin dashboard")
        return api_error("Gagal memuat ringkasan dashboard.", 500)


@app.route("/api/token", methods=["GET"])
@api_admin_required
def api_list_token():
    filter_digunakan = request.args.get("digunakan", "").strip().lower()
    if filter_digunakan and filter_digunakan not in ("true", "false"):
        return api_error("Parameter digunakan harus 'true' atau 'false'.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if filter_digunakan:
                    cur.execute(
                        """
                        SELECT t.id, t.token, t.kamar_id, k.nomor_kamar,
                               t.digunakan, t.dibuat_pada, t.berlaku_sampai, t.digunakan_pada,
                               (t.berlaku_sampai < NOW()::timestamp) AS kedaluwarsa
                        FROM token_registrasi t
                        JOIN kamar k ON t.kamar_id = k.id
                        WHERE t.digunakan = %s
                        ORDER BY t.id DESC
                        """,
                        (filter_digunakan == "true",),
                    )
                else:
                    cur.execute(
                        """
                        SELECT t.id, t.token, t.kamar_id, k.nomor_kamar,
                               t.digunakan, t.dibuat_pada, t.berlaku_sampai, t.digunakan_pada,
                               (t.berlaku_sampai < NOW()::timestamp) AS kedaluwarsa
                        FROM token_registrasi t
                        JOIN kamar k ON t.kamar_id = k.id
                        ORDER BY t.id DESC
                        """
                    )
                data = cur.fetchall()
        return api_ok(data, "Daftar token berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API list token")
        return api_error("Gagal mengambil daftar token.", 500)


@app.route("/api/token", methods=["POST"])
@api_admin_required
def api_buat_token():
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    kamar_id = data.get("kamar_id")
    durasi_raw = data.get("durasi_jam")

    if not is_valid_int(kamar_id) or kamar_id <= 0:
        return api_error("kamar_id wajib berupa bilangan bulat > 0.", 400)
    if durasi_raw is None:
        durasi_jam = 168
    elif not is_valid_int(durasi_raw) or durasi_raw < 1 or durasi_raw > MAX_DURASI_TOKEN_JAM:
        return api_error(f"durasi_jam harus bilangan bulat antara 1 sampai {MAX_DURASI_TOKEN_JAM}.", 400)
    else:
        durasi_jam = durasi_raw

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                hasil, pesan, code = buat_token_kamar(
                    cur, kamar_id, session["user_id"], durasi_jam
                )
        if code >= 400:
            return api_error(pesan, code)
        return api_ok(hasil, pesan, 201)
    except Exception:
        app.logger.exception("Kesalahan API buat token")
        return api_error("Gagal membuat token registrasi.", 500)


@app.route("/api/admin/keluhan", methods=["GET"])
@api_admin_required
def api_admin_list_keluhan():
    status_filter = request.args.get("status", "").strip().lower()
    if status_filter and status_filter not in TRANSISI_STATUS_KELUHAN:
        return api_error("Filter status tidak valid.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if status_filter:
                    cur.execute(
                        """
                        SELECT kl.id, kl.pengguna_id, p.nama_lengkap AS nama_penghuni,
                               km.nomor_kamar, kl.judul, kl.kategori, kl.isi_keluhan,
                               kl.status, kl.foto1, kl.foto2, kl.foto3,
                               kl.catatan_admin, kl.dibuat_pada, kl.selesai_pada
                        FROM keluhan kl
                        JOIN pengguna p ON kl.pengguna_id = p.id
                        JOIN kamar km ON p.kamar_id = km.id
                        WHERE kl.status = %s
                        ORDER BY kl.id DESC
                        """,
                        (status_filter,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT kl.id, kl.pengguna_id, p.nama_lengkap AS nama_penghuni,
                               km.nomor_kamar, kl.judul, kl.kategori, kl.isi_keluhan,
                               kl.status, kl.foto1, kl.foto2, kl.foto3,
                               kl.catatan_admin, kl.dibuat_pada, kl.selesai_pada
                        FROM keluhan kl
                        JOIN pengguna p ON kl.pengguna_id = p.id
                        JOIN kamar km ON p.kamar_id = km.id
                        ORDER BY kl.id DESC
                        """
                    )
                data = cur.fetchall()
        return api_ok(data, "Daftar keluhan berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API admin list keluhan")
        return api_error("Gagal mengambil daftar keluhan.", 500)


@app.route("/api/admin/keluhan/<int:keluhan_id>", methods=["PATCH"])
@api_admin_required
def api_admin_update_keluhan(keluhan_id):
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    status_baru = str(data.get("status") or "").strip().lower()
    catatan_admin = str(data.get("catatan_admin") or "").strip()

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id, pengguna_id, judul, status FROM keluhan WHERE id = %s FOR UPDATE",
                    (keluhan_id,),
                )
                keluhan = cur.fetchone()
                if not keluhan:
                    return api_error("Keluhan tidak ditemukan.", 404)

                status_lama = keluhan["status"]
                if status_lama == "selesai":
                    return api_error("Keluhan sudah Selesai dan tidak dapat diubah lagi.", 409)
                if status_baru not in TRANSISI_STATUS_KELUHAN.get(status_lama, set()):
                    return api_error(
                        "Transisi status tidak valid. Urutan wajib: belum_diperbaiki -> proses -> selesai.",
                        400,
                    )

                cur.execute(
                    """
                    UPDATE keluhan
                    SET status = %s,
                        catatan_admin = COALESCE(%s, catatan_admin),
                        admin_id = %s,
                        selesai_pada = CASE
                            WHEN %s = 'selesai' THEN COALESCE(selesai_pada, NOW())
                            ELSE NULL
                        END
                    WHERE id = %s
                    RETURNING id, status, catatan_admin, selesai_pada
                    """,
                    (status_baru, catatan_admin or None, session["user_id"], status_baru, keluhan_id),
                )
                hasil = cur.fetchone()

                label = LABEL_STATUS_KELUHAN.get(status_baru, status_baru)
                judul_teks = keluhan["judul"] or f"#{keluhan_id}"
                pesan_inbox = f"Status keluhan '{judul_teks}' diperbarui menjadi {label}."
                if catatan_admin:
                    pesan_inbox += f" Catatan Admin: {catatan_admin}"
                tambah_inbox(
                    cur, keluhan["pengguna_id"], "keluhan", pesan_inbox, keluhan_id=keluhan_id
                )
                hasil["inbox_created"] = True
        return api_ok(hasil, "Status keluhan diperbarui dan balasan dikirim ke Inbox.")
    except Exception:
        app.logger.exception("Kesalahan API update keluhan")
        return api_error("Gagal memperbarui keluhan.", 500)


@app.route("/api/admin/pembayaran", methods=["GET"])
@api_admin_required
def api_admin_list_pembayaran():
    status_filter = request.args.get("status", "").strip().lower()
    if status_filter and status_filter not in STATUS_PEMBAYARAN_VALID:
        return api_error("Filter status harus diproses, diterima, atau ditolak.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if status_filter:
                    cur.execute(
                        """
                        SELECT pb.id, pb.pengguna_id, pg.nama_lengkap AS nama_penghuni,
                               km.nomor_kamar, pb.jumlah::int AS jumlah,
                               pb.tanggal_pembayaran, pb.metode_pembayaran,
                               pb.status, pb.bukti_pembayaran, pb.periode_bulan,
                               pb.alasan_penolakan, pb.diverifikasi_pada
                        FROM pembayaran pb
                        JOIN pengguna pg ON pb.pengguna_id = pg.id
                        JOIN kamar km ON pg.kamar_id = km.id
                        WHERE pb.status = %s
                        ORDER BY pb.id DESC
                        """,
                        (status_filter,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT pb.id, pb.pengguna_id, pg.nama_lengkap AS nama_penghuni,
                               km.nomor_kamar, pb.jumlah::int AS jumlah,
                               pb.tanggal_pembayaran, pb.metode_pembayaran,
                               pb.status, pb.bukti_pembayaran, pb.periode_bulan,
                               pb.alasan_penolakan, pb.diverifikasi_pada
                        FROM pembayaran pb
                        JOIN pengguna pg ON pb.pengguna_id = pg.id
                        JOIN kamar km ON pg.kamar_id = km.id
                        ORDER BY pb.id DESC
                        """
                    )
                data = cur.fetchall()
        return api_ok(data, "Daftar pembayaran berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API admin list pembayaran")
        return api_error("Gagal mengambil daftar pembayaran.", 500)


@app.route("/api/admin/pembayaran/tunai", methods=["POST"])
@api_admin_required
def api_admin_catat_pembayaran_tunai():
    pengguna_id = request.form.get("pengguna_id", "").strip()
    periode_bulan = request.form.get("periode_bulan", "").strip()
    bukti_file = request.files.get("bukti_pembayaran")

    if not pengguna_id.isdigit() or not periode_bulan:
        return api_error("pengguna_id dan periode_bulan wajib diisi.", 400)

    try:
        tanggal_periode = parse_periode_bulan(periode_bulan)
    except ValueError:
        return api_error("Format periode_bulan tidak valid (gunakan YYYY-MM).", 400)

    folder_bukti = os.path.join(app.root_path, "static", "uploads", "pembayaran")
    nama_bukti, err_upload = simpan_gambar_upload(bukti_file, folder_bukti)
    if err_upload:
        return api_error(f"Foto bukti pembayaran tunai wajib diunggah. ({err_upload})", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                hasil, pesan, code = proses_pembayaran_tunai(
                    cur, int(pengguna_id), tanggal_periode, nama_bukti, session["user_id"]
                )
        if code >= 400 or not hasil:
            hapus_gambar_upload(folder_bukti, nama_bukti)
            return api_error(pesan, code)
        hasil["inbox_created"] = True
        return api_ok(hasil, pesan, 201)
    except Exception as e:
        hapus_gambar_upload(folder_bukti, nama_bukti)
        app.logger.exception("Kesalahan API catat pembayaran tunai")
        if getattr(e, "sqlstate", None) == "23505":
            return api_error("Pembayaran untuk periode tersebut sudah ada.", 409)
        return api_error("Gagal mencatat pembayaran tunai.", 500)


@app.route("/api/admin/pembayaran/<int:pembayaran_id>", methods=["PATCH"])
@api_admin_required
def api_admin_verifikasi_pembayaran(pembayaran_id):
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    status_baru = str(data.get("status") or "").strip().lower()
    alasan_penolakan = str(data.get("alasan_penolakan") or "").strip()

    if status_baru not in ("diterima", "ditolak"):
        return api_error("Status verifikasi harus 'diterima' atau 'ditolak'.", 400)
    if status_baru == "ditolak" and not alasan_penolakan:
        return api_error("alasan_penolakan wajib diisi saat menolak pembayaran.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT pb.id, pb.pengguna_id, pb.periode_bulan, pb.status, pg.status_akun
                    FROM pembayaran pb
                    JOIN pengguna pg ON pb.pengguna_id = pg.id
                    WHERE pb.id = %s
                    FOR UPDATE OF pb, pg
                    """,
                    (pembayaran_id,),
                )
                pb = cur.fetchone()
                if not pb:
                    return api_error("Data pembayaran tidak ditemukan.", 404)
                if pb["status_akun"] == "nonaktif":
                    return api_error("Akun penghuni sudah nonaktif, verifikasi tidak dapat diproses.", 409)
                if pb["status"] != "diproses":
                    return api_error("Hanya pembayaran berstatus 'diproses' yang dapat diverifikasi.", 409)

                periode_teks = format_bulan_id(pb["periode_bulan"])
                if status_baru == "diterima":
                    cur.execute(
                        """
                        UPDATE pembayaran
                        SET status = 'diterima', alasan_penolakan = NULL,
                            diverifikasi_pada = NOW(), admin_id = %s
                        WHERE id = %s
                        RETURNING id, status, diverifikasi_pada
                        """,
                        (session["user_id"], pembayaran_id),
                    )
                    hasil = cur.fetchone()
                    cur.execute(
                        """
                        UPDATE pengguna
                        SET tanggal_jatuh_tempo = (tanggal_jatuh_tempo + INTERVAL '1 month')::date
                        WHERE id = %s
                        RETURNING tanggal_jatuh_tempo
                        """,
                        (pb["pengguna_id"],),
                    )
                    jt_baru = cur.fetchone()["tanggal_jatuh_tempo"]
                    hasil["tanggal_jatuh_tempo_baru"] = jt_baru
                    tambah_inbox(
                        cur,
                        pb["pengguna_id"],
                        "pembayaran",
                        f"Pembayaran periode {periode_teks} telah Diterima. Jatuh tempo diperpanjang hingga {jt_baru.strftime('%d-%m-%Y')}.",
                        pembayaran_id=pembayaran_id,
                    )
                else:
                    cur.execute(
                        """
                        UPDATE pembayaran
                        SET status = 'ditolak', alasan_penolakan = %s,
                            diverifikasi_pada = NOW(), admin_id = %s
                        WHERE id = %s
                        RETURNING id, status, alasan_penolakan, diverifikasi_pada
                        """,
                        (alasan_penolakan, session["user_id"], pembayaran_id),
                    )
                    hasil = cur.fetchone()
                    tambah_inbox(
                        cur,
                        pb["pengguna_id"],
                        "pembayaran",
                        f"Pembayaran periode {periode_teks} Ditolak. Alasan: {alasan_penolakan}. Silakan unggah ulang bukti bayar.",
                        pembayaran_id=pembayaran_id,
                    )
                hasil["inbox_created"] = True
        return api_ok(hasil, f"Pembayaran berhasil diubah menjadi '{status_baru}'.")
    except Exception:
        app.logger.exception("Kesalahan API verifikasi pembayaran")
        return api_error("Gagal memverifikasi pembayaran.", 500)


@app.route("/api/admin/penghuni", methods=["GET"])
@api_admin_required
def api_admin_list_penghuni():
    status_filter = request.args.get("status_akun", "").strip().lower()
    if status_filter and status_filter not in STATUS_AKUN_VALID:
        return api_error("Filter status_akun harus aktif, pengajuan_keluar, atau nonaktif.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                if status_filter:
                    cur.execute(
                        """
                        SELECT pg.id, pg.nama_lengkap, pg.no_hp, km.nomor_kamar,
                               pg.tanggal_mulai_huni, pg.tanggal_jatuh_tempo,
                               (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                               pg.status_akun, pg.alasan_keluar
                        FROM pengguna pg
                        JOIN kamar km ON pg.kamar_id = km.id
                        WHERE pg.status_akun = %s
                        ORDER BY km.nomor_kamar ASC, pg.id DESC
                        """,
                        (status_filter,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT pg.id, pg.nama_lengkap, pg.no_hp, km.nomor_kamar,
                               pg.tanggal_mulai_huni, pg.tanggal_jatuh_tempo,
                               (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                               pg.status_akun, pg.alasan_keluar
                        FROM pengguna pg
                        JOIN kamar km ON pg.kamar_id = km.id
                        ORDER BY
                            CASE pg.status_akun
                                WHEN 'pengajuan_keluar' THEN 1
                                WHEN 'aktif' THEN 2
                                ELSE 3
                            END,
                            km.nomor_kamar ASC
                        """
                    )
                data = cur.fetchall()
        return api_ok(data, "Daftar penghuni berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API list penghuni")
        return api_error("Gagal mengambil daftar penghuni.", 500)


@app.route("/api/admin/keluar-kos", methods=["GET"])
@api_admin_required
def api_admin_list_keluar_kos():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT pg.id, pg.nama_lengkap, pg.no_hp, km.nomor_kamar,
                           pg.status_akun, pg.alasan_keluar,
                           pg.tanggal_mulai_huni, pg.tanggal_jatuh_tempo,
                           (pg.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari
                    FROM pengguna pg
                    JOIN kamar km ON pg.kamar_id = km.id
                    WHERE pg.status_akun = 'pengajuan_keluar'
                    ORDER BY pg.id DESC
                    """
                )
                data = cur.fetchall()
        return api_ok(data, "Daftar pengajuan keluar kos berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API list keluar kos")
        return api_error("Gagal mengambil daftar pengajuan keluar kos.", 500)


@app.route("/api/admin/keluar-kos/<int:pengguna_id>", methods=["PATCH"])
@api_admin_required
def api_admin_proses_keluar_kos(pengguna_id):
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    aksi = str(data.get("aksi") or "").strip().lower()
    pesan_inbox = str(data.get("pesan_inbox") or "").strip()

    if aksi not in ("setujui", "tolak"):
        return api_error("Nilai aksi harus 'setujui' atau 'tolak'.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT id, kamar_id, status_akun FROM pengguna WHERE id = %s FOR UPDATE",
                    (pengguna_id,),
                )
                pg = cur.fetchone()
                if not pg:
                    return api_error("Akun penghuni tidak ditemukan.", 404)
                if pg["status_akun"] == "nonaktif":
                    return api_error("Akun penghuni sudah dinonaktifkan sebelumnya.", 409)

                if aksi == "setujui":
                    cur.execute(
                        "UPDATE pengguna SET status_akun = 'nonaktif' WHERE id = %s",
                        (pengguna_id,),
                    )
                    cur.execute(
                        "UPDATE kamar SET status = 'kosong' WHERE id = %s",
                        (pg["kamar_id"],),
                    )
                    teks = pesan_inbox or (
                        "Pengajuan keluar kos disetujui. Akun dinonaktifkan dan kamar kembali kosong."
                    )
                    tambah_inbox(cur, pengguna_id, "keluar_kos", teks)
                    return api_ok(
                        {"pengguna_id": pengguna_id, "status_akun": "nonaktif", "status_kamar": "kosong"},
                        "Akun berhasil dinonaktifkan dan status kamar dikembalikan menjadi kosong.",
                    )

                if pg["status_akun"] != "pengajuan_keluar":
                    return api_error("Akun tidak sedang mengajukan keluar kos.", 409)

                cur.execute(
                    """
                    UPDATE pengguna
                    SET status_akun = 'aktif', alasan_keluar = NULL
                    WHERE id = %s
                    """,
                    (pengguna_id,),
                )
                teks = pesan_inbox or "Pengajuan keluar kos ditolak. Akun Anda tetap aktif."
                tambah_inbox(cur, pengguna_id, "keluar_kos", teks)
                return api_ok(
                    {"pengguna_id": pengguna_id, "status_akun": "aktif", "alasan_keluar": None},
                    "Pengajuan keluar kos ditolak.",
                )
    except Exception:
        app.logger.exception("Kesalahan API proses keluar kos")
        return api_error("Gagal memproses pengajuan keluar kos.", 500)


# --- C. USER API (TERISOLASI PER pengguna_id) ---
@app.route("/api/user/dashboard", methods=["GET"])
@api_user_required
def api_user_dashboard():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT p.id, p.nama_lengkap, p.no_hp,
                           k.nomor_kamar, k.harga::int AS harga, k.fasilitas,
                           p.tanggal_mulai_huni, p.tanggal_jatuh_tempo,
                           (p.tanggal_jatuh_tempo - CURRENT_DATE) AS sisa_hari,
                           p.status_akun, p.alasan_keluar
                    FROM pengguna p
                    JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                hunian = cur.fetchone()
                if not hunian:
                    return api_error("Data penghuni tidak ditemukan.", 404)

                pengingat = sinkronkan_pengingat_inbox(
                    cur, session["user_id"], hunian["tanggal_jatuh_tempo"]
                )
                cur.execute(
                    "SELECT COUNT(*) AS total FROM inbox WHERE pengguna_id = %s AND dibaca = FALSE",
                    (session["user_id"],),
                )
                unread_inbox = cur.fetchone()["total"]
                cur.execute(
                    """
                    SELECT COUNT(*) AS total FROM keluhan
                    WHERE pengguna_id = %s AND status IN ('belum_diperbaiki', 'proses')
                    """,
                    (session["user_id"],),
                )
                keluhan_aktif = cur.fetchone()["total"]
                cur.execute(
                    """
                    SELECT id, status, periode_bulan, jumlah::int AS jumlah
                    FROM pembayaran WHERE pengguna_id = %s ORDER BY id DESC LIMIT 1
                    """,
                    (session["user_id"],),
                )
                pembayaran_terakhir = cur.fetchone()

        return api_ok({
            "hunian": hunian,
            "pengingat": pengingat,
            "inbox_belum_dibaca": unread_inbox,
            "keluhan_aktif": keluhan_aktif,
            "pembayaran_terakhir": pembayaran_terakhir,
        }, "Ringkasan Dashboard User berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API user dashboard")
        return api_error("Gagal memuat dashboard penghuni.", 500)


@app.route("/api/user/inbox", methods=["GET"])
@api_user_required
def api_user_inbox():
    kategori = request.args.get("kategori", "").strip().lower()
    if kategori and kategori not in KATEGORI_INBOX_VALID:
        return api_error("Filter kategori Inbox tidak valid.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    "SELECT tanggal_jatuh_tempo FROM pengguna WHERE id = %s",
                    (session["user_id"],),
                )
                row = cur.fetchone()
                if row and row["tanggal_jatuh_tempo"]:
                    sinkronkan_pengingat_inbox(cur, session["user_id"], row["tanggal_jatuh_tempo"])

                if kategori:
                    cur.execute(
                        """
                        SELECT id, kategori, keluhan_id, pembayaran_id,
                               pesan, kunci_pengingat, dibaca, dibuat_pada
                        FROM inbox
                        WHERE pengguna_id = %s AND kategori = %s
                        ORDER BY id DESC
                        """,
                        (session["user_id"], kategori),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, kategori, keluhan_id, pembayaran_id,
                               pesan, kunci_pengingat, dibaca, dibuat_pada
                        FROM inbox
                        WHERE pengguna_id = %s
                        ORDER BY id DESC
                        """,
                        (session["user_id"],),
                    )
                pesan = cur.fetchall()
                unread_count = sum(1 for p in pesan if not p["dibaca"])
        return api_ok({"unread_count": unread_count, "items": pesan}, "Inbox berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API user inbox")
        return api_error("Gagal mengambil pesan Inbox.", 500)


@app.route("/api/user/inbox/<int:inbox_id>/baca", methods=["PATCH"])
@api_user_required
def api_user_inbox_baca(inbox_id):
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute("SELECT pengguna_id FROM inbox WHERE id = %s", (inbox_id,))
                row = cur.fetchone()
                if not row:
                    return api_error("Pesan Inbox tidak ditemukan.", 404)
                if row["pengguna_id"] != session["user_id"]:
                    return api_error("Akses ditolak. Pesan ini bukan milik Anda.", 403)

                cur.execute(
                    "UPDATE inbox SET dibaca = TRUE WHERE id = %s RETURNING id, dibaca",
                    (inbox_id,),
                )
                hasil = cur.fetchone()
        return api_ok(hasil, "Pesan ditandai sudah dibaca.")
    except Exception:
        app.logger.exception("Kesalahan API inbox baca")
        return api_error("Gagal memperbarui status pesan.", 500)


@app.route("/api/user/keluhan", methods=["GET"])
@api_user_required
def api_user_list_keluhan():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, judul, kategori, isi_keluhan, status,
                           foto1, foto2, foto3, catatan_admin, dibuat_pada, selesai_pada
                    FROM keluhan
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    """,
                    (session["user_id"],),
                )
                data = cur.fetchall()
        return api_ok(data, "Riwayat keluhan berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API user list keluhan")
        return api_error("Gagal mengambil riwayat keluhan.", 500)


@app.route("/api/user/keluhan", methods=["POST"])
@api_user_required
def api_user_tambah_keluhan():
    judul = request.form.get("judul", "").strip()
    kategori = request.form.get("kategori", "").strip()
    isi_keluhan = request.form.get("isi_keluhan", "").strip()
    daftar_file = request.files.getlist("foto")

    if not judul or not isi_keluhan:
        return api_error("judul dan isi_keluhan wajib diisi.", 400)
    if len(judul) > 100:
        return api_error("Judul keluhan maksimal 100 karakter.", 400)
    if len(kategori) > 50:
        return api_error("Kategori keluhan maksimal 50 karakter.", 400)

    folder_upload = os.path.join(app.root_path, "static", "uploads", "keluhan")
    nama_foto, err_file = simpan_gambar_valid(daftar_file, folder_upload, max_files=3)
    if err_file:
        return api_error(err_file, 400)

    foto1 = nama_foto[0] if len(nama_foto) > 0 else None
    foto2 = nama_foto[1] if len(nama_foto) > 1 else None
    foto3 = nama_foto[2] if len(nama_foto) > 2 else None

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    INSERT INTO keluhan (
                        pengguna_id, judul, kategori, isi_keluhan,
                        foto1, foto2, foto3, status
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'belum_diperbaiki')
                    RETURNING id, judul, kategori, isi_keluhan, status,
                              foto1, foto2, foto3, dibuat_pada
                    """,
                    (
                        session["user_id"],
                        judul,
                        kategori or None,
                        isi_keluhan,
                        foto1,
                        foto2,
                        foto3,
                    ),
                )
                hasil = cur.fetchone()
                tambah_inbox(
                    cur,
                    session["user_id"],
                    "keluhan",
                    f"Keluhan '{judul}' telah diterima dengan status Belum Diperbaiki.",
                    keluhan_id=hasil["id"],
                )
        return api_ok(hasil, "Keluhan berhasil dikirim dan masuk ke Inbox.", 201)
    except Exception:
        hapus_file_upload(nama_foto, folder_upload)
        app.logger.exception("Kesalahan API tambah keluhan")
        return api_error("Gagal menyimpan keluhan.", 500)


@app.route("/api/user/pembayaran", methods=["GET"])
@api_user_required
def api_user_list_pembayaran():
    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT id, jumlah::int AS jumlah, tanggal_pembayaran,
                           metode_pembayaran, status, bukti_pembayaran,
                           periode_bulan, alasan_penolakan, diverifikasi_pada
                    FROM pembayaran
                    WHERE pengguna_id = %s
                    ORDER BY id DESC
                    """,
                    (session["user_id"],),
                )
                data = cur.fetchall()
        return api_ok(data, "Riwayat pembayaran berhasil diambil.")
    except Exception:
        app.logger.exception("Kesalahan API user list pembayaran")
        return api_error("Gagal mengambil riwayat pembayaran.", 500)


@app.route("/api/user/pembayaran", methods=["POST"])
@api_user_required
def api_user_tambah_pembayaran():
    periode_raw = request.form.get("periode_bulan", "").strip()
    metode = request.form.get("metode_pembayaran", "non-tunai").strip().lower()
    bukti_file = request.files.get("bukti_pembayaran")

    if not periode_raw:
        return api_error("periode_bulan wajib diisi (format YYYY-MM).", 400)
    if metode not in METODE_PEMBAYARAN_VALID:
        return api_error("metode_pembayaran harus 'tunai' atau 'non-tunai'.", 400)

    try:
        tanggal_periode = parse_periode_bulan(periode_raw)
    except ValueError:
        return api_error("Format periode_bulan tidak valid (gunakan YYYY-MM).", 400)

    folder_bukti = os.path.join(app.root_path, "static", "uploads", "pembayaran")
    nama_bukti, err_upload = simpan_gambar_upload(bukti_file, folder_bukti)
    if err_upload:
        return api_error(err_upload, 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """
                    SELECT k.harga::int AS harga
                    FROM pengguna p JOIN kamar k ON p.kamar_id = k.id
                    WHERE p.id = %s
                    """,
                    (session["user_id"],),
                )
                penghuni = cur.fetchone()
                if not penghuni:
                    hapus_gambar_upload(folder_bukti, nama_bukti)
                    return api_error("Data hunian tidak ditemukan.", 404)

                cur.execute(
                    """
                    SELECT id FROM pembayaran
                    WHERE pengguna_id = %s AND periode_bulan = %s
                      AND status IN ('diproses', 'diterima')
                    """,
                    (session["user_id"], tanggal_periode),
                )
                if cur.fetchone():
                    hapus_gambar_upload(folder_bukti, nama_bukti)
                    return api_error(
                        "Pembayaran periode ini sedang diproses atau sudah diterima.",
                        409,
                    )

                cur.execute(
                    """
                    INSERT INTO pembayaran (
                        pengguna_id, jumlah, metode_pembayaran, status,
                        bukti_pembayaran, periode_bulan
                    )
                    VALUES (%s, %s, %s, 'diproses', %s, %s)
                    RETURNING id, jumlah::int AS jumlah, metode_pembayaran,
                              status, bukti_pembayaran, periode_bulan, tanggal_pembayaran
                    """,
                    (session["user_id"], penghuni["harga"], metode, nama_bukti, tanggal_periode),
                )
                hasil = cur.fetchone()
                tambah_inbox(
                    cur,
                    session["user_id"],
                    "pembayaran",
                    f"Bukti pembayaran periode {format_bulan_id(tanggal_periode)} telah diunggah dengan status Diproses.",
                    pembayaran_id=hasil["id"],
                )
        return api_ok(hasil, "Bukti pembayaran berhasil diunggah.", 201)
    except Exception as e:
        hapus_gambar_upload(folder_bukti, nama_bukti)
        app.logger.exception("Kesalahan API tambah pembayaran")
        if getattr(e, "sqlstate", None) == "23505":
            return api_error("Pembayaran untuk periode tersebut sudah ada.", 409)
        return api_error("Gagal menyimpan pembayaran.", 500)


@app.route("/api/user/keluar-kos", methods=["POST"])
@api_user_required
def api_user_keluar_kos():
    data, err_json = get_json_object()
    if err_json:
        return api_error(err_json, 400)

    alasan = str(data.get("alasan_keluar") or "").strip()
    if not alasan:
        return api_error("alasan_keluar wajib diisi.", 400)

    try:
        with get_db_connection() as connection:
            with connection.cursor() as cur:
                cur.execute(
                    """
                    UPDATE pengguna
                    SET status_akun = 'pengajuan_keluar', alasan_keluar = %s
                    WHERE id = %s AND status_akun = 'aktif'
                    """,
                    (alasan, session["user_id"]),
                )
                if cur.rowcount == 0:
                    return api_error(
                        "Pengajuan keluar kos sudah dikirim sebelumnya atau akun tidak aktif.",
                        409,
                    )
                tambah_inbox(
                    cur,
                    session["user_id"],
                    "keluar_kos",
                    "Pengajuan keluar kos Anda telah dikirim dan menunggu konfirmasi Admin.",
                )
        return api_ok(
            {"status_akun": "pengajuan_keluar", "alasan_keluar": alasan},
            "Pengajuan keluar kos berhasil dikirim.",
            201,
        )
    except Exception:
        app.logger.exception("Kesalahan API keluar kos")
        return api_error("Gagal mengirim pengajuan keluar kos.", 500)