
import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)


class Config:
    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "dev-secret-key-change-before-production"
    )
    MAIL_ENABLED = os.getenv("MAIL_ENABLED", "true").lower() == "true"
    # TiDB Cloud MySQL connection
    DB_USER = os.getenv("DB_USER", "")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_HOST = os.getenv("DB_HOST", "")
    DB_PORT = os.getenv("DB_PORT", "4000")
    DB_NAME = os.getenv("DB_NAME", "campuscare")

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:"
        f"{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/"
        f"{quote_plus(DB_NAME)}"
    )

    CA_CERT_PATH = os.getenv(
        "CA_CERT_PATH",
        str(BASE_DIR / "certs" / "ca.pem")
    )

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": {
            "ssl": {
                "ca": CA_CERT_PATH
            },
            "ssl_verify_cert": True,
            "ssl_verify_identity": True
        }
    }

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Gmail SMTP
    MAIL_SERVER = "smtp.gmail.com"
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USE_SSL = False

    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "").strip()
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "").strip()
    MAIL_DEFAULT_SENDER = MAIL_USERNAME
    MAIL_TIMEOUT = 20

    PASSWORD_RESET_MAX_AGE = 900
