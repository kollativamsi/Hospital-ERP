from django.db import IntegrityError,transaction
from django.utils import timezone
from rest_framework import serializers,mixins,viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied,ValidationError
from rest_framework.response import Response
from apps.organizations.access import resolve_branch
from apps.organizations.models import Membership
from apps.clinical.models import MedicationEntry
from .models import Medicine,Batch,Dispensation,StockMovement

def inventory_scope(request, *, pharmacist_only=False):
    branch=resolve_branch(request)
    roles=[Membership.Role.PHARMACIST] if pharmacist_only else [Membership.Role.PHARMACIST,Membership.Role.ADMIN]
    if not Membership.objects.filter(user=request.user,branch=branch,role__in=roles).exists():
        raise PermissionDenied("Pharmacy access requires the appropriate branch role.")
    return branch

class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model=Medicine
        fields=["id","name","code","unit","active"]
        read_only_fields=["id"]
    def validate_code(self,value): return value.strip().upper()

class MedicineViewSet(mixins.ListModelMixin,mixins.CreateModelMixin,viewsets.GenericViewSet):
    serializer_class=MedicineSerializer
    def get_queryset(self): return Medicine.objects.filter(branch=inventory_scope(self.request))
    def perform_create(self,serializer):
        branch=inventory_scope(self.request)
        try:
            with transaction.atomic(): serializer.save(branch=branch)
        except IntegrityError:
            raise ValidationError({"code":"Medicine code already exists in this branch."})
    @action(detail=True,methods=["post"])
    def availability(self,request,pk=None):
        ref=self.get_object()
        active=serializers.BooleanField().run_validation(request.data.get("active"))
        Medicine.objects.filter(pk=ref.pk).update(active=active)
        return Response(self.get_serializer(self.get_object()).data)

class BatchSerializer(serializers.ModelSerializer):
    medicine=serializers.PrimaryKeyRelatedField(queryset=Medicine.objects.none())
    medicine_name=serializers.CharField(source="medicine.name",read_only=True)
    medicine_unit=serializers.CharField(source="medicine.unit",read_only=True)
    expired=serializers.SerializerMethodField()
    class Meta:
        model=Batch
        fields=["id","medicine","medicine_name","medicine_unit","batch_number","expiry_date","quantity","expired"]
        read_only_fields=["id","quantity","expired"]
    def get_expired(self,obj): return obj.expiry_date<=timezone.localdate()
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        request=self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["medicine"].queryset=Medicine.objects.filter(branch=inventory_scope(request),active=True)
    def validate_expiry_date(self,value):
        if value<=timezone.localdate(): raise ValidationError("New batches must have a future expiry date.")
        return value

class BatchViewSet(mixins.ListModelMixin,mixins.CreateModelMixin,viewsets.GenericViewSet):
    serializer_class=BatchSerializer
    def get_queryset(self): return Batch.objects.filter(medicine__branch=inventory_scope(self.request)).select_related("medicine")
    def perform_create(self,serializer):
        inventory_scope(self.request)
        try:
            with transaction.atomic(): serializer.save()
        except IntegrityError:
            raise ValidationError({"batch_number":"Batch already exists for this medicine."})
    @action(detail=True,methods=["post"])
    def receive(self,request,pk=None):
        ref=self.get_object()
        quantity=serializers.IntegerField(min_value=1,max_value=1000000).run_validation(request.data.get("quantity"))
        reference=serializers.CharField(max_length=100,allow_blank=False).run_validation(request.data.get("reference"))
        with transaction.atomic():
            medicine=Medicine.objects.select_for_update().get(pk=ref.medicine_id)
            batch=Batch.objects.select_for_update().get(pk=ref.pk)
            if batch.expiry_date<=timezone.localdate() or not medicine.active:
                raise ValidationError({"batch":"Expired or inactive stock cannot be received."})
            if batch.quantity+quantity>2147483647: raise ValidationError({"quantity":"Stock limit exceeded."})
            batch.quantity+=quantity;batch.save(update_fields=["quantity"])
            StockMovement.objects.create(batch=batch,kind="receipt",quantity=quantity,balance=batch.quantity,reference=reference,created_by=request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)

class MovementSerializer(serializers.ModelSerializer):
    medicine=serializers.CharField(source="batch.medicine.name")
    batch_number=serializers.CharField(source="batch.batch_number")
    class Meta:
        model=StockMovement
        fields=["id","medicine","batch_number","kind","quantity","balance","reference","created_at"]

class MovementViewSet(mixins.ListModelMixin,viewsets.GenericViewSet):
    serializer_class=MovementSerializer
    def get_queryset(self):
        return StockMovement.objects.filter(batch__medicine__branch=inventory_scope(self.request)).select_related("batch__medicine")[:500]

class OrderSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source="encounter.patient.full_name")
    uhid=serializers.CharField(source="encounter.patient.uhid")
    prescriber=serializers.CharField(source="encounter.practitioner.full_name")
    finalized_at=serializers.DateTimeField(source="encounter.finalized_at")
    dispensed=serializers.SerializerMethodField()
    class Meta:
        model=MedicationEntry
        fields=["id","medicine","instructions","patient_name","uhid","prescriber","finalized_at","dispensed"]
    def get_dispensed(self,obj):
        return hasattr(obj,"dispensation")

class OrderViewSet(mixins.ListModelMixin,viewsets.GenericViewSet):
    serializer_class=OrderSerializer
    def get_queryset(self):
        branch=inventory_scope(self.request,pharmacist_only=True)
        return MedicationEntry.objects.filter(encounter__branch=branch,encounter__patient__branch=branch,encounter__status="finalized").select_related("encounter__patient","encounter__practitioner","dispensation").order_by("-encounter__finalized_at","id")
    @action(detail=True,methods=["post"])
    def dispense(self,request,pk=None):
        ref=self.get_object()
        branch=inventory_scope(request,pharmacist_only=True)
        batch_id=serializers.UUIDField().run_validation(request.data.get("batch"))
        quantity=serializers.IntegerField(min_value=1,max_value=1000000).run_validation(request.data.get("quantity"))
        if request.data.get("verified") is not True:
            raise ValidationError({"verified":"Pharmacist must confirm verification of order, product and quantity."})
        try:
            with transaction.atomic():
                order=MedicationEntry.objects.select_for_update().get(pk=ref.pk)
                if Dispensation.objects.filter(order=order).exists():
                    raise ValidationError({"order":"This order already has a dispensing record."})
                selected=Batch.objects.filter(pk=batch_id,medicine__branch=branch).first()
                if not selected: raise ValidationError({"batch":"Batch not available in this branch."})
                medicine=Medicine.objects.select_for_update().get(pk=selected.medicine_id)
                batch=Batch.objects.select_for_update().get(pk=selected.pk)
                if order.medicine.strip().casefold()!=medicine.name.strip().casefold():
                    raise ValidationError({"batch":"Medicine presentation does not exactly match the clinician record."})
                if not medicine.active or batch.expiry_date<=timezone.localdate() or batch.quantity<quantity:
                    raise ValidationError({"batch":"Stock is unavailable, expired, inactive or insufficient."})
                issue=Dispensation.objects.create(order=order,batch=batch,quantity=quantity,pharmacist=request.user)
                batch.quantity-=quantity;batch.save(update_fields=["quantity"])
                StockMovement.objects.create(batch=batch,kind="dispense",quantity=quantity,balance=batch.quantity,dispensation=issue,reference=str(issue.id),created_by=request.user)
        except IntegrityError:
            raise ValidationError({"order":"An order or stock update conflicted with another request."})
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
