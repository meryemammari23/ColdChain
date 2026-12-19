"""
Partie IA du projet Cold Chain
==============================

A) Alerte prédictive (machine learning, sans dépendance externe)
   Régression linéaire par moindres carrés sur les dernières mesures :
   T(t) = a·t + b  ->  tendance (°C/min), prévision à +10 min,
   et estimation du temps restant avant de sortir de la plage [TEMP_MIN, TEMP_MAX].
   Le coefficient R² indique la fiabilité de la tendance.

B) Détection d'anomalies du capteur
   - valeur aberrante : z-score de la dernière mesure par rapport aux précédentes (|z| > 3)
   - saut brutal : variation > 5 °C entre deux mesures consécutives
   - capteur muet : aucune mesure depuis plus de 2 minutes

C) Rapport d'incident généré par IA
   - LLM (Gemini ou Groq) si une clé API est configurée,
   - sinon moteur de règles local (système expert) : la démo ne plante jamais.
"""
import logging
from datetime import timedelta
from statistics import mean, pstdev

import requests
from django.conf import settings
from django.utils import timezone

from .models import Dht11

log = logging.getLogger("DHT")

WINDOW = 20            # nombre de mesures utilisées pour la régression
HORIZON_MIN = 60       # horizon de prévision (minutes)
SILENCE_SEC = 120      # au-delà : capteur considéré comme muet
RECENT_MIN = 15        # fenêtre temporelle de la régression (minutes)


