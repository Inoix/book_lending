"""Клиент абонента: личный кабинет"""
from flask import (
    Blueprint,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    stream_with_context,
    url_for,
)

from models import ROLE_READER
from routes.auth import get_current_user
from services import notifier, waiting

bp = Blueprint("reader", __name__, url_prefix="/reader")


@bp.before_request
def check_access():
    g.user = get_current_user(ROLE_READER)
    if g.user is None:
        return redirect(url_for("auth.login"))


@bp.route("/")
def home():
    """Выданные книги и заявки на ожидание"""
    return render_template(
        "reader/home.html", loans=g.user.loans, waiting_requests=g.user.waiting_requests
    )


@bp.route("/requests", methods=["POST"])
def add_request():
    waiting.create_request(g.user.id, request.form.get("book_id", type=int))
    flash("Заявка создана. Мы оповестим вас, когда книга появится")
    return redirect(url_for("reader.home"))


@bp.route("/notifications")
def notifications():
    return render_template(
        "reader/notifications.html", notifications=notifier.get_cabinet_notifications(g.user.id)
    )


@bp.route("/notifications/feed")
def notifications_feed():
    """JSON для выпадающего списка уведомлений в верхней панели: счётчик и последние уведомления"""
    items = notifier.get_cabinet_notifications(g.user.id, limit=10)
    return jsonify(
        unread=notifier.count_unread_cabinet(g.user.id),
        items=[
            {
                "id": item.id,
                "text": item.text,
                "date": item.sent_at.strftime("%d.%m.%Y %H:%M"),
                "is_read": item.is_read,
            }
            for item in items
        ],
    )


@bp.route("/notifications/read-all", methods=["POST"])
def read_all_notifications():
    notifier.mark_all_cabinet_read(g.user.id)
    return jsonify(ok=True)


@bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
def read_notification(notification_id):
    notifier.mark_cabinet_notification_read(g.user.id, notification_id)
    if request.headers.get("X-Requested-With") == "fetch":  #запрос из выпадающего списка, а не со страницы
        return jsonify(ok=True)
    return redirect(url_for("reader.notifications"))


@bp.route("/events")
def events():
    """Поток SSE: браузер получает новые уведомления без обновления страницы"""
    last_id = request.headers.get("Last-Event-ID", type=int)
    stream = notifier.stream_cabinet_notifications(g.user.id, last_id) #см services/notifier
    return Response(
        stream_with_context(stream),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )
