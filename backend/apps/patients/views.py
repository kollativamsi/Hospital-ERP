from rest_framework import serializers, mixins, viewsets
from rest_framework.pagination import PageNumberPagination
from django.db import IntegrityError, transaction
from .models import Patient
from apps.organizations.access import resolve_branch

class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "uhid", "full_name", "phone", "created_at"]
        read_only_fields = ["id", "created_at"]

class PatientPagination(PageNumberPagination):
    page_size = 25

class PatientViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = PatientSerializer
    pagination_class = PatientPagination
    def get_queryset(self):
        return Patient.objects.filter(branch=resolve_branch(self.request, write=self.action in {"update", "partial_update", "create"}))
    def perform_create(self, serializer):
        branch = resolve_branch(self.request, write=True)
        try:
            with transaction.atomic():
                serializer.save(branch=branch)
        except IntegrityError:
            raise serializers.ValidationError({"uhid": "This UHID already exists in this branch."})
    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise serializers.ValidationError({"uhid": "This UHID already exists in this branch."})
