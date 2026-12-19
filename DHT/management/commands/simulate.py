"""
Simulation de mesures directement en base (sans ESP8266) :
    python manage.py simulate                 # une mesure toutes les 5 s (comme l'ESP8266)
    python manage.py simulate --interval 5    # une mesure toutes les 5 s (démo en direct)
    python manage.py simulate --interval 1    # plus rapide
"""
import random
import time

from django.core.management.base import BaseCommand

from DHT.services import ingest_measure


def scenario():
    """Scénario lisible : stable (~4,5 °C) -> porte ouverte (montée) -> incident -> retour."""
    temps, t = [], 4.5
    for _ in range(10):                                   # stable, petites variations
        t += random.uniform(-0.15, 0.15)
        temps.append(round(min(5.2, max(3.9, t)), 1))
    for _ in range(9):                                    # dérive progressive vers 8 °C
        t += random.uniform(0.3, 0.45)
        temps.append(round(t, 1))
    for _ in range(9):                                    # incident : au-dessus de 8 °C
        t = max(8.3, t + random.uniform(-0.1, 0.3))
        temps.append(round(t, 1))
    while t > 4.8:                                        # retour progressif dans la plage
        t -= random.uniform(0.6, 0.9)
        temps.append(round(max(t, 4.6), 1))
    for _ in range(4):
        temps.append(round(4.6 + random.uniform(-0.1, 0.1), 1))
    return temps


class Command(BaseCommand):
    help = "Simule des mesures DHT11 (scénario avec incident)"

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=float, default=5.0,
                            help="secondes entre deux mesures (minimum 1)")

    def handle(self, *args, interval, **kwargs):
        interval = max(1.0, interval)
        for temp in scenario():
            hum = round(random.uniform(45, 65), 1)
            _, incident = ingest_measure(temp, hum)
            flag = f"  [incident #{incident.id} – compteur {incident.counter}]" \
                if incident and incident.is_open else ""
            self.stdout.write(f"{temp:5.1f} °C  {hum:4.1f} %{flag}")
            time.sleep(interval)
        self.stdout.write(self.style.SUCCESS("Simulation terminée – voir /incident/archive/"))
