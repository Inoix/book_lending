"""Каталог книг: доступен всем, включая гостей без аккаунта"""
from flask import Blueprint, render_template, request, session

from models import ROLE_LIBRARIAN, ROLE_READER
from routes.auth import get_current_user
from services import catalog, waiting

bp = Blueprint("catalog", __name__)


@bp.route("/catalog")
def show_catalog():
    query = request.args.get("q", "").strip()
    reader = get_current_user(ROLE_READER)
    #библиотекарю по умолчанию показываем таблицу, остальным карточки
    default_view = "table" if session.get("role") == ROLE_LIBRARIAN else "cards"
    return render_template(
        "catalog.html",
        books=catalog.search_books(query),
        query=query,
        view=request.args.get("view", default_view),
        waiting_book_ids=waiting.get_active_book_ids(reader) if reader else set(),
    )


@bp.route("/book/<int:book_id>")
def show_book(book_id):
    reader = get_current_user(ROLE_READER)
    return render_template(
        "book.html",
        book=catalog.get_book(book_id),
        waiting_book_ids=waiting.get_active_book_ids(reader) if reader else set(),
    )
