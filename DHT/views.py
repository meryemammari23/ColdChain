from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render

from django.contrib.auth import get_user_model

from .models import AlertLog, Dht11, Incident
from .people import operators
from .roles import can_sign, can_validate, role_of


def _ctx(request, **extra):
    user = request.user
    ctx = {
        "temp_min": settings.TEMP_MIN, "temp_max": settings.TEMP_MAX,
        "mqtt_enabled": settings.MQTT_ENABLED,
        "operators": [dict(op, can=can_validate(user, op["n"])) for op in operators()],
        "role": role_of(user),
        "can_sign": can_sign(user),
    }
    ctx.update(extra)
    return ctx


@login_required
def dashboard(request):
    return render(request, "dashboard.html", _ctx(request))


@login_required
def architecture(request):
    return render(request, "architecture.html", _ctx(request))


def latest_json(request):
    last = Dht11.objects.order_by("-dt").values("temp", "hum", "dt").first()
    if not last:
        return JsonResponse({"detail": "no data"}, status=404)
    return JsonResponse({
        "temperature": last["temp"],
        "humidity": last["hum"],
        "timestamp": last["dt"].isoformat(),
    })


@login_required
def graph_temp(request):
    return render(request, "graph_temp.html", _ctx(request))


@login_required
def graph_hum(request):
    return render(request, "graph_hum.html", _ctx(request))


@login_required
def incident_archive(request):
    incidents = Incident.objects.filter(is_open=False).select_related("signed_by").order_by("-end_at")
    return render(request, "incident_archive.html", _ctx(request, incidents=incidents))


@login_required
def incident_detail(request, pk):
    incident = get_object_or_404(Incident, pk=pk)
    return render(request, "incident_detail.html", _ctx(request, incident=incident))


@login_required
def alert_history(request):
    """Historique des alertes, filtrable par destinataire (?pour=<username>) et par type."""
    alerts = AlertLog.objects.prefetch_related("recipients").select_related("incident")
    pour, kind = request.GET.get("pour", ""), request.GET.get("type", "")
    if pour == "moi":
        alerts = alerts.filter(recipients=request.user)
    elif pour:
        alerts = alerts.filter(recipients__username=pour)
    if kind:
        alerts = alerts.filter(kind=kind)
    people = get_user_model().objects.filter(groups__name__in=["Technicien", "Responsable"]).distinct()
    return render(request, "alert_history.html", _ctx(
        request, alerts=alerts[:300], people=people, pour=pour, kind=kind, kinds=AlertLog.KINDS))
