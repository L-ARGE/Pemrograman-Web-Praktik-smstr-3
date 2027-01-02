from functools import wraps
from flask import current_app, flash, jsonify, redirect, session, url_for
from database import get_db_connection


def _pengguna_masih_aktif() -> tuple[bool, bool]:
    """Mengembalikan (aktif, error_db) berdasarkan status_akun terbaru di database."""
    try:
        with get_db_connection() as connection:
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT status_akun FROM pengguna WHERE id = %s",
                    (session["user_id"],),
                )
                row = cur.fetchone()
        return bool(row and row[0] in ("aktif", "pengajuan_keluar")), False
    except Exception:
        current_app.logger.exception("Gagal memverifikasi status akun pengguna")
        return False, True


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu untuk mengakses halaman ini.", "warning")
            return redirect(url_for("login"))

        if session.get("role") == "user":
            aktif, error_db = _pengguna_masih_aktif()
            if error_db:
                flash("Gagal memverifikasi sesi. Silakan coba lagi.", "danger")
                return redirect(url_for("login"))
            if not aktif:
                session.clear()
                flash("Akun penghuni Anda sudah dinonaktifkan.", "danger")
                return redirect(url_for("login"))

        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "admin":
            flash("Akses ditolak. Halaman ini hanya dapat diakses oleh Admin.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated_function


def user_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "user":
            flash("Akses ditolak. Halaman ini hanya dapat diakses oleh Penghuni Kos.", "danger")
            return redirect(url_for("dashboard"))

        aktif, error_db = _pengguna_masih_aktif()
        if error_db:
            flash("Gagal memverifikasi sesi. Silakan coba lagi.", "danger")
            return redirect(url_for("login"))
        if not aktif:
            session.clear()
            flash("Akun penghuni Anda sudah dinonaktifkan.", "danger")
            return redirect(url_for("login"))

        return f(*args, **kwargs)
    return decorated_function


def api_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "success": False,
                "message": "Silakan login terlebih dahulu.",
                "errors": None,
            }), 401
        return f(*args, **kwargs)
    return decorated_function


def api_admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "success": False,
                "message": "Silakan login terlebih dahulu.",
                "errors": None,
            }), 401
        if session.get("role") != "admin":
            return jsonify({
                "success": False,
                "message": "Akses ditolak. Endpoint ini hanya untuk Admin.",
                "errors": None,
            }), 403
        return f(*args, **kwargs)
    return decorated_function


def api_user_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "success": False,
                "message": "Silakan login terlebih dahulu.",
                "errors": None,
            }), 401
        if session.get("role") != "user":
            return jsonify({
                "success": False,
                "message": "Akses ditolak. Endpoint ini hanya untuk Penghuni Kos.",
                "errors": None,
            }), 403

        aktif, error_db = _pengguna_masih_aktif()
        if error_db:
            return jsonify({
                "success": False,
                "message": "Gagal memverifikasi status akun pada server.",
                "errors": None,
            }), 500
        if not aktif:
            session.clear()
            return jsonify({
                "success": False,
                "message": "Akun penghuni sudah dinonaktifkan atau tidak ditemukan.",
                "errors": None,
            }), 403

        return f(*args, **kwargs)
    return decorated_function