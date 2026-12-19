"""
Données de démonstration RÉALISTES (graphiques lisibles) :

    python manage.py seed_demo --reset            # 6 h d'historique, 1 mesure / minute, 2 incidents
    python manage.py seed_demo --reset --hours 24

Génère une température stable autour de 4,5 °C (petite oscillation du compresseur + bruit léger),
deux ouvertures de porte qui font dépasser 8 °C, les incidents correspondants (accusés,
commentaires, signature du responsable), les rapports IA et l'historique des alertes.
Ensuite, lancer « python manage.py simulate » ou brancher l'ESP8266 pour la suite en direct.
"""
import math
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from DHT.ai import local_report
from DHT.models import AlertLog, Dht11, Incident
from DHT.people import operator
from DHT.services import ESCALATION, NOTIFY

STEP = 60   # secondes entre deux mesures


def _excursion(minute, start, rise, hold, fall, peak, base):
    """Ouverture de porte : montée linéaire, plateau légèrement variable, redescente."""
    t = minute - start
    if t < 0 or t > rise + hold + fall:
        return None
    if t <= rise:
        return base + (peak - base) * (t / rise) ** 1.3
    if t <= rise + hold:
        return peak + 0.25 * math.sin(t)
    return peak - (peak - base) * ((t - rise - hold) / fall) ** 0.8


class Command(BaseCommand):
    help = "Remplit la base avec un historique réaliste (mesures, incidents, alertes)"

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=float, default=6)
        parser.add_argument("--reset", action="store_true", help="efface mesures, incidents et alertes")

    def handle(self, *args, hours, reset, **kw):
        if reset:
            AlertLog.objects.all().delete()
            Incident.objects.all().delete()
            Dht11.objects.all().delete()
        random.seed(7)
        now = timezone.now().replace(microsecond=0)
        n = int(hours * 60)
        t0 = now - timedelta(minutes=n)
        # deux excursions : vers 55 % et 80 % de la période
        ex = [(int(n * 0.55), 9, 6, 12, 10.4), (int(n * 0.80), 8, 3, 9, 9.2)]

        temps, noise = [], 0.0
        for m in range(n):
            noise = 0.7 * noise + random.gauss(0, 0.04)          # bruit lissé (marche aléatoire)
            base = 4.6 + 0.15 * math.sin(2 * math.pi * m / 90) + noise
            val = base
            for start, rise, hold, fall, peak in ex:
                e = _excursion(m, start, rise, hold, fall, peak, base)
                if e is not None:
                    val = e
            temps.append(round(val, 1))

        dt_field = Dht11._meta.get_field("dt")
        dt_field.auto_now_add = False
        try:
            Dht11.objects.bulk_create([
                Dht11(temp=t, hum=round(52 + 4 * math.sin(m / 30) + random.gauss(0, .6), 1),
                      dt=t0 + timedelta(seconds=STEP * m))
                for m, t in enumerate(temps)])
        finally:
            dt_field.auto_now_add = True

        tech, resp = operator(1)["user"], operator(2)["user"]
        runs, cur = [], None
        for m, t in enumerate(temps):                                # périodes hors plage
            if t > 8 or t < 2:
                cur = cur or [m, m]
                cur[1] = m
            elif cur:
                runs.append((cur[0], cur[1], m))
                cur = None

        comments = {1: "Porte de la chambre froide restée ouverte – refermée.",
                    2: "Contrôle du groupe froid OK, surveillance renforcée.",
                    3: "Produits déplacés dans la chambre de secours."}
        for i, (a, b, back) in enumerate(runs):
            when = lambda m: t0 + timedelta(seconds=STEP * m)
            vals = temps[a:b + 1]
            inc = Incident.objects.create(is_open=False, counter=len(vals),
                                          max_temp=max(vals), min_temp=min(vals))
            upd = {"start_at": when(a), "end_at": when(back)}
            for lvl in (1, 2, 3):
                if len(vals) > [0, 0, 3, 6][lvl]:
                    who = tech if lvl == 1 else resp
                    upd.update({f"op{lvl}_ack": True, f"op{lvl}_comment": comments[lvl],
                                f"op{lvl}_by": who, f"op{lvl}_saved_at": when(a + [0, 1, 5, 8][lvl])})
            if i == 0 and resp:
                upd.update(signed_by=resp, signed_at=when(back + 15),
                           signoff_decision="Produits sous surveillance",
                           signoff_comment="Excursion de 15 min à 10 °C : produits gardés en observation 24 h.")
            Incident.objects.filter(pk=inc.pk).update(**upd)
            inc.refresh_from_db()
            inc.ai_report = local_report(inc)
            inc.ai_source = "Moteur de règles local"
            inc.ai_report_at = inc.end_at
            inc.save()
            self._alerts(inc, a, back, vals, when)

        self.stdout.write(self.style.SUCCESS(
            f"{n} mesures sur {hours:g} h · {len(runs)} incident(s) · "
            f"{AlertLog.objects.count()} alerte(s) dans l'historique"))

    def _alerts(self, inc, a, back, vals, when):
        created = AlertLog._meta.get_field("created_at")
        created.auto_now_add = False
        try:
            def add(kind, minute, subject, message, ops, level=None):
                e = AlertLog.objects.create(kind=kind, level=level, incident=None if kind == "predictive" else inc,
                                            subject=subject, message=message, created_at=when(minute),
                                            email_status="démo", telegram_status="démo", ntfy_status="démo")
                users = {operator(o)["user"] for o in ops}
                if 3 in ops:
                    users |= {operator(1)["user"], operator(2)["user"]}
                e.recipients.set([u for u in users if u])

            add("predictive", a - 3, "Cold Chain – ⚠ Alerte prédictive IA",
                "Dépassement de 8 °C prévu dans ≈ 3 min si la tendance continue.", [1])
            for count, lvl in ESCALATION.items():
                if len(vals) >= count:
                    add("escalade", a + count - 1,
                        f"Cold Chain – Incident #{inc.id} – niveau {lvl}",
                        f"Température trop élevée : {vals[count - 1]} °C. Mesures hors plage : {count}.",
                        NOTIFY[lvl], lvl)
            add("fin", back, f"Cold Chain – Incident #{inc.id} terminé",
                f"Retour dans la plage. Durée {inc.duration_display}, T max {inc.max_temp} °C.", [1, 2, 3])
        finally:
            created.auto_now_add = True
