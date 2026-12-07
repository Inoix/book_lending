"""Холодный старт: создаёт БД (если её нет), таблицы и демо-данные.

Если в БД уже есть пользователи, ничего не добавляется.
Обложки лежат в static/covers (имена файлов указаны при добавлении книг ниже).
Данные для входа сохраняются в файл «реквизиты.txt» рядом со скриптом.
"""
import os
import secrets
import sys
from datetime import date, timedelta

from flask import current_app
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from models import (
    NOTIFY_CABINET,
    NOTIFICATION_SENT,
    REQUEST_FULFILLED,
    REQUEST_NOTIFIED,
    ROLE_LIBRARIAN,
    ROLE_READER,
    Account,
    Notification,
    User,
    WaitingRequest,
    db,
)
from services import catalog, lending

LIBRARIAN_EMAIL = "librarian@example.com"
READER_EMAIL = "reader@example.com"
CREDENTIALS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "реквизиты.txt")
OVERDUE_DAYS = 5  # на сколько дней просрочена книга у демо-читателя


def create_database_if_missing(db_url):
    """Создаёт БД на сервере PostgreSQL, если её нет. Возвращает True, если создала"""
    url = make_url(db_url)
    #к несуществующей БД не подключиться, поэтому заходим в служебную БД postgres
    #AUTOCOMMIT нужен, потому что CREATE DATABASE нельзя выполнять внутри транзакции
    server_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with server_engine.connect() as connection:
        query = text("SELECT 1 FROM pg_database WHERE datname = :name")
        exists = connection.execute(query, {"name": url.database}).first() is not None
        if not exists:
            connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    server_engine.dispose()
    return not exists


#методы для удобства создания демо-данных

def add_user(full_name, address, phone, email, role, password=None):
    """Создаёт пользователя. Аккаунт для входа создаётся, только если задан пароль"""
    user = User(full_name=full_name, address=address, phone=phone, email=email, role=role)
    if password:
        user.account = Account()
        user.account.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def add_book(title, author, year, isbn, copies_count, cover):
    """Добавляет книгу с обложкой из static/covers"""
    book = catalog.add_book(title, author, year, isbn, copies_count)
    book.cover = cover
    db.session.commit()
    return book


def issue(reader, book, librarian):
    """Резервирует книгу и сразу отдаёт её абоненту"""
    loan = lending.reserve_book(reader.id, book.id, librarian.id)
    return lending.give_book(loan.id, librarian.id)


def add_demo_notifications(reader, unread_book, read_book, waiting_book):
    """Два уведомления в кабинете читателя (новое и прочитанное) и одна ожидающая заявка"""
    for book, status, is_read in ((read_book, REQUEST_FULFILLED, True), (unread_book, REQUEST_NOTIFIED, False)):
        waiting_request = WaitingRequest(reader=reader, book=book, status=status)
        text = f"Книга «{book.title}» зарезервирована для вас. Приходите в библиотеку."
        db.session.add(Notification(
            request=waiting_request, type=NOTIFY_CABINET, text=text, status=NOTIFICATION_SENT, is_read=is_read
        ))
    db.session.add(WaitingRequest(reader=reader, book=waiting_book))  # книга сейчас на руках у другого абонента
    db.session.commit()


def save_credentials(librarian_password, reader_password):
    """Сохраняет данные для входа в текстовый файл"""
    lines = [
        "Данные для входа в систему",
        f"Библиотекарь: {LIBRARIAN_EMAIL} / {librarian_password}",
        f"Читатель:     {READER_EMAIL} / {reader_password}",
    ]
    with open(CREDENTIALS_FILE, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")


def fill_demo_data():
    """Добавляет пользователей, книги и выдачи. Возвращает пароли библиотекаря и читателя"""
    librarian_password = secrets.token_urlsafe(9)
    reader_password = secrets.token_urlsafe(9)

    librarian = add_user(
        "Петрова Мария Ивановна", None, None, LIBRARIAN_EMAIL, ROLE_LIBRARIAN, librarian_password
    )
    reader = add_user(
        "Иванов Иван Иванович", "г. Москва, ул. Садовая, д. 10, кв. 25", "+7 900 111-22-33",
        READER_EMAIL, ROLE_READER, reader_password,
    )
    # абонент без аккаунта: держит книгу, которой нет в наличии
    other_reader = add_user(
        "Сидоров Пётр Сергеевич", "г. Москва, ул. Лесная, д. 3, кв. 7", "+7 900 444-55-66",
        "sidorov@example.com", ROLE_READER,
    )

    add_book("Война и мир", "Лев Толстой", 1869, "978-5-0000-0001-1", 3, "voinaimir.png")  # все свободны
    crime = add_book("Преступление и наказание", "Фёдор Достоевский", 1866, "978-5-0000-0002-1", 1, "prestuplenieinakazanie.jpg")
    master = add_book("Мастер и Маргарита", "Михаил Булгаков", 1967, "978-5-0000-0003-1", 1, "masterimargarita.jpg")
    souls = add_book("Мёртвые души", "Николай Гоголь", 1842, "978-5-0000-0004-1", 2, "mertviedushi.jpg")
    add_book("Евгений Онегин", "Александр Пушкин", 1833, "978-5-0000-0005-1", 2, "evgenyionegin.jpg")
    fathers = add_book("Отцы и дети", "Иван Тургенев", 1862, "978-5-0000-0006-1", 1, "otchiideti.jpg")
    hero = add_book("Герой нашего времени", "Михаил Лермонтов", 1840, "978-5-0000-0007-1", 2, "geroinashegovremeni.jpg")

    issue(other_reader, crime, librarian)  #единственный экземпляр на руках
    issue(reader, souls, librarian)  #один из двух экземпляров, срок не вышел
    overdue_loan = issue(reader, master, librarian)
    overdue_loan.due_date = date.today() - timedelta(days=OVERDUE_DAYS)
    overdue_loan.issue_date = overdue_loan.due_date - timedelta(days=current_app.config["LOAN_DAYS"])
    db.session.commit()

    add_demo_notifications(reader, hero, fathers, crime)

    return librarian_password, reader_password


def main():
    app = create_app()
    try:
        created = create_database_if_missing(app.config["SQLALCHEMY_DATABASE_URI"])
        with app.app_context():
            db.create_all()
            if User.query.first() is not None:
                print("В базе уже есть данные, демо-данные не добавлены.")
                return
            librarian_password, reader_password = fill_demo_data()
    except SQLAlchemyError as error:
        print(f"Не удалось подготовить базу данных: {error}")
        sys.exit(1)
    except UnicodeDecodeError as error:
        # PostgreSQL на русской Windows присылает ошибку в cp1251, а psycopg2 ждёт UTF-8
        print("Ошибка подключения к PostgreSQL:", error.object.decode("cp1251", errors="replace"))
        sys.exit(1)

    print("База данных создана." if created else "База данных уже существовала, но была пуста.")
    save_credentials(librarian_password, reader_password)
    print(f"Демо-данные добавлены. Данные для входа сохранены в файл {CREDENTIALS_FILE}:")
    print(f"  Библиотекарь: {LIBRARIAN_EMAIL} / {librarian_password}")
    print(f"  Читатель:     {READER_EMAIL} / {reader_password}")
    print("Запуск приложения: flask --app app run")


if __name__ == "__main__":
    main()
