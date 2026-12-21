from django.db import transaction, IntegrityError
from django.utils import timezone
from rest_framework import serializers, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.appointments.models import Appointment, AvailabilitySlot
from apps.organizations.models import Membership
from apps.organizations.access import resolve_branch
from .models import ClinicalAssignment, Encounter, EncounterActivity, MedicationEntry, LabRequest

def clinician_scope(request):
    branch=resolve_branch(request)
    if not Membership.objects.filter(user=request.user,branch=branch,role=Membership.Role.CLINICIAN).exists():
        raise PermissionDenied("Clinical access requires an assigned clinician account.")
    doctors=ClinicalAssignment.objects.filter(user=request.user,practitioner__department__branch=branch,
        practitioner__active=True,practitioner__department__active=True).values_list("practitioner_id",flat=True)
    return branch, doctors

def activity(encounter,user,action):
    EncounterActivity.objects.create(encounter=encounter,user=user,action=action)

class MedicationSerializer(serializers.ModelSerializer):
    class Meta:
        model=MedicationEntry
        fields=["medicine","instructions"]

class LabSerializer(serializers.ModelSerializer):
    class Meta:
        model=LabRequest
        fields=["test_name","instructions"]

class EncounterSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source="patient.full_name",read_only=True)
    uhid=serializers.CharField(source="patient.uhid",read_only=True)
    practitioner_name=serializers.CharField(source="practitioner.full_name",read_only=True)
    appointment=serializers.PrimaryKeyRelatedField(read_only=True)
    medications=MedicationSerializer(many=True,required=False,max_length=50)
    lab_requests=LabSerializer(many=True,required=False,max_length=50)
    class Meta:
        model=Encounter
        fields=["id","appointment","patient","patient_name","uhid","practitioner","practitioner_name","status",
            "chief_complaint","clinical_notes","diagnosis","treatment_plan","follow_up","temperature_c",
            "pulse_bpm","respiratory_rate","systolic_mmhg","diastolic_mmhg","spo2_percent","height_cm","weight_kg",
            "medications","lab_requests","created_at","updated_at","finalized_at"]
        read_only_fields=["id","patient","practitioner","status","created_at","updated_at","finalized_at"]

    def update(self,instance,validated_data):
        medications=validated_data.pop("medications",None)
        labs=validated_data.pop("lab_requests",None)
        instance=super().update(instance,validated_data)
        if medications is not None:
            instance.medications.all().delete()
            MedicationEntry.objects.bulk_create([MedicationEntry(encounter=instance,**item) for item in medications])
        if labs is not None:
            instance.lab_requests.all().delete()
            LabRequest.objects.bulk_create([LabRequest(encounter=instance,**item) for item in labs])
        return instance

class EncounterViewSet(mixins.ListModelMixin,mixins.RetrieveModelMixin,mixins.UpdateModelMixin,viewsets.GenericViewSet):
    serializer_class=EncounterSerializer
    def get_queryset(self):
        branch, doctors=clinician_scope(self.request)
        return Encounter.objects.filter(branch=branch,patient__branch=branch,practitioner_id__in=doctors).select_related("patient","practitioner").prefetch_related("medications","lab_requests")
    def list(self,request,*args,**kwargs):
        # List returns summary only, not full charts.
        rows=self.get_queryset()[:100]
        return Response([{"id":str(e.id),"patient":str(e.patient_id),"patient_name":e.patient.full_name,"uhid":e.patient.uhid,
            "practitioner_name":e.practitioner.full_name,"status":e.status,"created_at":e.created_at} for e in rows])
    def retrieve(self,request,*args,**kwargs):
        encounter=self.get_object()
        activity(encounter,request.user,"read")
        return Response(self.get_serializer(encounter).data)
    def update(self,request,*args,**kwargs):
        ref=self.get_object()
        with transaction.atomic():
            encounter=Encounter.objects.select_for_update().get(pk=ref.pk)
            if encounter.status!=Encounter.Status.DRAFT:
                raise ValidationError({"status":"Finalized encounters cannot be edited."})
            serializer=self.get_serializer(encounter,data=request.data,partial=kwargs.pop("partial",False))
            serializer.is_valid(raise_exception=True)
            serializer.save()
            activity(encounter,request.user,"update")
        return Response(serializer.data)

    @action(detail=False,methods=["get"],url_path="eligible")
    def eligible(self,request):
        branch, doctors=clinician_scope(request)
        rows=Appointment.objects.filter(patient__branch=branch,slot__practitioner__department__branch=branch,
            slot__practitioner_id__in=doctors,slot__starts_at__date=timezone.localdate(),encounter__isnull=True,
            status__in=["checked_in","in_consultation"]).select_related("patient","slot__practitioner")
        return Response([{"id":str(a.id),"patient_name":a.patient.full_name,"uhid":a.patient.uhid,
            "practitioner_name":a.slot.practitioner.full_name,"starts_at":a.slot.starts_at} for a in rows])
    @action(detail=False,methods=["post"],url_path="start")
    def start(self,request):
        branch,doctors=clinician_scope(request)
        appointment_id=serializers.UUIDField().run_validation(request.data.get("appointment"))
        ref=Appointment.objects.filter(pk=appointment_id,patient__branch=branch,slot__practitioner__department__branch=branch,
            slot__practitioner_id__in=doctors).first()
        if not ref:
            raise PermissionDenied("Appointment not available to this clinician.")
        try:
            with transaction.atomic():
                AvailabilitySlot.objects.select_for_update().get(pk=ref.slot_id)
                appointment=Appointment.objects.select_for_update().get(pk=ref.pk)
                if appointment.status not in ["checked_in","in_consultation"] or timezone.localtime(appointment.slot.starts_at).date()!=timezone.localdate():
                    raise ValidationError({"appointment":"Check in today's appointment before starting an encounter."})
                encounter,created=Encounter.objects.get_or_create(appointment=appointment,defaults={"branch":branch,
                    "patient":appointment.patient,"practitioner":appointment.slot.practitioner,"created_by":request.user})
                if not created:
                    raise ValidationError({"appointment":"This appointment already has an encounter."})
                appointment.status="in_consultation";appointment.status_changed_at=timezone.now()
                appointment.save(update_fields=["status","status_changed_at"])
                activity(encounter,request.user,"start")
        except IntegrityError:
            raise ValidationError({"appointment":"This appointment already has an encounter."})
        return Response(self.get_serializer(encounter).data,status=201)
    @action(detail=True,methods=["post"],url_path="finalize")
    def finalize(self,request,pk=None):
        ref=self.get_object()
        with transaction.atomic():
            AvailabilitySlot.objects.select_for_update().get(pk=ref.appointment.slot_id)
            appointment=Appointment.objects.select_for_update().get(pk=ref.appointment_id)
            encounter=Encounter.objects.select_for_update().get(pk=ref.pk)
            if encounter.status!=Encounter.Status.DRAFT:
                raise ValidationError({"status":"Encounter is already finalized."})
            if not encounter.clinical_notes.strip():
                raise ValidationError({"clinical_notes":"Save clinical notes before finalizing."})
            if appointment.status!="in_consultation":
                raise ValidationError({"appointment":"Appointment is not in consultation."})
            encounter.status=Encounter.Status.FINALIZED;encounter.finalized_at=timezone.now();encounter.finalized_by=request.user
            encounter.save(update_fields=["status","finalized_at","finalized_by","updated_at"])
            appointment.status="completed";appointment.status_changed_at=timezone.now()
            appointment.save(update_fields=["status","status_changed_at"])
            activity(encounter,request.user,"finalize")
        return Response(self.get_serializer(encounter).data)
