from django.db import IntegrityError,transaction
from django.utils import timezone
from rest_framework import serializers,mixins,viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied,ValidationError
from rest_framework.response import Response
from apps.organizations.access import resolve_branch
from apps.organizations.models import Membership
from apps.clinical.models import LabRequest,ClinicalAssignment
from .models import LabTest,LabWork,LabActivity

def lab_scope(request,roles):
    branch=resolve_branch(request)
    if not Membership.objects.filter(user=request.user,branch=branch,role__in=roles).exists():
        raise PermissionDenied("Your branch role does not authorize this laboratory action.")
    return branch

class LabTestSerializer(serializers.ModelSerializer):
    class Meta:
        model=LabTest
        fields=["id","code","name","specimen_type","active"]
        read_only_fields=["id"]
    def validate_code(self,value): return value.strip().upper()

class LabTestViewSet(mixins.ListModelMixin,mixins.CreateModelMixin,viewsets.GenericViewSet):
    serializer_class=LabTestSerializer
    def get_queryset(self):
        branch=lab_scope(self.request,[Membership.Role.ADMIN,Membership.Role.LAB_TECH,Membership.Role.PATHOLOGIST])
        return LabTest.objects.filter(branch=branch)
    def perform_create(self,serializer):
        branch=lab_scope(self.request,[Membership.Role.ADMIN])
        try:
            with transaction.atomic(): serializer.save(branch=branch)
        except IntegrityError:
            raise ValidationError({"code":"Test code already exists in this branch."})

class WorkSerializer(serializers.ModelSerializer):
    test_name=serializers.CharField(source="test.name",read_only=True)
    specimen_type=serializers.CharField(source="test.specimen_type",read_only=True)
    approved_by_name=serializers.CharField(source="approved_by.username",read_only=True,default=None)
    class Meta:
        model=LabWork
        fields=["id","test","test_name","specimen_type","sample_id","status","collected_at","result_text","result_at","approved_at","approved_by_name"]

class RequestSerializer(serializers.ModelSerializer):
    patient_name=serializers.CharField(source="encounter.patient.full_name")
    uhid=serializers.CharField(source="encounter.patient.uhid")
    requested_by=serializers.CharField(source="encounter.practitioner.full_name")
    finalized_at=serializers.DateTimeField(source="encounter.finalized_at")
    work=WorkSerializer(source="lab_work",read_only=True,default=None)
    class Meta:
        model=LabRequest
        fields=["id","test_name","instructions","patient_name","uhid","requested_by","finalized_at","work"]

class LabRequestViewSet(mixins.ListModelMixin,viewsets.GenericViewSet):
    serializer_class=RequestSerializer
    def get_queryset(self):
        branch=lab_scope(self.request,[Membership.Role.LAB_TECH,Membership.Role.PATHOLOGIST])
        return LabRequest.objects.filter(encounter__branch=branch,encounter__patient__branch=branch,encounter__status="finalized").select_related("encounter__patient","encounter__practitioner","lab_work__test","lab_work__approved_by").order_by("-encounter__finalized_at","id")
    @action(detail=True,methods=["post"])
    def collect(self,request,pk=None):
        branch=lab_scope(request,[Membership.Role.LAB_TECH])
        ref=self.get_object()
        test_id=serializers.UUIDField().run_validation(request.data.get("test"))
        sample_id=serializers.CharField(max_length=80).run_validation(request.data.get("sample_id")).strip().upper()
        test=LabTest.objects.filter(pk=test_id,branch=branch,active=True).first()
        if not test or ref.test_name.strip().casefold()!=test.name.strip().casefold():
            raise ValidationError({"test":"An active catalogue test must exactly match the finalized request."})
        try:
            with transaction.atomic():
                order=LabRequest.objects.select_for_update().get(pk=ref.pk)
                if LabWork.objects.filter(request=order).exists():
                    raise ValidationError({"request":"Sample already collected for this request."})
                work=LabWork.objects.create(branch=branch,request=order,test=test,sample_id=sample_id,collected_by=request.user)
                LabActivity.objects.create(work=work,user=request.user,action="collect")
        except IntegrityError:
            raise ValidationError({"sample_id":"Sample identifier or request already exists."})
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data,status=201)
    @action(detail=True,methods=["post"],url_path="enter-result")
    def enter_result(self,request,pk=None):
        branch=lab_scope(request,[Membership.Role.LAB_TECH])
        ref=self.get_object()
        result=serializers.CharField(max_length=10000,trim_whitespace=True).run_validation(request.data.get("result_text"))
        with transaction.atomic():
            work=LabWork.objects.select_for_update().filter(branch=branch,request=ref).first()
            if not work or work.status=="approved":
                raise ValidationError({"status":"Collect a sample first. Approved results cannot be edited."})
            work.result_text=result;work.status="result_entered";work.result_at=timezone.now();work.result_by=request.user
            work.save(update_fields=["result_text","status","result_at","result_by"])
            LabActivity.objects.create(work=work,user=request.user,action="enter_result")
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
    @action(detail=True,methods=["post"])
    def approve(self,request,pk=None):
        branch=lab_scope(request,[Membership.Role.PATHOLOGIST])
        ref=self.get_object()
        if request.data.get("verified") is not True:
            raise ValidationError({"verified":"Confirm review of the sample identity and recorded result."})
        with transaction.atomic():
            work=LabWork.objects.select_for_update().filter(branch=branch,request=ref).first()
            if not work or work.status!="result_entered" or not work.result_text.strip():
                raise ValidationError({"status":"A recorded result is required before approval."})
            if work.result_by_id==request.user.id:
                raise PermissionDenied("The result author cannot approve their own entry.")
            work.status="approved";work.approved_at=timezone.now();work.approved_by=request.user
            work.save(update_fields=["status","approved_at","approved_by"])
            LabActivity.objects.create(work=work,user=request.user,action="approve")
        return Response(self.get_serializer(self.get_queryset().get(pk=ref.pk)).data)
    @action(detail=False,methods=["get"],url_path="approved-for-clinician")
    def clinician_reports(self,request):
        branch=lab_scope(request,[Membership.Role.CLINICIAN])
        doctors=ClinicalAssignment.objects.filter(user=request.user,practitioner__department__branch=branch,practitioner__active=True).values_list("practitioner_id",flat=True)
        rows=LabRequest.objects.filter(encounter__branch=branch,encounter__patient__branch=branch,encounter__practitioner_id__in=doctors,encounter__status="finalized",lab_work__branch=branch,lab_work__status="approved").select_related("encounter__patient","encounter__practitioner","lab_work__test","lab_work__approved_by").order_by("-lab_work__approved_at")[:100]
        return Response(self.get_serializer(rows,many=True).data)
