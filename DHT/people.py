"""
Qui est l'opérateur de chaque niveau ?
Les noms et emails viennent des COMPTES (Technicien / Responsable) créés avec init_roles ;
le fichier .env (OPx_...) ne sert qu'en complément (Telegram, ntfy) ou si aucun compte n'existe.
"""
from django.conf import settings
from django.contrib.auth import get_user_model

from .roles import RESP, TECH


def _first(group):
    User = get_user_model()
    return User.objects.filter(groups__name=group, is_active=True).order_by("id").first()


def _name(user):
    return (user.get_full_name() or user.username) if user else None


def operator(n):
    """Fiche de l'opérateur du niveau n : nom, rôle, compte, canaux d'alerte."""
    cfg = settings.OPERATORS[n]
    tech, resp = _first(TECH), _first(RESP)
    if n == 1:
        user, role, name = tech, "Technicien", _name(tech) or cfg["name"]
    elif n == 2:
        user, role, name = resp, "Responsable", _name(resp) or cfg["name"]
    else:
        user, role, name = resp, "Escalade critique", (
            f"{_name(resp)} + {_name(tech)}" if resp and tech else cfg["name"])
    return {
        "n": n, "name": name, "role": role, "user": user,
        "email": cfg["email"] or (user.email if user else ""),
        "telegram_chat_id": cfg["telegram_chat_id"],
        "ntfy_topic": cfg["ntfy_topic"],
    }


def operators():
    return [operator(n) for n in (1, 2, 3)]


def label(n):
    op = operator(n)
    return f"{op['name']} ({op['role']})"
