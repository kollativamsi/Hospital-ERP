import uuid
from django.conf import settings
from django.db import models

class LabTest(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    branch=models.ForeignKey("organizations.Branch",on_delete=models.PROTECT)
    code=models.CharField(max_length=40)
    name=models.CharField(max_length=200)
    specimen_type=models.CharField(max_length=100)
    active=models.BooleanField(default=True)
    class Meta:
        ordering=["name"]
        constraints=[models.UniqueConstraint(fields=["branch","code"],name="unique_branch_lab_test_code")]

class LabWork(models.Model):
    class Status(models.TextChoices):
        COLLECTED="collected","Collected"
        RESULT_ENTERED="result_entered","Result entered"
        APPROVED="approved","Approved"
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    branch=models.ForeignKey("organizations.Branch",on_delete=models.PROTECT)
    request=models.OneToOneField("clinical.LabRequest",on_delete=models.PROTECT,related_name="lab_work")
    test=models.ForeignKey(LabTest,on_delete=models.PROTECT)
    sample_id=models.CharField(max_length=80)
    status=models.CharField(max_length=20,choices=Status.choices,default=Status.COLLECTED)
    collected_at=models.DateTimeField(auto_now_add=True)
    collected_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="collected_samples")
    result_text=models.TextField(blank=True,max_length=10000)
    result_at=models.DateTimeField(null=True,blank=True)
    result_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="entered_lab_results")
    approved_at=models.DateTimeField(null=True,blank=True)
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name="approved_lab_results")
    class Meta:
        ordering=["-collected_at"]
        constraints=[models.UniqueConstraint(fields=["branch","sample_id"],name="unique_branch_lab_sample")]

class LabActivity(models.Model):
    work=models.ForeignKey(LabWork,on_delete=models.PROTECT,related_name="activities")
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    action=models.CharField(max_length=30)
    timestamp=models.DateTimeField(auto_now_add=True)
