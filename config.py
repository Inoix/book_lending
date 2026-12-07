"""Настройки приложения. Значения можно переопределить переменными окружения"""
import os

from dotenv import load_dotenv

load_dotenv()  #читает .env из папки проекта, не перезаписывая уже заданные переменные окружения


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/library"
    )
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  #лимит на загружаемую обложку, чтобы в теории библиотекарь не мог перегрузить сервер загрузив вместо обложки образ диска GTA 6 на 200 гигабайт, поменяв .zip на .png (в байтах (5 * 1024 * 1024 = 5 МБ))
    LOAN_DAYS = int(os.environ.get("LOAN_DAYS", 14))  #на сколько дней выдаётся книга
    LOG_FILE = os.environ.get("LOG_FILE", "logs/library.log")
