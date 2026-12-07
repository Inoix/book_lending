"""Модуль статистики для админ-панели библиотекаря"""
from datetime import date, datetime, timedelta

from sqlalchemy import func

from models import (
    COPY_AVAILABLE,
    COPY_ISSUED,
    COPY_RESERVED,
    COPY_WRITTEN_OFF,
    LOAN_ARCHIVED,
    LOAN_ISSUED,
    LOAN_RESERVED,
    NOTIFICATION_FAILED,
    NOTIFY_CABINET,
    NOTIFY_EMAIL,
    NOTIFY_SMS,
    REQUEST_FULFILLED,
    REQUEST_NOTIFIED,
    REQUEST_WAITING,
    ROLE_LIBRARIAN,
    ROLE_READER,
    Book,
    BookCopy,
    Loan,
    Notification,
    User,
    WaitingRequest,
    db,
)
from services import debts, sessions

TOP_LIMIT = 5  #сколько строк в рейтингах
CHART_DAYS = 7  #за сколько дней показываем динамику выдач
NEW_READERS_DAYS = 30  #за сколько дней считаем новых абонентов


def get_session_stats():
    """Активные сессии и сколько в них читателей и библиотекарей"""
    active = sessions.get_active()
    return {
        "items": active,
        "total": len(active),
        "users": len({item.user_id for item in active}),
        "readers": sum(1 for item in active if item.user.role == ROLE_READER),
        "librarians": sum(1 for item in active if item.user.role == ROLE_LIBRARIAN),
        "minutes": sessions.ACTIVE_MINUTES,
    }


def get_book_stats():
    """Состояние фонда: книги и экземпляры по статусам"""
    by_status = dict(
        db.session.query(BookCopy.status, func.count(BookCopy.id)).group_by(BookCopy.status).all()
    )
    titles = Book.query.count()
    titles_with_available = (
        db.session.query(func.count(func.distinct(BookCopy.book_id)))
        .filter(BookCopy.status == COPY_AVAILABLE)
        .scalar()
    )
    written_off = by_status.get(COPY_WRITTEN_OFF, 0)
    working = sum(by_status.values()) - written_off
    busy = by_status.get(COPY_RESERVED, 0) + by_status.get(COPY_ISSUED, 0)
    return {
        "titles": titles,
        "copies": working,
        "available": by_status.get(COPY_AVAILABLE, 0),
        "reserved": by_status.get(COPY_RESERVED, 0),
        "issued": by_status.get(COPY_ISSUED, 0),
        "written_off": written_off,
        "unavailable_titles": titles - titles_with_available,
        "load_percent": round(100 * busy / working) if working else 0,
    }


def get_loan_stats():
    """Выдачи по состояниям и за сегодня"""
    today = date.today()
    return {
        "reserved": Loan.query.filter_by(status=LOAN_RESERVED).count(),
        "issued": Loan.query.filter_by(status=LOAN_ISSUED).count(),
        "overdue": len(debts.get_debts()),
        "returned": Loan.query.filter_by(status=LOAN_ARCHIVED).count(),
        "issued_today": Loan.query.filter_by(issue_date=today).count(),
        "returned_today": Loan.query.filter_by(return_date=today).count(),
    }


def get_daily_stats(days=CHART_DAYS):
    """Сколько книг выдано и возвращено в каждый из последних дней. peak нужен для длины полосок"""
    since = date.today() - timedelta(days=days - 1)
    issued = dict(
        db.session.query(Loan.issue_date, func.count(Loan.id))
        .filter(Loan.issue_date >= since)
        .group_by(Loan.issue_date)
        .all()
    )
    returned = dict(
        db.session.query(Loan.return_date, func.count(Loan.id))
        .filter(Loan.return_date >= since)
        .group_by(Loan.return_date)
        .all()
    )
    rows = []
    for offset in range(days):
        day = since + timedelta(days=offset)
        rows.append({"day": day, "issued": issued.get(day, 0), "returned": returned.get(day, 0)})
    peak = max([1] + [row[key] for row in rows for key in ("issued", "returned")])
    return {"rows": rows, "peak": peak}


def get_top_books(limit=TOP_LIMIT):
    """Самые востребованные книги по числу выдач: список пар (книга, число выдач)"""
    return (
        db.session.query(Book, func.count(Loan.id))
        .join(BookCopy, BookCopy.book_id == Book.id)
        .join(Loan, Loan.copy_id == BookCopy.id)
        .filter(Loan.status.in_([LOAN_ISSUED, LOAN_ARCHIVED]))
        .group_by(Book.id)
        .order_by(func.count(Loan.id).desc(), Book.title)
        .limit(limit)
        .all()
    )


def get_top_readers(limit=TOP_LIMIT):
    """Самые активные абоненты по числу выдач: список пар (абонент, число выдач)"""
    return (
        db.session.query(User, func.count(Loan.id))
        .join(Loan, Loan.reader_id == User.id)
        .filter(Loan.status.in_([LOAN_ISSUED, LOAN_ARCHIVED]))
        .group_by(User.id)
        .order_by(func.count(Loan.id).desc(), User.full_name)
        .limit(limit)
        .all()
    )


def get_reader_stats():
    """Абоненты: всего, новые, с книгами на руках и с задолженностями"""
    readers = User.query.filter_by(role=ROLE_READER)
    since = datetime.now() - timedelta(days=NEW_READERS_DAYS)
    return {
        "total": readers.count(),
        "new": readers.filter(User.registered_at >= since).count(),
        "with_books": db.session.query(func.count(func.distinct(Loan.reader_id)))
        .filter(Loan.status == LOAN_ISSUED)
        .scalar(),
        "with_debts": len({loan.reader_id for loan in debts.get_debts()}),
        "days": NEW_READERS_DAYS,
    }


def get_waiting_stats(limit=TOP_LIMIT):
    """Очередь ожидания: заявки по статусам и книги, которых ждут больше всего"""
    by_status = dict(
        db.session.query(WaitingRequest.status, func.count(WaitingRequest.id))
        .group_by(WaitingRequest.status)
        .all()
    )
    top_books = (
        db.session.query(Book, func.count(WaitingRequest.id))
        .join(WaitingRequest, WaitingRequest.book_id == Book.id)
        .filter(WaitingRequest.status == REQUEST_WAITING)
        .group_by(Book.id)
        .order_by(func.count(WaitingRequest.id).desc(), Book.title)
        .limit(limit)
        .all()
    )
    return {
        "waiting": by_status.get(REQUEST_WAITING, 0),
        "notified": by_status.get(REQUEST_NOTIFIED, 0),
        "fulfilled": by_status.get(REQUEST_FULFILLED, 0),
        "top_books": top_books,
    }


def get_notification_stats():
    """Уведомления по каналам, ошибки отправки и непрочитанные в кабинетах"""
    by_type = dict(
        db.session.query(Notification.type, func.count(Notification.id))
        .group_by(Notification.type)
        .all()
    )
    return {
        "total": sum(by_type.values()),
        "cabinet": by_type.get(NOTIFY_CABINET, 0),
        "sms": by_type.get(NOTIFY_SMS, 0),
        "email": by_type.get(NOTIFY_EMAIL, 0),
        "failed": Notification.query.filter_by(status=NOTIFICATION_FAILED).count(),
        "unread": Notification.query.filter_by(type=NOTIFY_CABINET, is_read=False).count(),
    }