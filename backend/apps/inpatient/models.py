import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

class Ward(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    branch=models.ForeignKey("organizations.Branch",on_delete=models.PROTECT,related_name="wards")
    name=models.CharField(max_length=120)
    code=models.CharField(max_length=20)
    class Meta:
        ordering=["name"]
        constraints=[models.UniqueConstraint(fields=["branch","code"],name="unique_branch_ward_code")]

class Room(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    ward=models.ForeignKey(Ward,on_delete=models.PROTECT,related_name="rooms")
    name=models.CharField(max_length=100)
    class Meta:
        ordering=["name"]
        constraints=[models.UniqueConstraint(fields=["ward","name"],name="unique_ward_room_name")]

class Bed(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    room=models.ForeignKey(Room,on_delete=models.PROTECT,related_name="beds")
    label=models.CharField(max_length=40)
    active=models.BooleanField(default=True)
    class Meta:
        ordering=["label"]
        constraints=[models.UniqueConstraint(fields=["room","label"],name="unique_room_bed_label")]

class Admission(models.Model):
    class Status(models.TextChoices):
        ADMITTED="admitted","Admitted"
        CLEARED="cleared","Discharge authorized"
        DISCHARGED="discharged","Discharged"
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    branch=models.ForeignKey("organizations.Branch",on_delete=models.PROTECT)
    patient=models.ForeignKey("patients.Patient",on_delete=models.PROTECT)
    practitioner=models.ForeignKey("organizations.Practitioner",on_delete=models.PROTECT)
    status=models.CharField(max_length=15,choices=Status.choices,default=Status.ADMITTED)
    admitted_at=models.DateTimeField(auto_now_add=True)
    admitted_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="admissions_created")
    clearance_at=models.DateTimeField(null=True,blank=True)
    cleared_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="admissions_cleared")
    discharged_at=models.DateTimeField(null=True,blank=True)
    discharged_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="admissions_discharged")
    class Meta:
        ordering=["-admitted_at"]
        constraints=[models.UniqueConstraint(fields=["patient"],condition=~Q(status="discharged"),name="one_active_admission_per_patient")]

class BedAllocation(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    admission=models.ForeignKey(Admission,on_delete=models.PROTECT,related_name="allocations")
    bed=models.ForeignKey(Bed,on_delete=models.PROTECT,related_name="allocations")
    started_at=models.DateTimeField(auto_now_add=True)
    ended_at=models.DateTimeField(null=True,blank=True)
    assigned_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    class Meta:
        ordering=["started_at"]
        constraints=[
            models.UniqueConstraint(fields=["bed"],condition=Q(ended_at__isnull=True),name="one_active_allocation_per_bed"),
            models.UniqueConstraint(fields=["admission"],condition=Q(ended_at__isnull=True),name="one_active_bed_per_admission"),
        ]
