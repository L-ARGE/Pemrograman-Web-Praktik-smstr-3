import calendar
import os
import secrets
import uuid
from datetime import date
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
MAX_FILE_SIZE_BYTES = 3 * 1024 * 1024  # 3 MB per foto
MAX_KELUHAN_FILES = 3
TOKEN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # untuk hindari 0/O/1/I


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def generate_token_code(length: int = 8) -> str:
    kode = "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(length))
    return f"KOS-{kode}"


def normalisasi_periode_bulan(tgl: date) -> date:
    """Selalu kunci periode pembayaran ke tanggal 1 agar indeks anti-duplikat akurat."""
    return tgl.replace(day=1)


def tambah_satu_bulan(tgl: date) -> date:
    """Menambah 1 bulan kalender dengan aman (mis. 31 Jan -> 28/29 Feb)."""
    tahun = tgl.year + (1 if tgl.month == 12 else 0)
    bulan = 1 if tgl.month == 12 else tgl.month + 1
    hari_maks = calendar.monthrange(tahun, bulan)[1]
    return date(tahun, bulan, min(tgl.day, hari_maks))


def hitung_sisa_hari(tanggal_jatuh_tempo: date, hari_ini: date | None = None) -> int:
    acuan = hari_ini or date.today()
    return (tanggal_jatuh_tempo - acuan).days


def cek_pengingat_jatuh_tempo(
    tanggal_jatuh_tempo: date, hari_ini: date | None = None
) -> tuple[str | None, str | None]:
    """Mengembalikan (label, kunci_pengingat) unik untuk H-7, H-1, atau lewat jatuh tempo."""
    sisa = hitung_sisa_hari(tanggal_jatuh_tempo, hari_ini)
    periode = tanggal_jatuh_tempo.isoformat()

    if sisa < 0:
        return "Terlambat", f"{periode}_OVERDUE"
    if sisa <= 1:
        return "H-1", f"{periode}_H1"
    if sisa <= 7:
        return "H-7", f"{periode}_H7"
    return None, None


def _ambil_ekstensi(filename: str) -> str:
    safe_name = secure_filename(filename or "")
    if "." not in safe_name:
        return ""
    return safe_name.rsplit(".", 1)[1].lower()


def validasi_file_gambar(file_storage) -> str | None:
    """Mengembalikan pesan error jika file tidak valid, atau None jika lolos."""
    if not file_storage or not file_storage.filename:
        return "Berkas gambar belum dipilih."

    ext = _ambil_ekstensi(file_storage.filename)
    if ext not in ALLOWED_EXTENSIONS:
        return "Format file harus JPG, JPEG, PNG, atau WEBP."

    file_storage.stream.seek(0, os.SEEK_END)
    ukuran = file_storage.stream.tell()
    file_storage.stream.seek(0)

    if ukuran == 0:
        return "Berkas gambar kosong."
    if ukuran > MAX_FILE_SIZE_BYTES:
        return "Ukuran setiap foto maksimal 3 MB."
    return None


def simpan_file_gambar(file_storage, upload_dir: str) -> str:
    """Menyimpan file dengan nama UUID unik dan mengembalikan nama file."""
    os.makedirs(upload_dir, exist_ok=True)
    ext = _ambil_ekstensi(file_storage.filename)
    nama_file = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(os.path.join(upload_dir, nama_file))
    return nama_file


def validasi_dan_simpan_keluhan(
    files: list,
    upload_dir: str,
    wajib_minimal_satu: bool = False,
    max_files: int = MAX_KELUHAN_FILES,
) -> tuple[list[str], str | None]:
    """Validasi seluruh foto terlebih dahulu agar tidak ada file yatim jika salah satu gagal."""
    file_valid = [f for f in files if f and f.filename]

    if wajib_minimal_satu and len(file_valid) == 0:
        return [], "Minimal unggah 1 foto bukti keluhan."
    if len(file_valid) > max_files:
        return [], f"Maksimal {max_files} foto per keluhan."

    for f in file_valid:
        err = validasi_file_gambar(f)
        if err:
            return [], err

    nama_tersimpan: list[str] = []
    try:
        for f in file_valid:
            nama_tersimpan.append(simpan_file_gambar(f, upload_dir))
    except OSError:
        hapus_file_upload(nama_tersimpan, upload_dir)
        return [], "Gagal menyimpan berkas gambar ke server."

    return nama_tersimpan, None


def simpan_gambar_valid(
    daftar_file: list,
    folder_upload: str,
    max_files: int = MAX_KELUHAN_FILES,
    wajib_minimal_satu: bool = False,
) -> tuple[list[str], str | None]:
    """Alias sesuai impor routes.py untuk multi-upload foto keluhan."""
    return validasi_dan_simpan_keluhan(
        daftar_file,
        folder_upload,
        wajib_minimal_satu=wajib_minimal_satu,
        max_files=max_files,
    )


def simpan_gambar_upload(bukti_file, folder_bukti: str) -> tuple[str | None, str | None]:
    """Validasi dan simpan 1 file bukti pembayaran; kembalikan (nama_file, error)."""
    err = validasi_file_gambar(bukti_file)
    if err:
        return None, err

    try:
        return simpan_file_gambar(bukti_file, folder_bukti), None
    except OSError:
        return None, "Gagal menyimpan bukti pembayaran ke server."


def hapus_gambar_upload(folder_bukti: str, nama_bukti: str | None) -> None:
    """Menghapus 1 file upload (urutan argumen sesuai pemanggilan routes.py)."""
    if not nama_bukti:
        return
    basename = os.path.basename(nama_bukti)
    if not basename or basename in (".", ".."):
        return
    path = os.path.join(folder_bukti, basename)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


def hapus_file_upload(nama_foto: list[str] | None, folder_upload: str) -> None:
    """Menghapus daftar file upload (urutan argumen sesuai pemanggilan routes.py)."""
    if not nama_foto:
        return
    for nama in nama_foto:
        hapus_gambar_upload(folder_upload, nama)