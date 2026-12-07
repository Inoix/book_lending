"""Админ-панель библиотекаря: сводная статистика и активные сессии"""
import logging
from datetime import datetime

from flask import Blueprint, g, redirect, render_template, request, session, url_for
from sqlalchemy.exc import SQLAlchemyError

from models import ROLE_LIBRARIAN, db
from routes.auth import get_current_user
from services import sessions, stats

logger = logging.getLogger(__name__)
bp = Blueprint("admin", __name__, url_prefix="/librarian/admin")


@bp.before_app_request
def track_session():
    """Срабатывает на всех страницах сайта: учитывает активность вошедшего пользователя.

    Через это считаются активные сессии, поэтому auth.py менять не пришлось.
    """
    if request.endpoint == "static" or "user_id" not in session:
        return
    try:
        if request.endpoint == "auth.logout":
            sessions.close(session)  #выход: запись удаляем до того, как logout очистит cookie
        else:
            sessions.touch(session)
    except SQLAlchemyError:
        #учёт сессий не должен ронять сайт (например, если не создана таблица user_sessions)
        db.session.rollback()
        logger.exception("Не удалось обновить учёт сессий")


@bp.before_request
def check_access():
    g.user = get_current_user(ROLE_LIBRARIAN)
    if g.user is None:
        return redirect(url_for("auth.login"))


@bp.route("/")
def dashboard():
    """Сводка: сессии, фонд, выдачи, абоненты, очередь и уведомления"""
    return render_template(
        "librarian/admin.html",
        now=datetime.now(),
        active=stats.get_session_stats(),
        books=stats.get_book_stats(),
        loans=stats.get_loan_stats(),
        daily=stats.get_daily_stats(),
        top_books=stats.get_top_books(),
        top_readers=stats.get_top_readers(),
        readers=stats.get_reader_stats(),
        queue=stats.get_waiting_stats(),
        notifications=stats.get_notification_stats(),
    )