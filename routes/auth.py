"""Вход и выход пользователей"""
import logging

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models import ROLE_LIBRARIAN, ROLE_READER, User, db

logger = logging.getLogger(__name__)
bp = Blueprint("auth", __name__) #Регистрируем файл как чертеж чтобы в app.py его подгрузить удобно


def get_current_user(role):
    """Возвращает вошедшего пользователя, если у него нужная роль, иначе None"""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = db.session.get(User, user_id)
    if user is None or user.role != role:
        return None
    return user


@bp.route("/")
def index():
    """Отправляет пользователя на стартовую страницу его роли"""
    role = session.get("role")
    if role == ROLE_READER:
        return redirect(url_for("reader.home"))
    if role == ROLE_LIBRARIAN:
        return redirect(url_for("librarian.loans"))
    #если у пользователя нет роли - то он гость, отправляем его в каталог
    return redirect(url_for("catalog.show_catalog"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form["email"].strip().lower()
    user = User.query.filter_by(email=email).first()
    if user is None or user.account is None or not user.account.check_password(request.form["password"]):
        logger.warning("Неудачная попытка входа: %s", email)
        flash("Неверный email или пароль") #flash - встроенная функция, в шаблонах через неё сделаны всякие ошибки и уведомления
        return redirect(url_for("auth.login"))

    session.clear() #Очищаем любые остаточные данные из прошлых сессий
    session["user_id"] = user.id
    session["role"] = user.role
    logger.info("Вход: %s (%s)", email, user.role)
    return redirect(url_for("auth.index"))


@bp.route("/logout", methods=["POST"])
def logout():
    logger.info("Выход: пользователь id=%s", session.get("user_id"))
    session.clear()
    return redirect(url_for("auth.login"))
