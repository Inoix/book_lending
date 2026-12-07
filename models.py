"""Модели БД SQLAlchemy"""
from datetime import date, datetime

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()

#Константы

#Роли
ROLE_READER = "reader"
ROLE_LIBRARIAN = "librarian"

#Состояния экземпляра книги
COPY_AVAILABLE = "Доступен"
COPY_RESERVED = "Зарезервирован"
COPY_ISSUED = "Выдан"
COPY_WRITTEN_OFF = "Списан"

#Состояния выдачи
LOAN_RESERVED = "Зарезервирована"
LOAN_ISSUED = "Выдана"
LOAN_ARCHIVED = "В архиве"
LOAN_CANCELLED = "Отменена"

REQUEST_WAITING = "Ожидает"
REQUEST_NOTIFIED = "Оповещён"
REQUEST_FULFILLED = "Выполнена"
REQUEST_CANCELLED = "Отменена"
ACTIVE_REQUEST_STATUSES = [REQUEST_WAITING, REQUEST_NOTIFIED]

NOTIFY_CABINET = "cabinet"
NOTIFY_SMS = "sms"
NOTIFY_EMAIL = "email"
NOTIFICATION_SENT = "Отправлено"
NOTIFICATION_FAILED = "Ошибка отправки"


class User(db.Model):
    """Пользователь системы: абонент или библиотекарь"""
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(200), nullable=False)
    address = db.Column(db.String(300))
    phone = db.Column(db.String(30))
    email = db.Column(db.String(120), nullable=False, unique=True)
    role = db.Column(db.String(20), nullable=False)
    registered_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    account = db.relationship(
        "Account", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    loans = db.relationship(
        "Loan", foreign_keys="Loan.reader_id", back_populates="reader", order_by="Loan.id.desc()"
    )
    waiting_requests = db.relationship(
        "WaitingRequest", back_populates="reader", order_by="WaitingRequest.id.desc()"
    )

    def overdue_loans(self):
        """Просроченные выдачи (задолженности)"""
        return [loan for loan in self.loans if loan.is_overdue()]


class Account(db.Model):
    """Учётная запись для входа в систему"""
    __tablename__ = "accounts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    registered_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    user = db.relationship("User", back_populates="account")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Book(db.Model):
    """Книга (издание) в каталоге"""
    __tablename__ = "books"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    author = db.Column(db.String(200), nullable=False)
    year = db.Column(db.Integer, nullable=False)
    isbn = db.Column(db.String(20), nullable=False, unique=True)
    cover = db.Column(db.String(100))  #имя файла обложки в static/covers
    
    #в идеале order_by здесь не нужен и при запросе сортировать вручную, но так получше и предсказуемее
    copies = db.relationship("BookCopy", back_populates="book", order_by="BookCopy.id")

    def available_copies(self):
        """Экземпляры, которые сейчас можно выдать"""
        return [copy for copy in self.copies if copy.status == COPY_AVAILABLE]

    def working_copies(self):
        """Экземпляры в фонде (без списанных)"""
        return [copy for copy in self.copies if copy.status != COPY_WRITTEN_OFF]


class BookCopy(db.Model):
    """Экземпляр книги в фонде библиотеки"""
    __tablename__ = "book_copies"

    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=COPY_AVAILABLE)

    book = db.relationship("Book", back_populates="copies")


class Loan(db.Model):
    """Выдача экземпляра книги абоненту"""
    __tablename__ = "loans"

    id = db.Column(db.Integer, primary_key=True)
    reader_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    copy_id = db.Column(db.Integer, db.ForeignKey("book_copies.id"), nullable=False)
    librarian_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default=LOAN_RESERVED)
    issue_date = db.Column(db.Date) #заполняется, когда книгу отдали на руки
    due_date = db.Column(db.Date)  #плановая дата возврата
    return_date = db.Column(db.Date)  #фактическая дата возврата

    reader = db.relationship("User", foreign_keys=[reader_id], back_populates="loans")
    librarian = db.relationship("User", foreign_keys=[librarian_id])
    copy = db.relationship("BookCopy")

    @property
    def book(self):
        return self.copy.book

    def is_overdue(self):
        return self.status == LOAN_ISSUED and self.due_date < date.today()

    def overdue_days(self):
        return (date.today() - self.due_date).days


class WaitingRequest(db.Model):
    """Заявка абонента на ожидание книги, которой нет в наличии"""
    __tablename__ = "waiting_requests"

    id = db.Column(db.Integer, primary_key=True)
    reader_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    status = db.Column(db.String(20), nullable=False, default=REQUEST_WAITING)

    reader = db.relationship("User", back_populates="waiting_requests")
    book = db.relationship("Book")


class Notification(db.Model):
    """Уведомление абоненту о том, что книга появилась в наличии"""
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("waiting_requests.id"), nullable=False)
    type = db.Column(db.String(20), nullable=False)  # cabinet, sms или email
    sent_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    text = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)

    request = db.relationship("WaitingRequest")

class UserSession(db.Model):
    """Сессия пользователя в браузере: нужна, чтобы считать активные сессии"""
    __tablename__ = "user_sessions"

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), nullable=False, unique=True)  #лежит в cookie-сессии под ключом sid
    #CASCADE на уровне БД: удаление абонента не упадёт из-за его сессий
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    last_seen_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    user = db.relationship("User")
