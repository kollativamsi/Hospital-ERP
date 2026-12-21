from django.db import IntegrityError, transaction
from django.db.models import Exists,OuterRef
from django.utils import timezone
from rest_framework import serializers, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from apps.organizations.access import resolve_branch
from apps.organizations.models import Membership,Practitioner
from apps.clinical.models import ClinicalAssignment
from apps.patients.models import Patient
from .models import Ward,Room,Bed,Admission,BedAllocation

def admin_branch(request):
    branch=resolve_branch(request)
    if not Membership.objects.filter(user=request.user,branch=branch,role=Membership.Role.ADMIN).exists():
        raise PermissionDenied("Only branch administrators can manage facilities.")
    return branch

def scoped_beds(branch):
    return Bed.objects.filter(room__ward__branch=branch)

def available_bed(branch,bed_id):
    bed=scoped_beds(branch).select_for_update().filter(pk=bed_id,active=True).first()
    if not bed or BedAllocation.objects.filter(bed=bed,ended_at__isnull=True).exists():
        raise ValidationError({"bed":"Bed is not available in this branch."})
    return bed

class WardSerializer(serializers.ModelSerializer):
    class Meta:
        model=Ward
        fields=["id","name","code"]
        read_only_fields=["id"]
    def validate_code(self,value): return value.strip().upper()

class RoomSerializer(serializers.ModelSerializer):
    ward=serializers.PrimaryKeyRelatedField(queryset=Ward.objects.none())
    ward_name=serializers.CharField(source="ward.name",read_only=True)
    class Meta:
        model=Room
        fields=["id","name","ward","ward_name"]
        read_only_fields=["id","ward_name"]
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        request=self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["ward"].queryset=Ward.objects.filter(branch=resolve_branch(request))

class BedSerializer(serializers.ModelSerializer):
    room=serializers.PrimaryKeyRelatedField(queryset=Room.objects.none())
    room_name=serializers.CharField(source="room.name",read_only=True)
    ward_name=serializers.CharField(source="room.ward.name",read_only=True)
    occupied=serializers.BooleanField(read_only=True)
    class Meta:
        model=Bed
        fields=["id","label","room","room_name","ward_name","active","occupied"]
        read_only_fields=["id","occupied"]
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        request=self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["room"].queryset=Room.objects.filter(ward__branch=resolve_branch(request))

class FacilityViewSet(mixins.ListModelMixin,mixins.CreateModelMixin,viewsets.GenericViewSet):
    # Hierarchy changes are intentionally not exposed yet to avoid moving occupied beds.
    def perform_create(self,serializer):
        admin_branch(self.request)
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise ValidationError({"detail":"A record with this identifier already exists."})

class WardViewSet(FacilityViewSet):
    serializer_class=WardSerializer
    def get_queryset(self): return Ward.objects.filter(branch=resolve_branch(self.request))
    def perform_create(self,serializer):
        branch=admin_branch(self.request)
        try:
            with transaction.atomic(): serializer.save(branch=branch)
        except IntegrityError:
            raise ValidationError({"code":"Ward code already exists."})

class RoomViewSet(FacilityViewSet):
    serializer_class=RoomSerializer
    def get_queryset(self): return Room.objects.filter(ward__branch=resolve_branch(self.request)).select_related("ward")

class BedViewSet(FacilityViewSet):
    serializer_class=BedSerializer
    def get_queryset(self):
        return scoped_beds(resolve_branch(self.request)).select_related("room__ward").annotate(
            occupied=Exists(BedAllocation.objects.filter(bed_id=OuterRef("pk"),ended_at__isnull=True)))
    @action(detail=True,methods=["post"],url_path="availability")
    def availability(self,request,pk=None):
        branch=admin_branch(request)
        ref=self.get_object()
        active=serializers.BooleanField().run_validation(request.data.get("active"))
        with transaction.atomic():
            bed=scoped_beds(branch).select_for_update().get(pk=ref.pk)
            if not active and BedAllocation.objects.filter(bed=bed,ended_at__isnull=True).exists():
                raise ValidationError({"bed":"An occupied bed cannot be deactivated."})
            bed.active=active;bed.save(update_fields=["active"])
        return Response(self.get_serializer(self.get_queryset().get(pk=bed.pk)).data)

class AllocationSerializer(serializers.ModelSerializer):
    bed_label=serializers.CharField(source="bed.label",read_only=True)
    room_name=serializers.CharField(source="bed.room.name",read_only=True)
    ward_name=serializers.CharField(source="bed.room.ward.name",read_only=True)
    class Meta:
        model=BedAllocation
        fields=["id","bed","bed_label","room_name","ward_name","started_at","ended_at"]

class AdmissionSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source="patient.full_name",read_only=True)
    uhid=serializers.CharField(source="patient.uhid",read_only=True)
    practitioner_name=serializers.CharField(source="practitioner.full_name",read_only=True)
    allocations=AllocationSerializer(many=True,read_only=True)
    patient=serializers.PrimaryKeyRelatedField(queryset=Patient.objects.none())
    practitioner=serializers.PrimaryKeyRelatedField(queryset=Practitioner.objects.none())
    bed=serializers.UUIDField(write_only=True)
    class Meta:
        model=Admission
        fields=["id","patient","patient_name","uhid","practitioner","practitioner_name","status","bed","allocations","admitted_at","clearance_at","discharged_at"]
        read_only_fields=["id","status","admitted_at","clearance_at","discharged_at"]
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        request=self.context.get("request")
        if request and request.user.is_authenticated:
            branch=resolve_branch(request)
            self.fields["patient"].queryset=Patient.objects.filter(branch=branch)
            self.fields["practitioner"].queryset=Practitioner.objects.filter(department__branch=branch,department__active=True,active=True)
    def create(self,validated_data):
        validated_data.pop("bed")
        return Admission.objects.create(**validated_data)

class AdmissionViewSet(mixins.ListModelMixin,mixins.RetrieveModelMixin,mixins.CreateModelMixin,viewsets.GenericViewSet):
    serializer_class=AdmissionSerializer
    def get_queryset(self):
        branch=resolve_branch(self.request)
        return Admission.objects.filter(branch=branch,patient__branch=branch,practitioner__department__branch=branch).select_related("patient","practitioner").prefetch_related("allocations__bed__room__ward")
    def perform_create(self,serializer):
        branch=resolve_branch(self.request,write=True)
        try:
            with transaction.atomic():
                patient=Patient.objects.select_for_update().get(pk=serializer.validated_data["patient"].pk)
                if patient.branch_id!=branch.id or Admission.objects.filter(patient=patient).exclude(status="discharged").exists():
                    raise ValidationError({"patient":"Patient already admitted or unavailable in this branch."})
                bed=available_bed(branch,serializer.validated_data["bed"])
                admission=serializer.save(branch=branch,patient=patient,admitted_by=self.request.user)
                BedAllocation.objects.create(admission=admission,bed=bed,assigned_by=self.request.user)
        except IntegrityError:
            raise ValidationError({"bed":"Patient or bed was allocated by another request."})
    @action(detail=True,methods=["post"],url_path="transfer")
    def transfer(self,request,pk=None):
        branch=resolve_branch(request,write=True)
        ref=self.get_object()
        bed_id=serializers.UUIDField().run_validation(request.data.get("bed"))
        try:
            with transaction.atomic():
                admission=Admission.objects.select_for_update().get(pk=ref.pk)
                if admission.status!="admitted":
                    raise ValidationError({"status":"Only admitted patients can transfer beds."})
                current=admission.allocations.get(ended_at__isnull=True)
                if current.bed_id==bed_id:
                    raise ValidationError({"bed":"Patient already occupies this bed."})
                # Acquire both bed locks in deterministic order.
                list(scoped_beds(branch).filter(pk__in=[current.bed_id,bed_id]).order_by("id").select_for_update())
                bed=available_bed(branch,bed_id)
                current.ended_at=timezone.now();current.save(update_fields=["ended_at"])
                BedAllocation.objects.create(admission=admission,bed=bed,assigned_by=request.user)
        except IntegrityError:
            raise ValidationError({"bed":"Bed was allocated by another request."})
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
    @action(detail=True,methods=["post"],url_path="clear-discharge")
    def clear_discharge(self,request,pk=None):
        branch=resolve_branch(request)
        ref=self.get_object()
        if not Membership.objects.filter(user=request.user,branch=branch,role=Membership.Role.CLINICIAN).exists() or not ClinicalAssignment.objects.filter(user=request.user,practitioner=ref.practitioner,practitioner__active=True).exists():
            raise PermissionDenied("Discharge requires authorization by the assigned clinician.")
        with transaction.atomic():
            admission=Admission.objects.select_for_update().get(pk=ref.pk)
            if admission.status!="admitted":
                raise ValidationError({"status":"Admission is not eligible for discharge authorization."})
            admission.status="cleared";admission.clearance_at=timezone.now();admission.cleared_by=request.user
            admission.save(update_fields=["status","clearance_at","cleared_by"])
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
    @action(detail=True,methods=["post"],url_path="discharge")
    def discharge(self,request,pk=None):
        branch=resolve_branch(request,write=True)
        ref=self.get_object()
        with transaction.atomic():
            admission=Admission.objects.select_for_update().get(pk=ref.pk)
            if admission.status!="cleared":
                raise ValidationError({"status":"Assigned clinician must authorize discharge first."})
            allocation=admission.allocations.get(ended_at__isnull=True)
            scoped_beds(branch).select_for_update().get(pk=allocation.bed_id)
            now=timezone.now()
            allocation.ended_at=now;allocation.save(update_fields=["ended_at"])
            admission.status="discharged";admission.discharged_at=now;admission.discharged_by=request.user
            admission.save(update_fields=["status","discharged_at","discharged_by"])
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
