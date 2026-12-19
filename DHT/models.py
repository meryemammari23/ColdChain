from django.conf import settings
from django.db import models


class Dht11(models.Model):
    """Une mesure du capteur DHT11 (étapes TP1 → TP 22 décembre)."""
    temp = models.FloatField(null=True, blank=True)
    hum = models.FloatField(null=True, blank=True)
    dt = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-dt"]
        verbose_name = "Mesure DHT11"

    def __str__(self):
        return f"{self.dt:%d/%m %H:%M:%S} -> T={self.temp}°C, H={self.hum}%"


class Incident(models.Model):
    """Incident de chaîne du froid : température hors plage [TEMP_MIN, TEMP_MAX] (étapes 3 et 4)."""
    start_at = models.DateTimeField(auto_now_add=True)          # début de l'incident
    end_at = models.DateTimeField(null=True, blank=True)        # fin de l'incident
    is_open = models.BooleanField(default=True)

    counter = models.IntegerField(default=0)                    # nb de mesures hors plage
    max_temp = models.FloatField(null=True, blank=True)
    min_temp = models.FloatField(null=True, blank=True)

    # Opérateurs : accusé de réception + commentaire (étape 2 -> persistés en base à l'étape 3)
    op1_ack = models.BooleanField(default=False)
    op2_ack = models.BooleanField(default=False)
    op3_ack = models.BooleanField(default=False)
    op1_comment = models.TextField(blank=True)
    op2_comment = models.TextField(blank=True)
    op3_comment = models.TextField(blank=True)
    op1_saved_at = models.DateTimeField(null=True, blank=True)
    op2_saved_at = models.DateTimeField(null=True, blank=True)
    op3_saved_at = models.DateTimeField(null=True, blank=True)
    # Qui a validé (compte connecté) : traçabilité de la responsabilité
    op1_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name="+")
    op2_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name="+")
    op3_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                               on_delete=models.SET_NULL, related_name="+")

    # Signature du responsable : clôture officielle du dossier d'incident
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name="incidents_signes")
    signed_at = models.DateTimeField(null=True, blank=True)
    signoff_decision = models.CharField(max_length=40, blank=True)
    signoff_comment = models.TextField(blank=True)

    # Partie IA : rapport d'incident
    ai_report = models.TextField(blank=True)
    ai_source = models.CharField(max_length=60, blank=True)
    ai_report_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-start_at"]

    def __str__(self):
        state = "OUVERT" if self.is_open else "FERMÉ"
        return f"Incident #{self.id} ({state}) compteur={self.counter}"

    @property
    def duration_seconds(self):
        if not self.end_at:
            return None
        return int((self.end_at - self.start_at).total_seconds())

    @property
    def duration_display(self):
        s = self.duration_seconds
        if s is None:
            return "en cours"
        h, rem = divmod(s, 3600)
        m, sec = divmod(rem, 60)
        if h:
            return f"{h} h {m:02d} min"
        if m:
            return f"{m} min {sec:02d} s"
        return f"{sec} s"

    def operators(self):
        """Liste pratique pour les templates."""
        from .people import operators
        _ops = operators()
        return [
            {"n": i,
             "name": _ops[i - 1]["name"],
             "role": _ops[i - 1]["role"],
             "ack": getattr(self, f"op{i}_ack"),
             "comment": getattr(self, f"op{i}_comment"),
             "saved_at": getattr(self, f"op{i}_saved_at"),
             "by": getattr(self, f"op{i}_by")}
            for i in (1, 2, 3)
        ]


class AlertLog(models.Model):
    """Historique de toutes les alertes envoyées (qui, quand, pourquoi, par quel canal)."""
    KINDS = [("predictive", "Prédictive IA"), ("escalade", "Escalade"),
             ("fin", "Fin d'incident"), ("autre", "Autre")]
    created_at = models.DateTimeField(auto_now_add=True)
    kind = models.CharField(max_length=20, choices=KINDS, default="autre")
    level = models.PositiveSmallIntegerField(null=True, blank=True)
    incident = models.ForeignKey(Incident, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="alerts")
    subject = models.CharField(max_length=200)
    message = models.TextField()
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="alerts")
    email_status = models.CharField(max_length=60, blank=True)
    telegram_status = models.CharField(max_length=60, blank=True)
    ntfy_status = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%d/%m %H:%M} – {self.subject}"
