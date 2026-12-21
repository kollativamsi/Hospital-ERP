from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from apps.organizations.models import Organization,Hospital,Branch,Department,Practitioner,Membership
from apps.clinical.models import ClinicalAssignment
from apps.patients.models import Patient
from .models import Ward,Room,Bed,Admission,BedAllocation

class InpatientTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.admin=User.objects.create_user(username="admin-ipd")
        self.reception=User.objects.create_user(username="reception-ipd")
        self.clinician=User.objects.create_user(username="doctor-ipd")
        self.viewer=User.objects.create_user(username="viewer-ipd")
        org=Organization.objects.create(name="Demo");hospital=Hospital.objects.create(organization=org,name="Demo")
        self.branch=Branch.objects.create(hospital=hospital,name="A");self.other=Branch.objects.create(hospital=hospital,name="B")
        for u,role in [(self.admin,"admin"),(self.reception,"receptionist"),(self.clinician,"clinician"),(self.viewer,"viewer")]:
            Membership.objects.create(user=u,branch=self.branch,role=role)
        dep=Department.objects.create(branch=self.branch,name="General",code="GEN")
        self.doctor=Practitioner.objects.create(department=dep,full_name="Demo Doctor",registration_number="D1")
        ClinicalAssignment.objects.create(user=self.clinician,practitioner=self.doctor)
        self.patient=Patient.objects.create(branch=self.branch,full_name="Demo Patient",uhid="P1")
        self.patient2=Patient.objects.create(branch=self.branch,full_name="Demo Patient B",uhid="P2")
        self.hidden=Patient.objects.create(branch=self.other,full_name="Hidden",uhid="P3")
        self.ward=Ward.objects.create(branch=self.branch,name="General",code="G")
        room=Room.objects.create(ward=self.ward,name="101")
        self.bed=Bed.objects.create(room=room,label="A");self.bed2=Bed.objects.create(room=room,label="B")
        self.other_ward=Ward.objects.create(branch=self.other,name="Hidden",code="G")
        self.other_bed=Bed.objects.create(room=Room.objects.create(ward=self.other_ward,name="1"),label="A")
        self.client=APIClient();self.client.force_authenticate(self.admin)
    def url(self,module,record=None,action=None,branch=None):
        return f"/api/v1/{module}/"+(f"{record}/" if record else "")+(f"{action}/" if action else "")+f"?branch={branch or self.branch.id}"
    def admit(self,patient=None,bed=None):
        return self.client.post(self.url("admissions"),{"patient":str(patient or self.patient.id),"practitioner":str(self.doctor.id),"bed":str(bed or self.bed.id)})
    def test_wards_and_beds_scoped(self):
        self.assertEqual(len(self.client.get(self.url("wards")).json()),1)
        self.assertEqual(len(self.client.get(self.url("beds")).json()),2)
        self.assertEqual(self.client.get(self.url("beds",branch=self.other.id)).status_code,404)
    def test_facility_creation_admin_only(self):
        self.assertEqual(self.client.post(self.url("wards"),{"name":"New Ward","code":"NEW"}).status_code,201)
        self.assertEqual(self.client.post(self.url("rooms"),{"name":"Hidden room","ward":str(self.other_ward.id)}).status_code,400)
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.client.post(self.url("wards"),{"name":"No","code":"NO"}).status_code,403)
    def test_duplicate_bed_and_patient(self):
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.admit().status_code,201)
        self.assertEqual(self.admit(patient=self.patient2.id).status_code,400)
        self.assertEqual(self.admit(bed=self.bed2.id).status_code,400)
        self.assertEqual(BedAllocation.objects.filter(ended_at__isnull=True).count(),1)
    def test_cross_branch_rejected(self):
        self.assertEqual(self.admit(patient=self.hidden.id).status_code,400)
        self.assertEqual(self.admit(bed=self.other_bed.id).status_code,400)
    def test_viewer_cannot_admit(self):
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.admit().status_code,403)
    def test_transfer_and_history(self):
        admission=self.admit().json()
        result=self.client.post(self.url("admissions",admission["id"],"transfer"),{"bed":str(self.bed2.id)})
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual(len(result.json()["allocations"]),2)
        self.assertIsNotNone(result.json()["allocations"][0]["ended_at"])
        self.assertIsNone(result.json()["allocations"][1]["ended_at"])
        self.assertEqual(self.admit(patient=self.patient2.id,bed=self.bed.id).status_code,201)
    def test_discharge_requires_clinician_and_releases_bed(self):
        record=self.admit().json()["id"]
        self.assertEqual(self.client.post(self.url("admissions",record,"discharge"),{}).status_code,400)
        self.assertEqual(self.client.post(self.url("admissions",record,"clear-discharge"),{}).status_code,403)
        self.client.force_authenticate(self.clinician)
        self.assertEqual(self.client.post(self.url("admissions",record,"clear-discharge"),{}).status_code,200)
        self.assertEqual(self.client.post(self.url("admissions",record,"discharge"),{}).status_code,403)
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.client.post(self.url("admissions",record,"discharge"),{}).status_code,200)
        self.assertEqual(self.admit(patient=self.patient2.id).status_code,201)
    def test_occupied_bed_cannot_deactivate(self):
        self.assertEqual(self.admit().status_code,201)
        self.assertEqual(self.client.post(self.url("beds",self.bed.id,"availability"),{"active":False}).status_code,400)
        self.assertEqual(self.client.post(self.url("beds",self.bed2.id,"availability"),{"active":False}).status_code,200)
        self.assertEqual(self.admit(patient=self.patient2.id,bed=self.bed2.id).status_code,400)
    def test_transfer_to_occupied_bed_unchanged(self):
        record=self.admit().json()["id"]
        self.assertEqual(self.admit(patient=self.patient2.id,bed=self.bed2.id).status_code,201)
        self.assertEqual(self.client.post(self.url("admissions",record,"transfer"),{"bed":str(self.bed2.id)}).status_code,400)
        self.assertEqual(BedAllocation.objects.filter(admission_id=record,ended_at__isnull=True).get().bed_id,self.bed.id)
    def test_dashboard_occupancy(self):
        self.admit()
        data=self.client.get("/api/v1/dashboard/summary/?branch="+str(self.branch.id)).json()
        self.assertEqual(data["occupied_beds"],1);self.assertEqual(data["total_beds"],2)
