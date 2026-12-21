import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

class Medicine(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    branch=models.ForeignKey("organizations.Branch",on_delete=models.PROTECT)
    name=models.CharField(max_length=200,help_text="Exact medicine presentation, including strength and form")
    code=models.CharField(max_length=40)
    unit=models.CharField(max_length=40)
    active=models.BooleanField(default=True)
    class Meta:
        ordering=["name"]
        constraints=[models.UniqueConstraint(fields=["branch","code"],name="unique_branch_medicine_code")]

class Batch(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    medicine=models.ForeignKey(Medicine,on_delete=models.PROTECT,related_name="batches")
    batch_number=models.CharField(max_length=80)
    expiry_date=models.DateField()
    quantity=models.PositiveIntegerField(default=0)
    class Meta:
        ordering=["expiry_date","batch_number"]
        constraints=[models.UniqueConstraint(fields=["medicine","batch_number"],name="unique_medicine_batch"),
            models.CheckConstraint(condition=Q(quantity__gte=0),name="batch_quantity_nonnegative")]

class Dispensation(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    order=models.OneToOneField("clinical.MedicationEntry",on_delete=models.PROTECT,related_name="dispensation")
    batch=models.ForeignKey(Batch,on_delete=models.PROTECT)
    quantity=models.PositiveIntegerField()
    pharmacist=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(quantity__gt=0),name="dispensation_quantity_positive")]

class StockMovement(models.Model):
    class Kind(models.TextChoices):
        RECEIPT="receipt","Receipt"
        DISPENSE="dispense","Dispense"
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    batch=models.ForeignKey(Batch,on_delete=models.PROTECT,related_name="movements")
    kind=models.CharField(max_length=12,choices=Kind.choices)
    quantity=models.PositiveIntegerField()
    balance=models.PositiveIntegerField()
    reference=models.CharField(max_length=100,blank=True)
    dispensation=models.OneToOneField(Dispensation,on_delete=models.PROTECT,null=True,blank=True)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering=["-created_at"]
        constraints=[models.CheckConstraint(condition=Q(quantity__gt=0),name="stock_movement_quantity_positive")]
