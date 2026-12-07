"""Точка входа: создание приложения Flask"""
import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler

import click
from flask import Flask
from flask_wtf import CSRFProtect

from config import Config
from errors import register_error_handlers
from models import COPY_AVAILABLE, COPY_ISSUED, COPY_RESERVED, COPY_WRITTEN_OFF, LOAN_RESERVED, ROLE_LIBRARIAN, Account, User, db
from routes import admin, auth, catalog, librarian, reader

logger = logging.getLogger(__name__)


def setup_logging(log_file):
    """Пишет лог в консоль и в файл с ротацией"""
    os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"),
        ],
    )


def format_date(value):
    """Фильтр шаблонов: 31.12.2026, 31.12.2026 14:05 или прочерк для пустого значения"""
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    return value.strftime("%d.%m.%Y")

def create_app():
    #Создаём приложение
    app = Flask(__name__)
    app.config.from_object(Config)

    setup_logging(app.config["LOG_FILE"]) #устанавливаем логгирование
    db.init_app(app)
    
    CSRFProtect(app) #подгружаем csrf
    register_error_handlers(app) #ставим обработчики ошибок
    
    #Глобальное окружение jinja (рендера веб-страниц)
    app.jinja_env.filters["fmt"] = format_date #даём веб-страницам возможность рендерить даты
    app.jinja_env.globals.update(
        LOAN_RESERVED=LOAN_RESERVED, #чтобы в librarian/loans.html можно было проверить статус
        current_year=lambda: datetime.now().year, #для футера в base.html
        COPY_AVAILABLE=COPY_AVAILABLE, #чтобы в book.html можно было проверить статус книги
        COPY_RESERVED=COPY_RESERVED, #эти три статуса нужны для табличного вида каталога (catalog.html)
        COPY_ISSUED=COPY_ISSUED,
        COPY_WRITTEN_OFF=COPY_WRITTEN_OFF,
    )
    
    #регистрируем чертежи
    #см https://flask-russian-docs.readthedocs.io/ru/latest/blueprints.html
    app.register_blueprint(auth.bp)
    app.register_blueprint(catalog.bp)
    app.register_blueprint(reader.bp)
    app.register_blueprint(librarian.bp)
    app.register_blueprint(admin.bp)
    return app

if __name__ == "__main__":
    print("Запусти через python -m flask run --debug")