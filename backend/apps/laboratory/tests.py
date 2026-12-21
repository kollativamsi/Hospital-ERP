from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.organizations.models import Organization,Hospital,Branch,Membership,Department,Practitioner
from apps.patients.models import Patient
from apps.appointments.models import Appointment,AvailabilitySlot
from apps.clinical.models import Encounter,LabRequest,ClinicalAssignment
from .models import LabTest,LabWork,LabActivity

class LaboratoryTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.tech=U.objects.create_user(username="lab-tech")
        self.path=U.objects.create_user(username="pathologist")
        self.admin=U.objects.create_user(username="admin")
        self.clinician=U.objects.create_user(username="clinician")
        self.other_clinician=U.objects.create_user(username="other-clinician")
        org=Organization.objects.create(name="Demo");h=Hospital.objects.create(organization=org,name="Demo")
        self.branch=Branch.objects.create(hospital=h,name="A");self.other=Branch.objects.create(hospital=h,name="B")
        for user,role in [(self.tech,"lab_tech"),(self.path,"pathologist"),(self.admin,"admin"),(self.clinician,"clinician"),(self.other_clinician,"clinician")]:
            Membership.objects.create(user=user,branch=self.branch,role=role)
        dep=Department.objects.create(branch=self.branch,name="General",code="GEN")
        doctor=Practitioner.objects.create(department=dep,full_name="Demo Doctor",registration_number="D1")
        ClinicalAssignment.objects.create(user=self.clinician,practitioner=doctor)
        patient=Patient.objects.create(branch=self.branch,full_name="Demo Patient",uhid="P1")
        slot=AvailabilitySlot.objects.create(practitioner=doctor,starts_at=timezone.now())
        appointment=Appointment.objects.create(slot=slot,patient=patient,status="completed")
        self.encounter=Encounter.objects.create(appointment=appointment,branch=self.branch,practitioner=doctor,patient=patient,created_by=self.clinician,status="finalized",finalized_at=timezone.now())
        self.order=LabRequest.objects.create(encounter=self.encounter,test_name="Demo test A")
        self.test=LabTest.objects.create(branch=self.branch,code="T1",name="Demo test A",specimen_type="Synthetic sample")
        self.other_test=LabTest.objects.create(branch=self.other,code="T1",name="Demo test A",specimen_type="Synthetic sample")
        self.client=APIClient();self.client.force_authenticate(self.tech)
    def url(self,module="lab-requests",record=None,action=None,branch=None):
        return f"/api/v1/{module}/"+(f"{record}/" if record else "")+(f"{action}/" if action else "")+f"?branch={branch or self.branch.id}"
    def collect(self,test=None,sample="SAMPLE-1"):
        return self.client.post(self.url(record=self.order.id,action="collect"),{"test":str(test or self.test.id),"sample_id":sample})
    def enter(self):
        return self.client.post(self.url(record=self.order.id,action="enter-result"),{"result_text":"Synthetic recorded result"})
    def approve(self,verified=True):
        return self.client.post(self.url(record=self.order.id,action="approve"),{"verified":verified},format="json")
    def test_scope_and_catalogue(self):
        self.assertEqual(len(self.client.get(self.url("lab-tests")).json()),1)
        self.assertEqual(self.client.get(self.url("lab-tests",branch=self.other.id)).status_code,404)
        self.assertEqual(self.client.post(self.url("lab-tests"),{"code":"T2","name":"Other","specimen_type":"Demo"}).status_code,403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(self.url("lab-tests"),{"code":"T2","name":"Other","specimen_type":"Demo"}).status_code,201)
        self.assertEqual(self.client.get(self.url()).status_code,403)
    def test_exact_match_and_other_branch(self):
        self.assertEqual(self.collect(self.other_test.id).status_code,400)
        self.test.name="Different";self.test.save()
        self.assertEqual(self.collect().status_code,400)
    def test_draft_request_hidden(self):
        self.encounter.status="draft";self.encounter.save()
        self.assertEqual(self.client.get(self.url()).json(),[])
        self.assertEqual(self.collect().status_code,404)
    def test_collect_and_duplicate_sample(self):
        self.assertEqual(self.collect().status_code,201)
        self.assertEqual(self.collect().status_code,400)
        second=LabRequest.objects.create(encounter=self.encounter,test_name=self.test.name)
        response=self.client.post(self.url(record=second.id,action="collect"),{"test":str(self.test.id),"sample_id":"sample-1"})
        self.assertEqual(response.status_code,400)
    def test_approval_roles_and_immutability(self):
        self.assertEqual(self.enter().status_code,400)
        self.collect()
        self.assertEqual(self.enter().status_code,200)
        self.assertEqual(self.approve().status_code,403)
        self.client.force_authenticate(self.path)
        self.assertEqual(self.approve(False).status_code,400)
        self.assertEqual(self.approve().status_code,200)
        self.assertEqual(self.approve().status_code,400)
        self.client.force_authenticate(self.tech)
        self.assertEqual(self.enter().status_code,400)
        self.assertEqual(LabActivity.objects.count(),3)
        self.assertEqual(LabWork.objects.get().status,"approved")
    def test_only_assigned_clinician_sees_approved(self):
        self.collect();self.enter()
        self.client.force_authenticate(self.clinician)
        url=self.url(action="approved-for-clinician")
        self.assertEqual(self.client.get(url).json(),[])
        self.client.force_authenticate(self.path);self.approve()
        self.client.force_authenticate(self.clinician)
        self.assertEqual(len(self.client.get(url).json()),1)
        self.assertEqual(self.client.get(self.url()).status_code,403)
        self.client.force_authenticate(self.other_clinician)
        self.assertEqual(self.client.get(url).json(),[])
    def test_approver_cannot_be_result_author(self):
        self.collect();self.enter()
        membership=Membership.objects.get(user=self.tech,branch=self.branch);membership.role="pathologist";membership.save()
        self.assertEqual(self.approve().status_code,403)
