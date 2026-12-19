"""
Alertes multicanal : email (Gmail), Telegram, ntfy (notification téléphone).
Chaque canal est indépendant : s'il n'est pas configuré ou s'il échoue,
les autres continuent et l'enregistrement de la mesure n'est jamais bloqué.
"""
import logging

import requests
from django.conf import settings
from django.core.mail import send_mail

from .people import operator

log = logging.getLogger("DHT")


def _email(subject, message, to):
    if not (settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD and to):
        return "non configuré"
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, to, fail_silently=False)
    return "envoyé"


def _telegram(message, chat_ids):
    if not (settings.TELEGRAM_TOKEN and chat_ids):
        return "non configuré"
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_TOKEN}/sendMessage"
    for chat_id in chat_ids:
        r = requests.post(url, data={"chat_id": chat_id, "text": message}, timeout=5)
        r.raise_for_status()
    return "envoyé"


def _ntfy(subject, message, topics, priority="high"):
    if not topics:
        return "non configuré"
    for topic in topics:
        _ntfy_one(topic, subject, message, priority)
    return "envoyé"


def _ntfy_one(topic, subject, message, priority):
    r = requests.post(
        f"https://ntfy.sh/{topic}",
        data=message.encode("utf-8"),
        headers={"Title": subject.encode("utf-8"), "Priority": priority,
                 "Tags": "rotating_light,thermometer"},
        timeout=5,
    )
    r.raise_for_status()


def _uniq(values):
    return [v for i, v in enumerate(values) if v and v not in values[:i]]


def recipients(ops=None):
    """Destinataires des opérateurs demandés (None = canaux communs).
    Un opérateur sans canal personnel reçoit sur le canal commun."""
    if not ops:
        return (list(settings.ALERT_EMAIL_TO), _uniq([settings.TELEGRAM_CHAT_ID]),
                _uniq([settings.NTFY_TOPIC]))
    emails, chats, topics = [], [], []
    for n in ops:
        op = operator(n)
        emails += [op["email"]] if op["email"] else list(settings.ALERT_EMAIL_TO)
        chats.append(op["telegram_chat_id"] or settings.TELEGRAM_CHAT_ID)
        topics.append(op["ntfy_topic"] or settings.NTFY_TOPIC)
    return _uniq(emails), _uniq(chats), _uniq(topics)


def send_alert(subject, message, priority="high", ops=None, kind="autre", level=None, incident=None):
    """Envoie l'alerte aux opérateurs `ops` (liste de numéros) ou aux canaux communs,
    puis l'enregistre dans l'historique (AlertLog). Retourne l'état de chaque canal."""
    emails, chats, topics = recipients(ops)
    result = {}
    for name, fn in (("email", lambda: _email(subject, message, emails)),
                     ("telegram", lambda: _telegram(message, chats)),
                     ("ntfy", lambda: _ntfy(subject, message, topics, priority))):
        try:
            result[name] = fn()
        except Exception as exc:  # un canal en panne ne doit pas bloquer les autres
            result[name] = f"erreur: {exc.__class__.__name__}"
            log.warning("Alerte %s échouée : %s", name, exc)
    log.info("Alerte '%s' -> %s", subject, result)
    _record(subject, message, ops, kind, level, incident, result)
    return result


def _record(subject, message, ops, kind, level, incident, result):
    from .models import AlertLog
    try:
        entry = AlertLog.objects.create(
            kind=kind, level=level, incident=incident, subject=subject[:200], message=message,
            email_status=result.get("email", "")[:60], telegram_status=result.get("telegram", "")[:60],
            ntfy_status=result.get("ntfy", "")[:60])
        users = {operator(n)["user"] for n in (ops or [1, 2, 3])}
        if 3 in (ops or []):
            users |= {operator(1)["user"], operator(2)["user"]}
        entry.recipients.set([u for u in users if u])
    except Exception as exc:
        log.warning("Historique d'alerte non enregistré : %s", exc)
