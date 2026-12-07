"""Модуль учёта абонентов"""
import logging

from sqlalchemy import func, or_

from errors import LibraryError
from models import ROLE_READER, Account, User, WaitingRequest, db

logger = logging.getLogger(__name__) #инициализация логгера, чтобы, собственно, иметь возможность централизованно писать логи


def list_readers():
    return User.query.filter_by(role=ROLE_READER).order_by(User.full_name).all()


def get_reader(reader_id):
    reader = db.session.get(User, reader_id) if reader_id else None
    if reader is None or reader.role != ROLE_READER:
        raise LibraryError("Абонент не найден")
    return reader


def find_reader(text):
    """Абонент по email или ФИО (целиком). None, если такого нет"""
    text = text.strip().lower()
    return User.query.filter(
        User.role == ROLE_READER, or_(User.email == text, func.lower(User.full_name) == text)
    ).first()


def create_reader(full_name, address, phone, email, password):
    """Регистрирует абонента вместе с учётной записью для личного кабинета"""
    if not password:
        raise LibraryError("Укажите пароль")
    full_name, address, phone, email = _prepare_fields(full_name, address, phone, email)

    reader = User(full_name=full_name, address=address, phone=phone, email=email, role=ROLE_READER)
    reader.account = Account()
    reader.account.set_password(password)
    db.session.add(reader)
    db.session.commit()
    logger.info("Добавлен абонент id=%s %s", reader.id, full_name)
    return reader


def update_reader(reader_id, full_name, address, phone, email):
    """Меняет сведения об абоненте"""
    reader = get_reader(reader_id)
    full_name, address, phone, email = _prepare_fields(full_name, address, phone, email, reader.id)

    reader.full_name = full_name
    reader.address = address
    reader.phone = phone
    reader.email = email
    db.session.commit()
    logger.info("Изменены сведения об абоненте id=%s", reader.id)


def delete_reader(reader_id):
    """Удаляет абонента, если у него нет истории выдач и заявок"""
    reader = get_reader(reader_id)
    has_requests = WaitingRequest.query.filter_by(reader_id=reader.id).first() is not None
    if reader.loans or has_requests:
        raise LibraryError("Нельзя удалить абонента: у него есть история выдач или заявок")
    db.session.delete(reader)
    db.session.commit()
    logger.info("Удалён абонент id=%s", reader_id)


def _prepare_fields(full_name, address, phone, email, reader_id=None):
    """Убирает лишние пробелы и проверяет поля абонента. Возвращает очищенные значения"""
    full_name, address, phone = full_name.strip(), address.strip(), phone.strip()
    email = email.strip().lower()
    
    if not (full_name and address and phone and email):
        raise LibraryError("Заполните ФИО, адрес, телефон и email")
    if User.query.filter(User.email == email, User.id != reader_id).first():
        raise LibraryError("Пользователь с таким email уже существует")
        
    return full_name, address, phone, email #возможно имело бы смысл оформить в какой-нибудь объект
