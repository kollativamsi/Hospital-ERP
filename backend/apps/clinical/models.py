import uuid
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models

class ClinicalAssignment(models.Model):
    """Explicit association between a clinician account and a practitioner."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    practitioner = models.ForeignKey("organizations.Practitioner", on_delete=models.PROTECT)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user","practitioner"],name="unique_clinical_assignment")]

class Encounter(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        FINALIZED = "finalized", "Finalized"
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    appointment = models.OneToOneField("appointments.Appointment",on_delete=models.PROTECT,related_name="encounter")
    branch = models.ForeignKey("organizations.Branch",on_delete=models.PROTECT)
    practitioner = models.ForeignKey("organizations.Practitioner",on_delete=models.PROTECT)
    patient = models.ForeignKey("patients.Patient",on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="created_encounters")
    status = models.CharField(max_length=12,choices=Status.choices,default=Status.DRAFT)
    chief_complaint = models.TextField(blank=True,max_length=2000)
    clinical_notes = models.TextField(blank=True,max_length=10000)
    diagnosis = models.TextField(blank=True,max_length=3000)
    treatment_plan = models.TextField(blank=True,max_length=5000)
    follow_up = models.TextField(blank=True,max_length=2000)
    temperature_c = models.DecimalField(max_digits=5,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(0)])
    pulse_bpm = models.PositiveSmallIntegerField(null=True,blank=True)
    respiratory_rate = models.PositiveSmallIntegerField(null=True,blank=True)
    systolic_mmhg = models.PositiveSmallIntegerField(null=True,blank=True)
    diastolic_mmhg = models.PositiveSmallIntegerField(null=True,blank=True)
    spo2_percent = models.DecimalField(max_digits=5,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(0),MaxValueValidator(100)])
    height_cm = models.DecimalField(max_digits=6,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(0)])
    weight_kg = models.DecimalField(max_digits=6,decimal_places=2,null=True,blank=True,validators=[MinValueValidator(0)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finalized_at = models.DateTimeField(null=True,blank=True)
    finalized_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="finalized_encounters")
    class Meta:
        ordering=["-created_at"]

class MedicationEntry(models.Model):
    encounter=models.ForeignKey(Encounter,on_delete=models.CASCADE,related_name="medications")
    medicine=models.CharField(max_length=200)
    instructions=models.CharField(max_length=1000)

class LabRequest(models.Model):
    encounter=models.ForeignKey(Encounter,on_delete=models.CASCADE,related_name="lab_requests")
    test_name=models.CharField(max_length=200)
    instructions=models.CharField(max_length=1000,blank=True)

class EncounterActivity(models.Model):
    encounter=models.ForeignKey(Encounter,on_delete=models.PROTECT,related_name="activities")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    action=models.CharField(max_length=20)
    timestamp=models.DateTimeField(auto_now_add=True)
