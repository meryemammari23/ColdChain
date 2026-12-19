"""API REST (Django REST Framework)."""
from django.conf import settings
from django.shortcuts import get_object_or_404
from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .roles import LEVEL_ROLE, can_sign, can_validate, role_of

from . import ai
from .models import Dht11, Incident
from .serializers import Dht11Serializer, IncidentSerializer
from .services import current_incident, ingest_measure


def _to_float(value):
    try:
        return None if value is None or value == "" else float(value)
    except (TypeError, ValueError):
        raise ValueError(value)


class MeasureList(APIView):
    """GET /api/  -> {"data": [...]}  (dernières mesures, ordre chronologique, pour les graphes)."""

    def get(self, request):
        try:
            limit = min(int(request.GET.get("limit", 200)), 5000)
            minutes = int(request.GET.get("minutes", 0))
        except ValueError:
            return Response({"error": "limit et minutes doivent être des entiers"}, status=400)
        qs = Dht11.objects.order_by("-dt")
        if minutes > 0:   # fenêtre temporelle (ex. 30 dernières minutes)
            qs = qs.filter(dt__gte=timezone.now() - timedelta(minutes=minutes))
        rows = list(qs[:limit])[::-1]
        return Response({"data": Dht11Serializer(rows, many=True).data})


class MeasureCreate(APIView):
    """POST /api/post  <- ESP8266  {"temp": 5.2, "hum": 60}
    (accepte aussi {"temperature": .., "humidity": ..} comme le programme MQTT)."""

    def post(self, request):
        if settings.API_KEY:
            key = request.headers.get("X-API-KEY") or request.GET.get("key")
            if key != settings.API_KEY:
                return Response({"error": "clé API invalide"}, status=status.HTTP_401_UNAUTHORIZED)
        data = request.data
        try:
            temp = _to_float(data.get("temp", data.get("temperature")))
            hum = _to_float(data.get("hum", data.get("humidity")))
        except ValueError:
            return Response({"error": "temp et hum doivent être des nombres"}, status=400)
        if temp is None or hum is None:
            return Response({"error": "champs requis : temp, hum"}, status=400)

        measure, incident = ingest_measure(temp, hum)
        payload = Dht11Serializer(measure).data
        payload["incident_open"] = bool(incident and incident.is_open)
        return Response(payload, status=status.HTTP_201_CREATED)


class IncidentStatus(APIView):
    """GET /incident/status/ -> incident ouvert (compteur, opérateurs) ou {"is_open": false}."""

    def get(self, request):
        incident = current_incident()
        if not incident:
            return Response({"is_open": False, "counter": 0})
        return Response(IncidentSerializer(incident).data)


class LoggedInAPIView(APIView):
    """Actions humaines : utilisateur connecté obligatoire (session + jeton CSRF)."""
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


class IncidentUpdateOperator(LoggedInAPIView):
    """POST /incident/update/ {"op": 1, "ack": true, "comment": "..."}
    Niveau 1 = Technicien, niveaux 2 et 3 = Responsable. La validation est signée par le compte."""

    def post(self, request):
        try:
            op = int(request.data.get("op", 1))
        except (TypeError, ValueError):
            op = 1
        if op not in (1, 2, 3):
            return Response({"error": "op doit valoir 1, 2 ou 3"}, status=400)
        if not can_validate(request.user, op):
            return Response({"error": f"Le niveau {op} doit être validé par un compte "
                                      f"« {LEVEL_ROLE[op]} » (vous êtes : {role_of(request.user)})."},
                            status=403)
        incident = current_incident()
        if not incident:
            return Response({"error": "aucun incident ouvert"}, status=400)
        setattr(incident, f"op{op}_ack", bool(request.data.get("ack", False)))
        setattr(incident, f"op{op}_comment", str(request.data.get("comment", ""))[:2000])
        setattr(incident, f"op{op}_saved_at", timezone.now())
        setattr(incident, f"op{op}_by", request.user)
        incident.save()
        return Response(IncidentSerializer(incident).data)


class IncidentSignoff(LoggedInAPIView):
    """POST /incident/<pk>/sign/ {"decision": "...", "comment": "..."} – Responsable uniquement."""

    DECISIONS = ("Produits conformes", "Produits sous surveillance", "Produits à détruire")

    def post(self, request, pk):
        if not can_sign(request.user):
            return Response({"error": "Seul un Responsable peut signer le dossier."}, status=403)
        incident = get_object_or_404(Incident, pk=pk)
        if incident.is_open:
            return Response({"error": "L'incident est encore en cours."}, status=400)
        if incident.signed_by_id:
            return Response({"error": "Ce dossier est déjà signé."}, status=400)
        decision = str(request.data.get("decision", ""))
        if decision not in self.DECISIONS:
            return Response({"error": "Décision invalide."}, status=400)
        incident.signoff_decision = decision
        incident.signoff_comment = str(request.data.get("comment", ""))[:2000]
        incident.signed_by = request.user
        incident.signed_at = timezone.now()
        incident.save()
        return Response(IncidentSerializer(incident).data)


class AIChat(LoggedInAPIView):
    """POST /ai/chat/ {"question": "..."} -> assistant IA sur les données du projet."""

    def post(self, request):
        q = str(request.data.get("question", "")).strip()[:500]
        if not q:
            return Response({"error": "question vide"}, status=400)
        answer, source = ai.chat(q)
        return Response({"answer": answer, "source": source})


class AIPrediction(APIView):
    """GET /ai/prediction/ -> tendance, prévision, risque, anomalies."""

    def get(self, request):
        return Response(ai.predict())


class IncidentAIReport(LoggedInAPIView):
    """POST /incident/<pk>/report/ -> génère (ou régénère) le rapport IA de l'incident."""

    def post(self, request, pk):
        incident = get_object_or_404(Incident, pk=pk)
        text, source = ai.generate_report(incident)
        incident.ai_report = text
        incident.ai_source = source
        incident.ai_report_at = timezone.now()
        incident.save(update_fields=["ai_report", "ai_source", "ai_report_at"])
        return Response({"report": text, "source": source,
                         "generated_at": incident.ai_report_at})


class LedCommand(LoggedInAPIView):
    """POST /led/ {"state": "ON"|"OFF"} -> publication MQTT vers l'ESP8266 (si MQTT activé)."""

    def post(self, request):
        state = str(request.data.get("state", "")).upper()
        if state not in ("ON", "OFF"):
            return Response({"error": "state doit valoir ON ou OFF"}, status=400)
        if not settings.MQTT_ENABLED:
            return Response({"error": "MQTT désactivé (MQTT_ENABLED=0)"}, status=503)
        try:
            import paho.mqtt.publish as publish
            publish.single(settings.MQTT_TOPIC_LED, payload=state, qos=1,
                           hostname=settings.MQTT_HOST, port=settings.MQTT_PORT)
        except Exception as exc:
            return Response({"error": f"broker MQTT injoignable : {exc}"}, status=502)
        return Response({"topic": settings.MQTT_TOPIC_LED, "state": state})
