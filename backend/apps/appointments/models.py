import uuid
from django.db import models
from django.db.models import Q

class AvailabilitySlot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    practitioner = models.ForeignKey("organizations.Practitioner", on_delete=models.PROTECT, related_name="availability_slots")
    starts_at = models.DateTimeField()
    active = models.BooleanField(default=True)
    class Meta:
        ordering = ["starts_at", "practitioner"]
        constraints = [models.UniqueConstraint(fields=["practitioner","starts_at"], name="unique_practitioner_slot")]

class Appointment(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        CHECKED_IN = "checked_in", "Checked in"
        IN_CONSULTATION = "in_consultation", "In consultation"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slot = models.ForeignKey(AvailabilitySlot, on_delete=models.PROTECT, related_name="appointments")
    patient = models.ForeignKey("patients.Patient", on_delete=models.PROTECT, related_name="appointments")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.BOOKED)
    created_at = models.DateTimeField(auto_now_add=True)
    status_changed_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["slot__starts_at", "created_at"]
        constraints = [models.UniqueConstraint(fields=["slot"], condition=~Q(status="cancelled"), name="one_active_booking_per_slot")]
