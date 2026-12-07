"""Клиент библиотекаря (LibrarianClient): выдача, возврат, абоненты, задолженности, заявки"""
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from errors import LibraryError, report_error
from models import LOAN_ISSUED, LOAN_RESERVED, ROLE_LIBRARIAN
from routes.auth import get_current_user
from services import catalog, clients, debts, lending, waiting

bp = Blueprint("librarian", __name__, url_prefix="/librarian")


@bp.before_request
def check_access():
    g.user = get_current_user(ROLE_LIBRARIAN)
    if g.user is None:
        return redirect(url_for("auth.login"))


@bp.route("/loans")
def loans():
    """Состояние «Ожидание»: выдачи в работе (или история возвратов) и кнопка «Оформить выдачу»"""
    history = request.args.get("history") == "1"
    return render_template(
        "librarian/loans.html",
        loans=lending.get_returned_loans() if history else lending.get_active_loans(),
        history=history,
    )


@bp.route("/issue", methods=["GET", "POST"])
def issue_start():
    """Начало оформления: библиотекарь вводит данные читателя, система проверяет, зарегистрирован ли он"""
    if request.method == "POST":
        text = request.form["reader"].strip()
        register = "register" in request.form  #нажата кнопка «Зарегистрировать читателя»
        reader = None if register else clients.find_reader(text)
        if reader:
            return redirect(url_for("librarian.issue_book", reader_id=reader.id))
        if not register:
            flash("Читатель не зарегистрирован. Заполните его данные")
        field = "email" if "@" in text else "full_name"
        return redirect(url_for("librarian.new_reader", issue=1, **{field: text}))
    return render_template("librarian/issue_reader.html")


@bp.route("/issue/<int:reader_id>")
def issue_book(reader_id):
    """Библиотекарь вводит желаемую книгу, система проверяет наличие экземпляров"""
    reader = clients.get_reader(reader_id)
    query = request.args.get("book", "").strip()
    return render_template(
        "librarian/issue_book.html",
        reader=reader,
        query=query,
        books=catalog.search_books(query) if query else None,
        reserved={loan.book.id: loan for loan in reader.loans if loan.status == LOAN_RESERVED},
        waiting_book_ids=waiting.get_active_book_ids(reader),
    )


@bp.route("/issue/reserve", methods=["POST"])
def reserve():
    loan = lending.reserve_book(
        request.form.get("reader_id", type=int), request.form.get("book_id", type=int), g.user.id
    )
    return redirect(url_for("librarian.give_page", loan_id=loan.id))


@bp.route("/loans/<int:loan_id>")
def give_page(loan_id):
    """Состояние «Ожидание выдачи книги»: экземпляр зарезервирован, книгу нужно отдать читателю"""
    return render_template("librarian/give.html", loan=lending.get_loan(loan_id, LOAN_RESERVED))


@bp.route("/loans/<int:loan_id>/give", methods=["POST"])
def give(loan_id):
    loan = lending.give_book(loan_id, g.user.id)
    flash(
        f"Книга «{loan.book.title}» выдана абоненту {loan.reader.full_name}, "
        f"вернуть до {loan.due_date:%d.%m.%Y}"
    )
    return redirect(url_for("librarian.loans"))


@bp.route("/loans/<int:loan_id>/cancel", methods=["POST"])
def cancel(loan_id):
    lending.cancel_reservation(loan_id, g.user.id)
    flash("Выдача отменена")
    return redirect(url_for("librarian.loans"))


@bp.route("/loans/<int:loan_id>/return", methods=["GET", "POST"])
def return_loan(loan_id):
    """Приём книги: библиотекарь отвечает, в надлежащем ли она состоянии"""
    if request.method == "POST":
        written_off = request.form["proper"] == "0"
        lending.return_book(loan_id, g.user.id, written_off)
        flash("Возврат принят, экземпляр списан" if written_off else "Возврат принят")
        return redirect(url_for("librarian.loans"))
    return render_template("librarian/return.html", loan=lending.get_loan(loan_id, LOAN_ISSUED))


@bp.route("/readers")
def readers():
    return render_template("librarian/readers.html", readers=clients.list_readers())


@bp.route("/readers/new", methods=["GET", "POST"])
def new_reader():
    """Регистрация абонента библиотекарем."""
    values = request.args
    if request.method == "POST":
        values = request.form
        try:
            reader = clients.create_reader(
                values["full_name"], values["address"], values["phone"], values["email"], values["password"]
            )
        except LibraryError as error:
            report_error(error)
        else:
            flash("Абонент добавлен")
            if request.args.get("issue"):
                #Если issue = 1, то это регистрация во время выдачи книги
                #перенаправляем дальше в процесс выдачи
                return redirect(url_for("librarian.issue_book", reader_id=reader.id))
            return redirect(url_for("librarian.readers"))
    return render_template("librarian/reader_form.html", reader=None, values=values)


@bp.route("/readers/<int:reader_id>/edit", methods=["GET", "POST"])
def edit_reader(reader_id):
    reader = clients.get_reader(reader_id)
    values = reader
    if request.method == "POST":
        values = request.form
        try:
            clients.update_reader(
                reader.id, values["full_name"], values["address"], values["phone"], values["email"]
            )
        except LibraryError as error:
            report_error(error)
        else:
            flash("Данные сохранены")
            return redirect(url_for("librarian.readers"))
    return render_template("librarian/reader_form.html", reader=reader, values=values)


@bp.route("/readers/<int:reader_id>/delete", methods=["POST"])
def delete_reader(reader_id):
    clients.delete_reader(reader_id)
    flash("Абонент удалён")
    return redirect(url_for("librarian.readers"))


@bp.route("/debts")
def show_debts():
    return render_template("librarian/debts.html", debts=debts.get_debts())


@bp.route("/waiting")
def waiting_list():
    return render_template("librarian/waiting.html", waiting_requests=waiting.get_active_requests())


@bp.route("/waiting/new", methods=["POST"])
def add_waiting():
    """Добавление запроса ожидания, когда свободных экземпляров нет"""
    waiting.create_request(
        request.form.get("reader_id", type=int), request.form.get("book_id", type=int)
    )
    flash("Заявка на ожидание создана")
    return redirect(url_for("librarian.loans"))


@bp.route("/books/new", methods=["GET", "POST"])
def new_book():
    values = {}
    if request.method == "POST":
        values = request.form
        try:
            catalog.add_book(
                values["title"],
                values["author"],
                values.get("year", type=int),
                values["isbn"],
                values.get("copies", type=int),
                request.files.get("cover"),
            )
        except LibraryError as error:
            report_error(error)
        else:
            flash("Книга добавлена")
            return redirect(url_for("catalog.show_catalog"))
    return render_template("librarian/book_form.html", values=values)


@bp.route("/copies/<int:copy_id>/write-off", methods=["POST"])
def write_off(copy_id):
    #Списывание экземпляра при его негодности
    copy = catalog.write_off_copy(copy_id)
    flash(f"Экземпляр № {copy.id} списан")
    return redirect(url_for("catalog.show_book", book_id=copy.book_id))
