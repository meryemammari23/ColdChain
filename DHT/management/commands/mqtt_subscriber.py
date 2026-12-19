"""
Subscriber MQTT (mode local avec Mosquitto) :
    python manage.py mqtt_subscriber
Écoute sensors/+/dht11 et passe chaque mesure à la même logique que l'API HTTP
(enregistrement + incidents + alertes).
"""
import json
import time

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand

from DHT.services import ingest_measure


class Command(BaseCommand):
    help = "Subscriber MQTT pour les mesures DHT11"

    def handle(self, *args, **kwargs):
        def on_connect(client, userdata, flags, rc, *extra):
            if rc == 0:
                client.subscribe(settings.MQTT_TOPIC_DHT, qos=1)
                self.stdout.write(self.style.SUCCESS(
                    f"MQTT connecté à {settings.MQTT_HOST}:{settings.MQTT_PORT} "
                    f"– abonné à {settings.MQTT_TOPIC_DHT}"))
            else:
                self.stderr.write(f"Erreur connexion MQTT rc={rc}")

        def on_message(client, userdata, msg):
            try:
                data = json.loads(msg.payload.decode())
                temp = float(data.get("temperature", data.get("temp")))
                hum = float(data.get("humidity", data.get("hum")))
                measure, incident = ingest_measure(temp, hum)
                state = f" – incident #{incident.id} ouvert" if incident and incident.is_open else ""
                self.stdout.write(f"Donnée enregistrée ({msg.topic}) : {temp} °C / {hum} %{state}")
            except Exception as exc:
                self.stderr.write(f"Erreur message ({msg.topic}) : {exc}")

        client = mqtt.Client(client_id="django-coldchain",
                             callback_api_version=mqtt.CallbackAPIVersion.VERSION1)
        client.on_connect = on_connect
        client.on_message = on_message
        client.connect(settings.MQTT_HOST, settings.MQTT_PORT, 60)
        client.loop_start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        finally:
            client.loop_stop()
            client.disconnect()
