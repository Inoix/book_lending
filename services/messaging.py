"""Клиент внешнего шлюза рассылки.

Заглушка под какой-нибудь реальный API.
"""
import logging

logger = logging.getLogger(__name__)


def send_sms(phone, text):
    """Отправляет SMS. Возвращает True, если сообщение принято шлюзом"""
    logger.info("SMS на %s: %s", phone, text)
    return True


def send_email(email, subject, text):
    """Отправляет письмо. Возвращает True, если сообщение принято шлюзом"""
    logger.info("Email на %s, тема «%s»: %s", email, subject, text)
    return True
