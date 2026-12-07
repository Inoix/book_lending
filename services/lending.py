"""Модуль выдачи и возврата.

см диаграммы состояний
"""
import logging
from datetime import date

from errors import LibraryError
from models import (
    COPY_AVAILABLE,
    COPY_ISSUED,
    COPY_RESERVED,
    COPY_WRITTEN_OFF,
    
    LOAN_ARCHIVED,
    LOAN_CANCELLED,
    LOAN_ISSUED,
    LOAN_RESERVED,
    REQUEST_CANCELLED,
    REQUEST_FULFILLED,
    BookCopy,
    Loan,
    db,
)
from services import catalog, clients, debts, waiting

logger = logging.getLogger(__name__)


def reserve_book(reader_id, book_id, librarian_id):
    """Резервирует свободный экземпляр книги для абонента"""
    reader = clients.get_reader(reader_id)
    book = catalog.get_book(book_id)
    if debts.has_debts(reader):
        raise LibraryError("У абонента есть просроченные книги, выдача невозможна")
    #блокируем выбранный экземпляр, чтобы два библиотекаря не зарезервировали его одновременно;
    #занятые другой транзакцией экземпляры пропускаем
    copy = (
        BookCopy.query.filter_by(book_id=book.id, status=COPY_AVAILABLE)
        .order_by(BookCopy.id)
        .with_for_update(skip_locked=True)
        .first()
    )
    if copy is None:
        raise LibraryError("Нет свободных экземпляров. Можно создать заявку на ожидание")

    loan = _reserve(copy, reader, librarian_id)
    db.session.commit()
    logger.info("Резерв: выдача id=%s, книга id=%s, абонент id=%s", loan.id, book.id, reader.id)
    return loan


def give_book(loan_id, librarian_id):
    """Библиотекарь отдал зарезервированную книгу абоненту"""
    loan = get_loan(loan_id, LOAN_RESERVED, lock=True)
    loan.status = LOAN_ISSUED
    loan.librarian_id = librarian_id
    loan.issue_date = date.today()
    loan.due_date = debts.calc_due_date(loan.issue_date)
    loan.copy.status = COPY_ISSUED
    waiting.close_requests(loan.reader, loan.book, REQUEST_FULFILLED)
    db.session.commit()
    logger.info("Выдача id=%s: книга id=%s абоненту id=%s до %s", loan.id, loan.book.id, loan.reader.id, loan.due_date)
    return loan


def cancel_reservation(loan_id, librarian_id):
    """Отменяет выдачу до того, как книгу отдали на руки"""
    loan = get_loan(loan_id, LOAN_RESERVED, lock=True)
    loan.status = LOAN_CANCELLED
    waiting.close_requests(loan.reader, loan.book, REQUEST_CANCELLED)
    release_copy(loan.copy, librarian_id)
    db.session.commit()
    logger.info("Отмена выдачи id=%s", loan.id)
    return loan


def return_book(loan_id, librarian_id, written_off=False):
    """Принимает книгу назад. Если книга в неподлежащем состоянии (written_off), экземпляр списывается"""
    loan = get_loan(loan_id, LOAN_ISSUED, lock=True)
    loan.status = LOAN_ARCHIVED
    loan.return_date = date.today()
    if written_off:
        loan.copy.status = COPY_WRITTEN_OFF
    else:
        release_copy(loan.copy, librarian_id)
    db.session.commit()
    logger.info("Возврат по выдаче id=%s, списан: %s", loan.id, written_off)
    return loan


def release_copy(copy, librarian_id):
    """Экземпляр освободился: резервируем его первому в очереди (и оповещаем) или делаем доступным.

    Commit делает вызывающий код.
    """
    #блокировка книги: параллельные возвраты не оповестят одного и того же абонента,
    #а заявка не потеряется, если в этот момент кто-то встаёт в очередь
    catalog.get_book(copy.book_id, lock=True)
    waiting_request = waiting.notify_next(copy.book)
    if waiting_request is None:
        copy.status = COPY_AVAILABLE
    else:
        _reserve(copy, waiting_request.reader, librarian_id)


def get_loan(loan_id, status, lock=False):
    """Выдача, которая сейчас находится в нужном состоянии. lock=True блокирует её до конца транзакции"""
    loan = db.session.get(Loan, loan_id, with_for_update=lock)
    if loan is None or loan.status != status:
        raise LibraryError("Выдача не найдена или уже в другом состоянии")
    return loan


def get_active_loans():
    """Выдачи в работе: сначала ждущие выдачи, потом книги на руках (самые срочные сверху)"""
    return (
        Loan.query.filter(Loan.status.in_([LOAN_RESERVED, LOAN_ISSUED]))
        .order_by(Loan.due_date.nulls_first(), Loan.id)
        .all()
    )


def get_returned_loans(limit=50):
    """Последние возвращённые книги"""
    return (
        Loan.query.filter(Loan.status == LOAN_ARCHIVED)
        .order_by(Loan.return_date.desc(), Loan.id.desc())
        .limit(limit)
        .all()
    )


def _reserve(copy, reader, librarian_id):
    """Резервирует экземпляр и создаёт выдачу. Commit делает вызывающий код"""
    copy.status = COPY_RESERVED
    loan = Loan(reader=reader, copy=copy, librarian_id=librarian_id, status=LOAN_RESERVED)
    db.session.add(loan)
    return loan
