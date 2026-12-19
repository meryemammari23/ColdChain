from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, views

urlpatterns = [
    # Authentification
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    # Pages
    path("", views.dashboard, name="dashboard"),
    path("architecture/", views.architecture, name="architecture"),
    path("graph_temp/", views.graph_temp, name="graph_temp"),
    path("graph_hum/", views.graph_hum, name="graph_hum"),
    path("incident/archive/", views.incident_archive, name="incident_archive"),
    path("alertes/", views.alert_history, name="alert_history"),
    path("incident/<int:pk>/", views.incident_detail, name="incident_detail"),

    # API mesures (ESP8266 HTTP)
    path("api/", api.MeasureList.as_view(), name="api_list"),
    path("api", api.MeasureList.as_view()),
    path("api/post", api.MeasureCreate.as_view(), name="api_post"),
    path("api/post/", api.MeasureCreate.as_view()),
    path("latest/", views.latest_json, name="latest_json"),

    # API incidents
    path("incident/status/", api.IncidentStatus.as_view(), name="incident_status"),
    path("incident/update/", api.IncidentUpdateOperator.as_view(), name="incident_update"),
    path("incident/<int:pk>/report/", api.IncidentAIReport.as_view(), name="incident_report"),
    path("incident/<int:pk>/sign/", api.IncidentSignoff.as_view(), name="incident_sign"),

    # IA
    path("ai/prediction/", api.AIPrediction.as_view(), name="ai_prediction"),
    path("ai/chat/", api.AIChat.as_view(), name="ai_chat"),

    # Actionneur LED (MQTT, optionnel)
    path("led/", api.LedCommand.as_view(), name="led"),
]
