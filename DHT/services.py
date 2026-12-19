"""
Logique métier centrale : enregistrer une mesure et gérer les incidents.
Utilisée à la fois par l'API HTTP (ESP8266 -> POST /api/post) et par le subscriber MQTT,
pour que les deux modes de communication aient exactement le même comportement.
"""
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .alerts import send_alert
from .models import Dht11, Incident

# Paliers d'escalade : opérateur 1 si compteur > 0, opérateur 2 si > 3, niveau 3 si > 6
ESCALATION = {1: 1, 4: 2, 7: 3}   # valeur du compteur -> niveau appelé
NOTIFY = {1: [1], 2: [1, 2], 3: [1, 2, 3]}   # qui reçoit l'alerte à chaque niveau
ALL_OPS = [1, 2, 3]


def op_label(n):
    from .people import label
    return label(n)


def is_out_of_range(t):
    return t < settings.TEMP_MIN or t > settings.TEMP_MAX


def current_incident():
    return Incident.objects.filter(is_open=True).order_by("-start_at").first()


def ingest_measure(temp, hum):
    """Enregistre la mesure puis met à jour l'incident courant. Retourne (mesure, incident)."""
    measure = Dht11.objects.create(temp=temp, hum=hum)
    incident = current_incident()

    if temp is None:
        return measure, incident

    if is_out_of_range(temp):
        if incident is None:
            incident = Incident.objects.create(is_open=True, counter=0, max_temp=temp, min_temp=temp)
        incident.counter += 1
        incident.max_temp = temp if incident.max_temp is None else max(incident.max_temp, temp)
        incident.min_temp = temp if incident.min_temp is None else min(incident.min_temp, temp)
        incident.save()

        op = ESCALATION.get(incident.counter)
        if op:
            sens = "trop élevée" if temp > settings.TEMP_MAX else "trop basse"
            send_alert(
                f"Cold Chain – Incident #{incident.id} – {op_label(op)} appelé(e)",
                f"Température {sens} : {temp:.1f} °C (plage autorisée "
                f"{settings.TEMP_MIN:g}–{settings.TEMP_MAX:g} °C).\n"
                f"Mesures hors plage consécutives : {incident.counter}.\n"
                f"{op_label(op)} : merci d'accuser réception sur le dashboard.",
                priority="urgent" if op >= 2 else "high",
                ops=NOTIFY[op], kind="escalade", level=op, incident=incident,
            )
    elif incident is not None:
        close_incident(incident)
    else:
        predictive_alert()

    return measure, incident


PRED_COOLDOWN_SEC = 600   # au plus une alerte prédictive toutes les 10 min (anti-spam)


def predictive_alert():
    """Alerte AVANT l'incident : si l'IA prévoit un dépassement dans moins de 15 min."""
    from .ai import predict
    p = predict()
    if not p.get("ok") or p.get("risk_level") != "eleve":
        return
    if not cache.add("coldchain_pred_alert", True, PRED_COOLDOWN_SEC):
        return    # une alerte prédictive a déjà été envoyée récemment
    limite = settings.TEMP_MAX if p["breach_side"] == "haut" else settings.TEMP_MIN
    send_alert(
        "Cold Chain – ⚠ Alerte prédictive IA",
        f"Température actuelle {p['current']:.1f} °C, tendance {p['slope_per_min']:+.2f} °C/min "
        f"(R² = {p['r2']}).\nDépassement de {limite:g} °C prévu dans ≈ {p['breach_in_min']:g} min "
        f"si rien n'est fait. {op_label(1)} : vérifier la chambre froide.",
        priority="high",
        ops=[1], kind="predictive",
    )


def close_incident(incident):
    """Ferme l'incident, l'archive et lui attache un rapport (moteur de règles local, instantané)."""
    from .ai import local_report   # import tardif pour éviter les imports circulaires

    incident.is_open = False
    incident.end_at = timezone.now()
    incident.ai_report = local_report(incident)
    incident.ai_source = "Moteur de règles local"
    incident.ai_report_at = timezone.now()
    incident.save()

    send_alert(
        f"Cold Chain – Incident #{incident.id} terminé",
        f"Retour dans la plage {settings.TEMP_MIN:g}–{settings.TEMP_MAX:g} °C.\n"
        f"Durée : {incident.duration_display} – {incident.counter} mesures hors plage – "
        f"T max {incident.max_temp:.1f} °C / T min {incident.min_temp:.1f} °C.",
        priority="default",
        ops=ALL_OPS, kind="fin", incident=incident,
    )
