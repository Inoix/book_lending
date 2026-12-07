"""Каталог книг: поиск и добавление книг."""
import logging
import os
from uuid import uuid4

from flask import current_app
from sqlalchemy import or_

from errors import LibraryError
from models import COPY_AVAILABLE, COPY_WRITTEN_OFF, Book, BookCopy, db

logger = logging.getLogger(__name__)

COVER_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp") #допустимые расширения файлов обложек, в идеале их все нормальзовать до одного конечно


def search_books(text=""):
    """Книги, у которых в названии или у автора есть текст поиска."""
    query = Book.query
    if text:
        pattern = f"%{text}%"
        query = query.filter(or_(Book.title.ilike(pattern), Book.author.ilike(pattern)))
    #если текст пустой то выводим все книги без фильтрации
    return query.order_by(Book.title).all()


def get_book(book_id, lock=False):
    """lock=True блокирует строку книги до конца транзакции (для проверок наличия и очереди)"""
    book = db.session.get(Book, book_id, with_for_update=lock) if book_id else None
    if book is None:
        raise LibraryError("Книга не найдена") #см. обработчик ошибок в app.py
    return book


def add_book(title, author, year, isbn, copies_count, cover_file=None):
    """Добавляет книгу и нужное количество её экземпляров."""
    title, author, isbn = title.strip(), author.strip(), isbn.strip()
    if not (title and author and isbn):
        raise LibraryError("Заполните название, автора и ISBN")
    if year is None or copies_count is None or copies_count < 1:
        raise LibraryError("Год издания и количество экземпляров (не меньше 1) должны быть числами")
    if Book.query.filter_by(isbn=isbn).first():
        raise LibraryError("Книга с таким ISBN уже есть в каталоге")

    book = Book(title=title, author=author, year=year, isbn=isbn, cover=_save_cover(cover_file))
    for _ in range(copies_count):
        book.copies.append(BookCopy())
    db.session.add(book)
    db.session.commit()
    logger.info("Добавлена книга id=%s «%s», экземпляров: %s", book.id, title, copies_count)
    return book


def get_copy(copy_id):
    copy = db.session.get(BookCopy, copy_id, with_for_update=True)  # блокируем: параллельно её могут резервировать
    if copy is None:
        raise LibraryError("Экземпляр не найден")
    return copy


def write_off_copy(copy_id):
    """Списывает доступный экземпляр. Выданный списывается при приёме возврата"""
    copy = get_copy(copy_id)
    if copy.status != COPY_AVAILABLE:
        raise LibraryError("Списать можно только доступный экземпляр. Выданный списывается при приёме возврата")
    copy.status = COPY_WRITTEN_OFF
    db.session.commit()
    logger.info("Списан экземпляр id=%s книги id=%s", copy.id, copy.book_id)
    return copy


def _save_cover(file):
    """Сохраняет загруженную обложку в static/covers. Возвращает имя файла или None, если файла нет"""
    if not file or not file.filename:
        return None
    extension = os.path.splitext(file.filename)[1].lower()
    if extension not in COVER_EXTENSIONS:
        raise LibraryError("Обложка должна быть изображением: jpg, png или webp")
    name = uuid4().hex + extension
    file.save(os.path.join(current_app.static_folder, "covers", name))
    return name
