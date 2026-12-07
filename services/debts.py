"""Модуль задолженности"""
from flask import current_app
from datetime import date, timedelta

from models import LOAN_ISSUED, Loan


def calc_due_date(issue_date):
    """Плановая дата возврата для книги, выданной в указанный день"""
    return issue_date + timedelta(days=current_app.config["LOAN_DAYS"])


def get_debts():
    """Все просроченные невозвращённые выдачи, самые старые сверху"""
    return (
        Loan.query.filter(Loan.status == LOAN_ISSUED, Loan.due_date < date.today())
        .order_by(Loan.due_date)
        .all()
    )


def has_debts(reader):
    return bool(reader.overdue_loans())
