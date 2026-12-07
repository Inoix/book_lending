"""Модуль активных сессий: учёт входов и подсчёт тех, кто сейчас в системе.

Сессии Flask хранятся в cookie, поэтому сервер о них ничего не знает.
Заводим в БД запись на каждую сессию и обновляем время последней активности.
"""
import logging
from datetime import datetime, timedelta
from uuid import uuid4

from models import User, UserSession, db

logger = logging.getLogger(__name__)

ACTIVE_MINUTES = 15  #сколько минут без запросов сессия ещё считается активной
TOUCH_SECONDS = 60  #не пишем в БД чаще раза в минуту на сессию
KEEP_DAYS = 7  #записи старше удаляются


def touch(flask_session):
    """Отмечает активность сессии, для новой создаёт запись. Commit внутри"""
    now = datetime.now()
    user_id = flask_session["user_id"]
    token = flask_session.get("sid")
    user_session = UserSession.query.filter_by(token=token).first() if token else None

    if user_session is None or user_session.user_id != user_id:
        if db.session.get(User, user_id) is None:
            return  #пользователя удалили, get_current_user сам отправит его на вход
        user_session = UserSession(token=uuid4().hex, user_id=user_id)
        flask_session["sid"] = user_session.token
        db.session.add(user_session)
        _delete_old(now)
    elif now - user_session.last_seen_at < timedelta(seconds=TOUCH_SECONDS):
        return

    user_session.last_seen_at = now
    db.session.commit()


def close(flask_session):
    """Завершает сессию при выходе пользователя. Commit внутри"""
    token = flask_session.get("sid")
    if token:
        UserSession.query.filter_by(token=token).delete()
        db.session.commit()


def get_active():
    """Сессии, в которых была активность за последние ACTIVE_MINUTES минут, свежие сверху"""
    cutoff = datetime.now() - timedelta(minutes=ACTIVE_MINUTES)
    return (
        UserSession.query.filter(UserSession.last_seen_at >= cutoff)
        .order_by(UserSession.last_seen_at.desc())
        .all()
    )


def _delete_old(now):
    UserSession.query.filter(UserSession.last_seen_at < now - timedelta(days=KEEP_DAYS)).delete()