# ---------------------------------------------------------------------------
# A) Régression linéaire
# ---------------------------------------------------------------------------
def linear_regression(xs, ys):
    """Moindres carrés : retourne (pente a, ordonnée b, R²)."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, my, 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    a = sxy / sxx
    b = my - a * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (a * x + b)) ** 2 for x, y in zip(xs, ys))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return a, b, max(0.0, r2)


def predict():
    # uniquement les mesures récentes : évite de relier deux périodes séparées par un trou
    recent = timezone.now() - timedelta(minutes=RECENT_MIN)
    rows = list(Dht11.objects.filter(temp__isnull=False, dt__gte=recent)
                .order_by("-dt")[:WINDOW])[::-1]
    if not rows:   # capteur muet : on garde la dernière mesure pour signaler l'anomalie
        rows = list(Dht11.objects.filter(temp__isnull=False).order_by("-dt")[:1])
    tmin, tmax = settings.TEMP_MIN, settings.TEMP_MAX
    result = {
        "ok": False, "n_points": len(rows), "temp_min": tmin, "temp_max": tmax,
        "anomalies": detect_anomalies(rows),
    }
    if len(rows) < 5:
        result["message"] = "Pas assez de mesures récentes (minimum 5 sur 15 min) pour une prévision."
        return result

    t0 = rows[0].dt
    xs = [(r.dt - t0).total_seconds() / 60 for r in rows]     # minutes
    if xs[-1] < 0.25:
        result["message"] = "Mesures trop rapprochées pour une tendance fiable (attendre ~15 s)."
        return result
    ys = [r.temp for r in rows]
    a, b, r2 = linear_regression(xs, ys)
    x_now = xs[-1]
    current = ys[-1]

    # tendance significative : bonne qualité d'ajustement (R² >= 0,5) ET variation observée
    # d'au moins 0,5 °C sur la fenêtre (sinon c'est du bruit de mesure du DHT11)
    trend_ok = r2 >= 0.5 and abs(a * x_now) >= 0.5
    recent_mean = mean(ys[-5:])

    def at(minutes_ahead):
        # sans tendance nette, la meilleure prévision est la moyenne récente (modèle constant)
        if not trend_ok:
            return recent_mean
        # borné à la plage de mesure physique du DHT11 (0–50 °C)
        return min(50.0, max(0.0, a * (x_now + minutes_ahead) + b))

    breach_in = None
    breach_side = None
    # on n'annonce un dépassement que si la tendance est nette (évite les fausses alertes)
    if tmin <= current <= tmax and abs(a) > 1e-6 and trend_ok:
        target = tmax if a > 0 else tmin
        minutes = (target - (a * x_now + b)) / a
        if 0 <= minutes <= HORIZON_MIN:
            breach_in = round(minutes, 1)
            breach_side = "haut" if a > 0 else "bas"

    if not (tmin <= current <= tmax):
        risk, level = "Incident en cours", "incident"
    elif breach_in is not None and breach_in < 15:
        risk, level = "Élevé", "eleve"
    elif breach_in is not None:
        risk, level = "Moyen", "moyen"
    else:
        risk, level = "Faible", "faible"

    if level == "incident":
        msg = f"Température actuelle {current:.1f} °C hors plage."
    elif breach_in is not None:
        limite = tmax if breach_side == "haut" else tmin
        msg = f"Dépassement de {limite:g} °C prévu dans ≈ {breach_in:g} min si la tendance continue."
    else:
        msg = "Aucun dépassement prévu dans l'heure."

    result.update({
        "ok": True,
        "current": round(current, 2),
        "slope_per_min": round(a, 3),
        "r2": round(r2, 2),
        "forecast_10min": round(at(10), 1),
        "forecast_30min": round(at(30), 1),
        "breach_in_min": breach_in,
        "breach_side": breach_side,
        "risk": risk,
        "risk_level": level,
        "message": msg,
        # points de la droite de régression pour le graphique du dashboard
        "trend_ok": trend_ok,
        "fit": [{"dt": rows[0].dt.isoformat(), "temp": round(b if trend_ok else recent_mean, 2)},
                {"dt": (t0 + timedelta(minutes=x_now + 10)).isoformat(),
                 "temp": round(at(10), 2)}],
    })
    return result


# ---------------------------------------------------------------------------
# B) Détection d'anomalies
# ---------------------------------------------------------------------------
def detect_anomalies(rows):
    anomalies = []
    if rows:
        silence = (timezone.now() - rows[-1].dt).total_seconds()
        if silence > SILENCE_SEC:
            anomalies.append(f"Capteur muet : aucune mesure depuis {int(silence // 60)} min.")
    if len(rows) >= 6:
        prev = [r.temp for r in rows[:-1]]
        last = rows[-1].temp
        sd = pstdev(prev)
        if sd > 0.05:
            z = (last - mean(prev)) / sd
            if abs(z) > 3:
                anomalies.append(f"Valeur aberrante : {last:.1f} °C (z-score = {z:.1f}).")
    if len(rows) >= 2 and abs(rows[-1].temp - rows[-2].temp) > 5:
        anomalies.append(
            f"Saut brutal : {rows[-2].temp:.1f} → {rows[-1].temp:.1f} °C entre deux mesures.")
    return anomalies


# ---------------------------------------------------------------------------
# C) Rapport d'incident
# ---------------------------------------------------------------------------
def _incident_facts(incident):
    tmin, tmax = settings.TEMP_MIN, settings.TEMP_MAX
    measures = Dht11.objects.filter(dt__gte=incident.start_at)
    if incident.end_at:
        measures = measures.filter(dt__lte=incident.end_at)
    temps = [m.temp for m in measures if m.temp is not None]
    hums = [m.hum for m in measures if m.hum is not None]
    ops = []
    for op in incident.operators():
        if op["ack"] or op["comment"]:
            ops.append(f"{op['name']} ({op['role']}) : accusé={'oui' if op['ack'] else 'non'}, "
                       f"commentaire=\"{op['comment'] or '-'}\"")
    return {
        "id": incident.id,
        "debut": timezone.localtime(incident.start_at).strftime("%d/%m/%Y %H:%M:%S"),
        "fin": timezone.localtime(incident.end_at).strftime("%d/%m/%Y %H:%M:%S")
        if incident.end_at else "en cours",
        "duree": incident.duration_display,
        "compteur": incident.counter,
        "tmax": incident.max_temp,
        "tmin": incident.min_temp,
        "plage": f"{tmin:g}–{tmax:g} °C",
        "hum_moy": round(mean(hums), 1) if hums else None,
        "nb_mesures": len(temps),
        "operateurs": ops,
        "trop_chaud": incident.max_temp is not None and incident.max_temp > tmax,
        "trop_froid": incident.min_temp is not None and incident.min_temp < tmin,
    }


def local_report(incident):
    """Système expert à base de règles : toujours disponible, sans Internet."""
    f = _incident_facts(incident)
    lines = [
        f"RÉSUMÉ – Incident #{f['id']}",
        f"Du {f['debut']} au {f['fin']} (durée : {f['duree']}).",
        f"{f['compteur']} mesure(s) hors de la plage {f['plage']}. "
        f"T max = {f['tmax']} °C, T min = {f['tmin']} °C"
        + (f", humidité moyenne = {f['hum_moy']} %." if f["hum_moy"] is not None else "."),
        "",
        "ANALYSE",
    ]
    if f["trop_chaud"]:
        lines.append("- Excursion chaude : rupture de froid possible (porte ouverte, panne du "
                     "compresseur, chargement de produits non pré-refroidis).")
    if f["trop_froid"]:
        lines.append("- Excursion froide : risque de congélation des produits sensibles "
                     "(vaccins, produits frais).")
    sev = "élevée" if f["compteur"] > 6 else "moyenne" if f["compteur"] > 3 else "faible"
    lvl = 3 if f["compteur"] > 6 else 2 if f["compteur"] > 3 else 1
    lines.append(f"- Gravité estimée : {sev} (escalade jusqu'au niveau {lvl} : "
                 f"{__import__('DHT.people', fromlist=['label']).label(lvl)}).")
    if f["operateurs"]:
        lines.append("- Réactions des opérateurs : " + " | ".join(f["operateurs"]))
    else:
        lines.append("- Aucun accusé de réception enregistré : vérifier la procédure d'astreinte.")
    lines += ["", "RECOMMANDATIONS"]
    if f["trop_chaud"]:
        lines.append("1. Vérifier la fermeture des portes et le fonctionnement du groupe froid.")
    if f["trop_froid"]:
        lines.append("1. Contrôler le thermostat et l'emplacement des produits près de l'évaporateur.")
    lines.append("2. Évaluer l'intégrité des produits exposés (durée et amplitude de l'excursion).")
    lines.append("3. Consigner l'incident et planifier une maintenance préventive si récurrent.")
    return "\n".join(lines)


def _prompt(f):
    return (
        "Tu es un expert qualité de la chaîne du froid (produits pharmaceutiques et alimentaires). "
        "Rédige en français un rapport d'incident concis (moins de 180 mots) avec trois parties : "
        "RÉSUMÉ, ANALYSE (cause probable, gravité), RECOMMANDATIONS (3 actions numérotées). "
        "N'invente aucune donnée.\n\n"
        f"Incident #{f['id']} – plage autorisée {f['plage']}\n"
        f"Début : {f['debut']} – Fin : {f['fin']} – Durée : {f['duree']}\n"
        f"Mesures hors plage : {f['compteur']} – T max : {f['tmax']} °C – T min : {f['tmin']} °C\n"
        f"Humidité moyenne : {f['hum_moy']} %\n"
        f"Opérateurs : {'; '.join(f['operateurs']) or 'aucun accusé de réception'}\n"
    )


def _gemini(prompt):
    model = settings.LLM_MODEL or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    r = requests.post(url, params={"key": settings.GEMINI_API_KEY},
                      json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=25)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip(), f"Gemini ({model})"


def _groq(prompt):
    model = settings.LLM_MODEL or "llama-3.3-70b-versatile"
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
        json={"model": model, "messages": [{"role": "user", "content": prompt}],
              "temperature": 0.3},
        timeout=25,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip(), f"Groq ({model})"


def generate_report(incident):
    """Essaie le LLM configuré, sinon bascule sur le moteur de règles local."""
    prompt = _prompt(_incident_facts(incident))
    for enabled, fn in ((settings.GEMINI_API_KEY, _gemini), (settings.GROQ_API_KEY, _groq)):
        if not enabled:
            continue
        try:
            text, source = fn(prompt)
            if text:
                return text, source
        except Exception as exc:
            log.warning("LLM indisponible (%s) : %s", fn.__name__, exc)
    return local_report(incident), "Moteur de règles local (LLM non configuré ou indisponible)"


# ---------------------------------------------------------------------------
# D) Assistant IA conversationnel (questions en langage naturel sur les données)
# ---------------------------------------------------------------------------
def _stats():
    """Contexte factuel envoyé au LLM (ou utilisé par le moteur local)."""
    from django.db.models import Avg, Count, Max, Min
    from .models import Incident

    now = timezone.now()
    day = Dht11.objects.filter(dt__gte=now - timedelta(hours=24), temp__isnull=False)
    agg = day.aggregate(n=Count("id"), avg=Avg("temp"), tmin=Min("temp"), tmax=Max("temp"),
                        hum=Avg("hum"))
    last = Dht11.objects.filter(temp__isnull=False).order_by("-dt").first()
    closed = Incident.objects.filter(is_open=False)
    week = closed.filter(start_at__gte=now - timedelta(days=7))
    open_inc = Incident.objects.filter(is_open=True).first()
    last_inc = closed.order_by("-end_at").first()
    unsigned = closed.filter(signed_by__isnull=True).count()
    return {
        "maintenant": timezone.localtime(now).strftime("%d/%m/%Y %H:%M"),
        "plage": f"{settings.TEMP_MIN:g}–{settings.TEMP_MAX:g} °C",
        "derniere_mesure": (f"{last.temp:.1f} °C / {last.hum:.0f} % à "
                            f"{timezone.localtime(last.dt):%H:%M:%S}") if last else "aucune",
        "mesures_24h": agg["n"],
        "temp_moy_24h": round(agg["avg"], 1) if agg["avg"] is not None else None,
        "temp_min_24h": agg["tmin"], "temp_max_24h": agg["tmax"],
        "hum_moy_24h": round(agg["hum"], 1) if agg["hum"] is not None else None,
        "incidents_total": closed.count(), "incidents_7j": week.count(),
        "incidents_non_signes": unsigned,
        "incident_en_cours": (f"#{open_inc.id} depuis {timezone.localtime(open_inc.start_at):%H:%M}, "
                              f"compteur {open_inc.counter}, T max {open_inc.max_temp} °C")
        if open_inc else "aucun",
        "dernier_incident": (f"#{last_inc.id} le {timezone.localtime(last_inc.start_at):%d/%m à %H:%M}, "
                             f"durée {last_inc.duration_display}, T max {last_inc.max_temp} °C, "
                             f"signé : {'oui' if last_inc.signed_by_id else 'non'}")
        if last_inc else "aucun",
        "prevision": predict().get("message"),
    }


def _local_answer(q, s):
    ql = q.lower()
    has = lambda *w: any(x in ql for x in w)
    if has("bonjour", "salut", "salam", "aide", "help", "quoi", "que peux"):
        return ("Je peux répondre sur : température actuelle, moyenne / min / max sur 24 h, "
                "humidité, incidents (en cours, dernier, nombre, non signés) et prévision.")
    parts = []
    if has("prévi", "prevu", "prévu", "risque", "tendance", "futur", "va "):
        parts.append(f"Prévision IA : {s['prevision']}")
    if has("en cours", "maintenant", "actuel", "état", "etat", "statut", "situation"):
        parts.append(f"Dernière mesure : {s['derniere_mesure']}. Incident en cours : {s['incident_en_cours']}.")
    if has("moyen", "moyenne"):
        parts.append(f"Température moyenne sur 24 h : {s['temp_moy_24h']} °C ({s['mesures_24h']} mesures).")
    if has("max", "plus chaud", "élevée", "elevee"):
        parts.append(f"Température maximale sur 24 h : {s['temp_max_24h']} °C.")
    if has("min", "plus froid", "basse"):
        parts.append(f"Température minimale sur 24 h : {s['temp_min_24h']} °C.")
    if has("humid"):
        parts.append(f"Humidité moyenne sur 24 h : {s['hum_moy_24h']} %.")
    if has("combien", "nombre", "semaine", "incidents"):
        parts.append(f"{s['incidents_total']} incident(s) archivé(s), dont {s['incidents_7j']} "
                     f"sur 7 jours ; {s['incidents_non_signes']} en attente de signature.")
    if has("dernier incident", "dernier"):
        parts.append(f"Dernier incident : {s['dernier_incident']}.")
    if has("sign"):
        parts.append(f"Dossiers en attente de signature du responsable : {s['incidents_non_signes']}.")
    if not parts:
        parts.append(f"Situation : {s['derniere_mesure']} (plage {s['plage']}). "
                     f"Incident en cours : {s['incident_en_cours']}. {s['prevision']}")
    return " ".join(parts)


def chat(question):
    """Répond à une question : LLM avec les statistiques en contexte, sinon moteur local."""
    s = _stats()
    prompt = (
        "Tu es l'assistant IA d'un système de supervision de chaîne du froid (capteur DHT11). "
        "Réponds en français, en 3 phrases maximum, uniquement à partir des données ci-dessous. "
        "Si l'information n'y est pas, dis-le.\n\nDONNÉES :\n"
        + "\n".join(f"- {k} : {v}" for k, v in s.items())
        + f"\n\nQUESTION : {question}"
    )
    for enabled, fn in ((settings.GEMINI_API_KEY, _gemini), (settings.GROQ_API_KEY, _groq)):
        if not enabled:
            continue
        try:
            text, source = fn(prompt)
            if text:
                return text, source
        except Exception as exc:
            log.warning("Assistant LLM indisponible (%s) : %s", fn.__name__, exc)
    return _local_answer(question, s), "Moteur local"
