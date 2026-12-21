import uuid
from django.conf import settings
from django.db import models

class Organization(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=160)
    def __str__(self): return self.name

class Hospital(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="hospitals")
    name = models.CharField(max_length=160)
    def __str__(self): return self.name

class Branch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hospital = models.ForeignKey(Hospital, on_delete=models.PROTECT, related_name="branches")
    name = models.CharField(max_length=160)
    city = models.CharField(max_length=100, blank=True)
    def __str__(self): return self.name

class Membership(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Branch administrator"
        RECEPTIONIST = "receptionist", "Receptionist"
        CLINICIAN = "clinician", "Clinician"
        PHARMACIST = "pharmacist", "Pharmacist"
        LAB_TECH = "lab_tech", "Lab technician"
        PATHOLOGIST = "pathologist", "Pathologist"
        VIEWER = "viewer", "Read only"
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "branch"], name="unique_user_branch")]

class Department(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT, related_name="departments")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20)
    active = models.BooleanField(default=True)
    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["branch", "code"], name="unique_branch_department_code")]
    def __str__(self): return self.name

class Practitioner(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="practitioners")
    full_name = models.CharField(max_length=160)
    registration_number = models.CharField(max_length=80)
    specialty = models.CharField(max_length=120, blank=True)
    active = models.BooleanField(default=True)
    class Meta:
        ordering = ["full_name"]
        constraints = [models.UniqueConstraint(fields=["department", "registration_number"], name="unique_department_registration")]
    def __str__(self): return self.full_name
