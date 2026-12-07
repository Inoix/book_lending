"""Обработчик ошибок (Handler): общий для всех модулей"""
import logging

from flask import flash, redirect, render_template, request, url_for

logger = logging.getLogger(__name__)


class LibraryError(Exception):
    """Ожидаемая ошибка бизнес-логики. Текст ошибки показывается пользователю"""


def report_error(error):
    """Пишет ошибку в лог и показывает её пользователю"""
    logger.warning("%s (%s %s)", error, request.method, request.path)
    flash(str(error))


def register_error_handlers(app):
    """Подключает обработчики ошибок к приложению"""

    @app.errorhandler(LibraryError)
    def handle_library_error(error):
        report_error(error)
        return redirect(request.referrer or url_for("auth.index"))

    @app.errorhandler(404)
    def handle_not_found(error):
        return render_template("error.html", message="Страница не найдена"), 404

    @app.errorhandler(500)
    def handle_server_error(error):
        return render_template("error.html", message="Внутренняя ошибка сервера"), 500
