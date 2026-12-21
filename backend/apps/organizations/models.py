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
        VIEWER = "viewer", "Read only"
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "branch"], name="unique_user_branch")]
