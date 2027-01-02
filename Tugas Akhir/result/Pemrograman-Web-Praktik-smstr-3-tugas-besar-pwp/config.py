import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")
    DB_HOST = os.environ.get("DB_HOST", "localhost")
    DB_PORT = int(os.environ.get("DB_PORT", 5432))
    DB_NAME = os.environ.get("DB_NAME", "db_kost")
    DB_USER = os.environ.get("DB_USER", "postgres")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "Alcaw061124##")
    NOMOR_WA_ADMIN = os.environ.get("NOMOR_WA_ADMIN", "6281234567890")
    LINK_MAPS = os.environ.get("LINK_MAPS", "https://maps.google.com")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB total untuk maks. 3 foto keluhan