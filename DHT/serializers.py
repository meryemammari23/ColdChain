from rest_framework import serializers
from .models import Dht11, Incident


class Dht11Serializer(serializers.ModelSerializer):
    class Meta:
        model = Dht11
        fields = ["id", "temp", "hum", "dt"]
        read_only_fields = ["id", "dt"]


class IncidentSerializer(serializers.ModelSerializer):
    duration = serializers.CharField(source="duration_display", read_only=True)
    op1_by_name = serializers.SerializerMethodField()
    op2_by_name = serializers.SerializerMethodField()
    op3_by_name = serializers.SerializerMethodField()
    signed_by_name = serializers.SerializerMethodField()

    @staticmethod
    def _n(u):
        return (u.get_full_name() or u.username) if u else None

    def get_op1_by_name(self, o): return self._n(o.op1_by)
    def get_op2_by_name(self, o): return self._n(o.op2_by)
    def get_op3_by_name(self, o): return self._n(o.op3_by)
    def get_signed_by_name(self, o): return self._n(o.signed_by)

    class Meta:
        model = Incident
        fields = "__all__"
