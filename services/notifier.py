"""Модуль оповещений: личный кабинет (SSE), SMS и email"""
import logging
import time
from datetime import datetime

from errors import LibraryError
from models import (
    NOTIFICATION_FAILED,
    NOTIFICATION_SENT,
    NOTIFY_CABINET,
    NOTIFY_EMAIL,
    NOTIFY_SMS,
    Notification,
    WaitingRequest,
    db,
)
from services import messaging

logger = logging.getLogger(__name__)

POLL_SECONDS = 3  #как часто SSE-поток проверяет новые уведомления


def notify_book_available(waiting_request):
    """Сообщает абоненту о появлении книги: в кабинете, по SMS и по email.

    Commit делает вызывающий код.
    """
    reader = waiting_request.reader
    text = f"Книга «{waiting_request.book.title}» зарезервирована для вас. Приходите в библиотеку."

    _add_notification(waiting_request, NOTIFY_CABINET, text, True)
    sms_sent = messaging.send_sms(reader.phone, text)
    _add_notification(waiting_request, NOTIFY_SMS, text, sms_sent)
    email_sent = messaging.send_email(reader.email, "Книга в наличии", text)
    _add_notification(waiting_request, NOTIFY_EMAIL, text, email_sent)
    logger.info("Абонент id=%s оповещён о книге id=%s", reader.id, waiting_request.book_id)


def get_cabinet_notifications(reader_id, limit=20):
    """Последние уведомления в личном кабинете абонента, новые сверху"""
    return _cabinet_query(reader_id).order_by(Notification.id.desc()).limit(limit).all()


def count_unread_cabinet(reader_id):
    """Сколько непрочитанных уведомлений в личном кабинете (для значка в верхней панели)"""
    return _cabinet_query(reader_id).filter(Notification.is_read.is_(False)).count()


def mark_all_cabinet_read(reader_id):
    """Помечает все уведомления кабинета абонента прочитанными"""
    unread = _cabinet_query(reader_id).filter(Notification.is_read.is_(False)).all()
    for notification in unread:
        notification.is_read = True
    db.session.commit()
    logger.info("Абонент id=%s прочитал все уведомления (%s)", reader_id, len(unread))


def mark_cabinet_notification_read(reader_id, notification_id):
    """Помечает уведомление в личном кабинете абонента прочитанным"""
    notification = _cabinet_query(reader_id).filter(Notification.id == notification_id).first()
    if notification is None:
        raise LibraryError("Уведомление не найдено")
    notification.is_read = True
    db.session.commit()
    logger.info("Абонент id=%s прочитал уведомление id=%s", reader_id, notification_id)


def stream_cabinet_notifications(reader_id, last_id):
    """Генератор событий SSE: отдаёт новые уведомления кабинета, пока открыта страница.

    last_id - id последнего уже полученного уведомления (None, если это первое подключение).
    """
    if last_id is None:
        last = _cabinet_query(reader_id).order_by(Notification.id.desc()).first()
        last_id = last.id if last else 0

    while True:
        new_items = (
            _cabinet_query(reader_id)
            .filter(Notification.id > last_id)
            .order_by(Notification.id)
            .all()
        )
        for item in new_items:
            last_id = item.id
            yield f"id: {item.id}\ndata: {item.text}\n\n"
        db.session.remove()  # не держим транзакцию открытой между проверками
        yield ": ping\n\n"  # по нему сервер замечает, что браузер отключился
        time.sleep(POLL_SECONDS)


def _cabinet_query(reader_id):
    """Уведомления личного кабинета конкретного абонента"""
    return Notification.query.join(WaitingRequest).filter(
        WaitingRequest.reader_id == reader_id, Notification.type == NOTIFY_CABINET
    )


def _add_notification(waiting_request, notify_type, text, success):
    status = NOTIFICATION_SENT if success else NOTIFICATION_FAILED
    notification = Notification(
        request=waiting_request, type=notify_type, text=text, status=status, sent_at=datetime.now()
    )
    db.session.add(notification)
