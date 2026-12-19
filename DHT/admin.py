from django.contrib import admin

from .models import AlertLog, Dht11, Incident


@admin.register(Dht11)
class Dht11Admin(admin.ModelAdmin):
    list_display = ("id", "temp", "hum", "dt")
    list_filter = ("dt",)


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("id", "is_open", "start_at", "end_at", "counter", "max_temp", "min_temp",
                    "op1_ack", "op1_by", "op2_ack", "op2_by", "signed_by", "signoff_decision")
    list_filter = ("is_open",)
    readonly_fields = ("start_at",)


@admin.register(AlertLog)
class AlertLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "level", "subject", "email_status", "telegram_status", "ntfy_status")
    list_filter = ("kind", "recipients")
