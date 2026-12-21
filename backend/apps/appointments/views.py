from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework import serializers, mixins, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.organizations.access import resolve_branch
from apps.organizations.models import Practitioner, Membership
from apps.patients.models import Patient
from .models import AvailabilitySlot, Appointment

TRANSITIONS = {
    "booked": {"checked_in", "cancelled"},
    "checked_in": {"in_consultation", "cancelled"},
    "in_consultation": {"completed"},
    "completed": set(),
    "cancelled": set(),
}

def scoped_date(request):
    raw = request.query_params.get("date")
    if not raw:
        return None
    return serializers.DateField().run_validation(raw)

class SlotSerializer(serializers.ModelSerializer):
    practitioner_name = serializers.CharField(source="practitioner.full_name", read_only=True)
    booked = serializers.BooleanField(read_only=True)
    practitioner = serializers.PrimaryKeyRelatedField(queryset=Practitioner.objects.none())

    class Meta:
        model = AvailabilitySlot
        fields = ["id", "practitioner", "practitioner_name", "starts_at", "active", "booked"]
        read_only_fields = ["id", "booked", "active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["practitioner"].queryset = Practitioner.objects.filter(
                department__branch=resolve_branch(request), department__active=True, active=True)

    def validate_starts_at(self, value):
        local = timezone.localtime(value)
        if local.minute not in (0,30) or local.second or local.microsecond:
            raise ValidationError("Select a 30-minute slot starting at :00 or :30.")
        if value <= timezone.now():
            raise ValidationError("Availability must be in the future.")
        return value

class SlotViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = SlotSerializer
    def get_queryset(self):
        branch = resolve_branch(self.request)
        qs = AvailabilitySlot.objects.filter(practitioner__department__branch=branch).select_related("practitioner")
        date = scoped_date(self.request)
        if date:
            qs = qs.filter(starts_at__date=date)
        else:
            qs = qs.filter(starts_at__date__gte=timezone.localdate())
        return qs.annotate(booked=Exists(Appointment.objects.filter(slot_id=OuterRef("pk")).exclude(status="cancelled")))

    def perform_create(self, serializer):
        branch = resolve_branch(self.request)
        if not Membership.objects.filter(user=self.request.user, branch=branch, role=Membership.Role.ADMIN).exists():
            raise PermissionDenied("Only branch administrators can open availability slots.")
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise ValidationError({"starts_at":"This doctor already has a slot at that time."})

class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    uhid = serializers.CharField(source="patient.uhid", read_only=True)
    practitioner_name = serializers.CharField(source="slot.practitioner.full_name", read_only=True)
    starts_at = serializers.DateTimeField(source="slot.starts_at", read_only=True)
    slot = serializers.PrimaryKeyRelatedField(queryset=AvailabilitySlot.objects.none())
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.none())
    class Meta:
        model = Appointment
        fields = ["id","slot","patient","patient_name","uhid","practitioner_name","starts_at","status","status_changed_at"]
        read_only_fields = ["id","status","status_changed_at"]
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            branch=resolve_branch(request)
            self.fields["slot"].queryset=AvailabilitySlot.objects.filter(practitioner__department__branch=branch)
            self.fields["patient"].queryset=Patient.objects.filter(branch=branch)

class AppointmentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class=AppointmentSerializer
    def get_queryset(self):
        branch=resolve_branch(self.request)
        qs=Appointment.objects.filter(slot__practitioner__department__branch=branch,patient__branch=branch).select_related("patient","slot__practitioner")
        date=scoped_date(self.request)
        return qs.filter(slot__starts_at__date=date) if date else qs.filter(slot__starts_at__date__gte=timezone.localdate())
    def perform_create(self,serializer):
        branch=resolve_branch(self.request,write=True)
        selected=serializer.validated_data["slot"]
        try:
            with transaction.atomic():
                slot=AvailabilitySlot.objects.select_for_update().get(pk=selected.pk)
                if (slot.practitioner.department.branch_id!=branch.id or not slot.active or
                    not slot.practitioner.active or not slot.practitioner.department.active or slot.starts_at<=timezone.now()):
                    raise ValidationError({"slot":"This slot is no longer available."})
                if Appointment.objects.filter(slot=slot).exclude(status="cancelled").exists():
                    raise ValidationError({"slot":"This slot is already booked."})
                patient = Patient.objects.select_for_update().get(pk=serializer.validated_data["patient"].pk)
                if patient.branch_id != branch.id:
                    raise ValidationError({"patient":"Patient is not in this branch."})
                if Appointment.objects.filter(patient=patient,slot__starts_at=slot.starts_at).exclude(status="cancelled").exists():
                    raise ValidationError({"patient":"Patient already has an appointment at this time."})
                serializer.save(slot=slot, patient=patient)
        except IntegrityError:
            raise ValidationError({"slot":"This slot is already booked."})

    @action(detail=True,methods=["post"],url_path="transition")
    def transition(self,request,pk=None):
        branch=resolve_branch(request,write=True)
        target=request.data.get("status")
        if not isinstance(target,str) or target not in Appointment.Status.values:
            raise ValidationError({"status":"Invalid appointment status."})
        # Lock slot then appointment, matching booking's lock order.
        ref=self.get_object()
        with transaction.atomic():
            AvailabilitySlot.objects.select_for_update().get(pk=ref.slot_id)
            appointment=Appointment.objects.select_for_update().get(pk=ref.pk)
            if appointment.patient.branch_id!=branch.id or appointment.slot.practitioner.department.branch_id!=branch.id:
                raise PermissionDenied("Record outside this branch.")
            if hasattr(appointment, "encounter"):
                raise ValidationError({"status":"An active clinical encounter manages this appointment."})
            if target not in TRANSITIONS[appointment.status]:
                raise ValidationError({"status":"This status change is not allowed."})
            if target in ("checked_in","in_consultation","completed") and timezone.localtime(appointment.slot.starts_at).date()!=timezone.localdate():
                raise ValidationError({"status":"Queue actions are available only on the appointment date."})
            appointment.status=target
            appointment.status_changed_at=timezone.now()
            appointment.save(update_fields=["status","status_changed_at"])
        return Response(self.get_serializer(appointment).data,status=status.HTTP_200_OK)
