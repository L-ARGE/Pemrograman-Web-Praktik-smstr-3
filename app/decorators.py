from functools import wraps
from flask import session, redirect, url_for, flash, jsonify


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silahkan login terlebih dahulu untuk mengakses halaman ini.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Silahkan login terlebih dahulu.", "warning")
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
            flash("Silahkan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        if session.get("role") != "user":
            flash("Akses ditolak. Halaman ini hanya dapat diakses oleh Penghuni Kos.", "danger")
            return redirect(url_for("dashboard"))
        return f(*args, **kwargs)
    return decorated_function


def api_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({
                "success": False,
                "message": "Silahkan login terlebih dahulu.",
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
                "message": "Silahkan login terlebih dahulu.",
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
                "message": "Silahkan login terlebih dahulu.",
                "errors": None,
            }), 401
        if session.get("role") != "user":
            return jsonify({
                "success": False,
                "message": "Akses ditolak. Endpoint ini hanya untuk Penghuni Kos.",
                "errors": None,
            }), 403
        return f(*args, **kwargs)
    return decorated_function