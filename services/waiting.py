"""Модуль заявок на ожидание"""
from errors import LibraryError
from models import ACTIVE_REQUEST_STATUSES, REQUEST_NOTIFIED, REQUEST_WAITING, WaitingRequest, db
from services import catalog, clients, notifier

import logging
logger = logging.getLogger(__name__)


def create_request(reader_id, book_id):
    """Создаёт заявку на ожидание книги, у которой нет свободных экземпляров"""
    reader = clients.get_reader(reader_id)
    book = catalog.get_book(book_id, lock=True)  # чтобы возврат не прошёл между проверкой и добавлением заявки
    if book.available_copies():
        raise LibraryError("Книга есть в наличии, заявка не нужна")
    if book.id in get_active_book_ids(reader):
        raise LibraryError("Заявка на эту книгу уже создана")

    waiting_request = WaitingRequest(reader=reader, book=book)
    db.session.add(waiting_request)
    db.session.commit()
    logger.info("Заявка на ожидание id=%s: абонент id=%s, книга id=%s", waiting_request.id, reader.id, book.id)
    return waiting_request


def get_active_requests():
    """Заявки, которые ещё не выполнены, в порядке подачи"""
    return (
        WaitingRequest.query.filter(WaitingRequest.status.in_(ACTIVE_REQUEST_STATUSES))
        .order_by(WaitingRequest.id)
        .all()
    )


def get_active_book_ids(reader):
    """Номера книг, на которые у абонента есть невыполненная заявка"""
    return {r.book_id for r in reader.waiting_requests if r.status in ACTIVE_REQUEST_STATUSES}


def close_requests(reader, book, status):
    """Закрывает заявки абонента на эту книгу (REQUEST_FULFILLED или REQUEST_CANCELLED).

    Commit делает вызывающий код.
    """
    for waiting_request in reader.waiting_requests:
        if waiting_request.book_id == book.id and waiting_request.status in ACTIVE_REQUEST_STATUSES:
            waiting_request.status = status


def notify_next(book):
    """Оповещает первого в очереди абонента, что экземпляр освободился. Возвращает его заявку.

    Если очереди нет, возвращает None. Commit делает вызывающий код.
    """
    waiting_request = (
        WaitingRequest.query.filter_by(book_id=book.id, status=REQUEST_WAITING)
        .order_by(WaitingRequest.id)
        .first()
    )
    if waiting_request is not None:
        notifier.notify_book_available(waiting_request)
        waiting_request.status = REQUEST_NOTIFIED
    return waiting_request
