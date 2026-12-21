from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.organizations.models import Organization,Hospital,Branch,Department,Practitioner,Membership
from apps.patients.models import Patient
from apps.appointments.models import Appointment,AvailabilitySlot
from .models import ClinicalAssignment,Encounter,EncounterActivity

class ClinicalTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.clinician=User.objects.create_user(username="clinician")
        self.other=User.objects.create_user(username="other")
        self.reception=User.objects.create_user(username="reception")
        self.admin=User.objects.create_user(username="admin")
        org=Organization.objects.create(name="Demo")
        hospital=Hospital.objects.create(organization=org,name="Demo Hospital")
        self.branch=Branch.objects.create(hospital=hospital,name="A")
        self.hidden=Branch.objects.create(hospital=hospital,name="B")
        for user,role in [(self.clinician,"clinician"),(self.other,"clinician"),(self.reception,"receptionist"),(self.admin,"admin")]:
            Membership.objects.create(user=user,branch=self.branch,role=role)
        department=Department.objects.create(branch=self.branch,name="General",code="GEN")
        self.doctor=Practitioner.objects.create(department=department,full_name="Demo Doctor",registration_number="DEMO")
        self.other_doctor=Practitioner.objects.create(department=department,full_name="Other Doctor",registration_number="OTHER")
        ClinicalAssignment.objects.create(user=self.clinician,practitioner=self.doctor)
        ClinicalAssignment.objects.create(user=self.other,practitioner=self.other_doctor)
        patient=Patient.objects.create(branch=self.branch,full_name="Demo Patient",uhid="P1")
        slot=AvailabilitySlot.objects.create(practitioner=self.doctor,starts_at=timezone.now())
        self.appointment=Appointment.objects.create(slot=slot,patient=patient,status="checked_in")
        self.client=APIClient()
        self.client.force_authenticate(self.clinician)
    def url(self,suffix=""):
        return "/api/v1/encounters/"+suffix+"?branch="+str(self.branch.id)
    def start(self):
        return self.client.post(self.url("start/"),{"appointment":str(self.appointment.id)})
    def draft(self):
        res=self.start()
        self.assertEqual(res.status_code,201)
        return res.json()["id"]
    def test_eligible_and_start(self):
        self.assertEqual(len(self.client.get(self.url("eligible/")).json()),1)
        id=self.draft()
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.status,"in_consultation")
        self.assertEqual(self.start().status_code,400)
        self.assertEqual(len(self.client.get(self.url("eligible/")).json()),0)
        self.assertTrue(EncounterActivity.objects.filter(encounter_id=id,action="start").exists())
    def test_reception_and_admin_denied(self):
        for user in (self.reception,self.admin):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(self.url()).status_code,403)
            self.assertEqual(self.start().status_code,403)
    def test_other_clinician_denied(self):
        id=self.draft()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.url()).json(),[])
        self.assertEqual(self.client.get(self.url(id+"/")).status_code,404)
        self.assertEqual(self.start().status_code,403)
    def test_draft_save_and_finalize(self):
        id=self.draft()
        url=self.url(id+"/")
        payload={"clinical_notes":"Synthetic notes","pulse_bpm":72,"medications":[{"medicine":"Demo medication","instructions":"Synthetic instructions"}],"lab_requests":[{"test_name":"Demo test"}]}
        result=self.client.patch(url,payload,format="json")
        self.assertEqual(result.status_code,200,result.data)
        self.assertEqual(result.json()["medications"][0]["medicine"],"Demo medication")
        self.assertEqual(self.client.post(self.url(id+"/finalize/"),{}).status_code,200)
        self.assertEqual(self.client.patch(url,{"clinical_notes":"Changed"}).status_code,400)
        self.assertEqual(self.client.post(self.url(id+"/finalize/"),{}).status_code,400)
        self.appointment.refresh_from_db();self.assertEqual(self.appointment.status,"completed")
        self.assertEqual(self.client.get(url).json()["clinical_notes"],"Synthetic notes")
        self.assertTrue(EncounterActivity.objects.filter(encounter_id=id,action="read").exists())
    def test_invalid_vitals_and_empty_finalization(self):
        id=self.draft()
        self.assertEqual(self.client.patch(self.url(id+"/"),{"spo2_percent":101}).status_code,400)
        self.assertEqual(self.client.post(self.url(id+"/finalize/"),{}).status_code,400)
    def test_status_field_not_client_settable(self):
        id=self.draft()
        self.client.patch(self.url(id+"/"),{"status":"finalized"})
        self.assertEqual(Encounter.objects.get(pk=id).status,"draft")
    def test_reception_cannot_complete_clinical_encounter(self):
        self.draft()
        self.client.force_authenticate(self.reception)
        date=timezone.localdate().isoformat()
        url=f"/api/v1/appointments/{self.appointment.id}/transition/?branch={self.branch.id}&date={date}"
        self.assertEqual(self.client.post(url,{"status":"completed"}).status_code,400)
