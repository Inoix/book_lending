"""Каталог книг: доступен всем, включая гостей без аккаунта"""
from flask import Blueprint, render_template, request

from models import ROLE_READER
from routes.auth import get_current_user
from services import catalog, waiting

bp = Blueprint("catalog", __name__)


@bp.route("/catalog")
def show_catalog():
    query = request.args.get("q", "").strip()
    reader = get_current_user(ROLE_READER)
    return render_template(
        "catalog.html",
        books=catalog.search_books(query),
        query=query,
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
