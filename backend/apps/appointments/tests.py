from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.organizations.models import Organization,Hospital,Branch,Membership,Department,Practitioner
from apps.patients.models import Patient
from .models import Appointment,AvailabilitySlot

class AppointmentTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.admin=User.objects.create_user(username="demo-admin")
        self.reception=User.objects.create_user(username="demo-reception")
        self.viewer=User.objects.create_user(username="demo-viewer")
        organization=Organization.objects.create(name="Demo")
        hospital=Hospital.objects.create(organization=organization,name="Demo")
        self.branch=Branch.objects.create(hospital=hospital,name="A")
        self.other=Branch.objects.create(hospital=hospital,name="B")
        for user,role in [(self.admin,"admin"),(self.reception,"receptionist"),(self.viewer,"viewer")]:
            Membership.objects.create(user=user,branch=self.branch,role=role)
        department=Department.objects.create(branch=self.branch,name="General",code="GEN")
        other_department=Department.objects.create(branch=self.other,name="Other",code="GEN")
        self.doctor=Practitioner.objects.create(department=department,full_name="Demo Doctor",registration_number="D1")
        self.other_doctor=Practitioner.objects.create(department=other_department,full_name="Other Doctor",registration_number="D2")
        self.patient=Patient.objects.create(branch=self.branch,full_name="Demo Patient",uhid="DEMO1")
        self.other_patient=Patient.objects.create(branch=self.other,full_name="Other Patient",uhid="DEMO2")
        self.future=(timezone.now()+timedelta(days=1)).replace(minute=0,second=0,microsecond=0)
        self.slot=AvailabilitySlot.objects.create(practitioner=self.doctor,starts_at=self.future)
        self.hidden=AvailabilitySlot.objects.create(practitioner=self.other_doctor,starts_at=self.future)
        self.client=APIClient()
        self.client.force_authenticate(self.admin)
    def url(self,resource,record=None,action=None,branch=None):
        return f"/api/v1/{resource}/"+(f"{record}/" if record else "")+(f"{action}/" if action else "")+f"?branch={branch or self.branch.id}"
    def book(self,slot=None,patient=None):
        return self.client.post(self.url("appointments"),{"slot":str(slot or self.slot.id),"patient":str(patient or self.patient.id)})
    def test_availability_scoped(self):
        self.assertEqual(len(self.client.get(self.url("availability")).json()),1)
        self.assertEqual(self.client.get(self.url("availability",branch=self.other.id)).status_code,404)
    def test_create_slot_and_duplicate(self):
        payload={"practitioner":str(self.doctor.id),"starts_at":(self.future+timedelta(minutes=30)).isoformat()}
        self.assertEqual(self.client.post(self.url("availability"),payload).status_code,201)
        self.assertEqual(self.client.post(self.url("availability"),payload).status_code,400)
    def test_slot_alignment_and_past(self):
        for dt in [self.future+timedelta(minutes=5),self.future-timedelta(days=2)]:
            self.assertEqual(self.client.post(self.url("availability"),{"practitioner":str(self.doctor.id),"starts_at":dt.isoformat()}).status_code,400)
    def test_slot_admin_only(self):
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.client.post(self.url("availability"),{"practitioner":str(self.doctor.id),"starts_at":(self.future+timedelta(minutes=30)).isoformat()}).status_code,403)
    def test_cross_branch_booking(self):
        self.assertEqual(self.book(slot=self.hidden.id).status_code,400)
        self.assertEqual(self.book(patient=self.other_patient.id).status_code,400)
    def test_double_booking_and_cancel(self):
        self.client.force_authenticate(self.reception)
        result=self.book()
        self.assertEqual(result.status_code,201)
        self.assertEqual(self.book().status_code,400)
        self.assertTrue(self.client.get(self.url("availability")).json()[0]["booked"])
        self.assertEqual(self.client.post(self.url("appointments",result.json()["id"],"transition"),{"status":"cancelled"}).status_code,200)
        self.assertEqual(self.book().status_code,201)
    def test_patient_cannot_book_two_doctors_at_same_time(self):
        doctor = Practitioner.objects.create(department=self.doctor.department,full_name="Second Doctor", registration_number="D3")
        other_slot = AvailabilitySlot.objects.create(practitioner=doctor,starts_at=self.future)
        self.assertEqual(self.book().status_code,201)
        self.assertEqual(self.book(slot=other_slot.id).status_code,400)
    def test_read_only_denied(self):
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.book().status_code,403)
    def test_inactive_doctor_rejected(self):
        self.doctor.active=False;self.doctor.save()
        self.assertEqual(self.book().status_code,400)
    def test_queue_transitions(self):
        appointment=Appointment.objects.create(slot=self.slot,patient=self.patient)
        endpoint=self.url("appointments",appointment.id,"transition")+"&date="+timezone.localtime(self.slot.starts_at).date().isoformat()
        self.assertEqual(self.client.post(endpoint,{"status":"completed"}).status_code,400)
        self.assertEqual(self.client.post(endpoint,{"status":"checked_in"}).status_code,400)
        self.slot.starts_at=timezone.now();self.slot.save()
        endpoint=self.url("appointments",appointment.id,"transition")+"&date="+timezone.localdate().isoformat()
        for state in ("checked_in","in_consultation","completed"):
            self.assertEqual(self.client.post(endpoint,{"status":state}).status_code,200)
        self.assertEqual(self.client.post(endpoint,{"status":"booked"}).status_code,400)
    def test_status_not_client_settable(self):
        result=self.client.post(self.url("appointments"),{"slot":str(self.slot.id),"patient":str(self.patient.id),"status":"completed"})
        self.assertEqual(result.status_code,201)
        self.assertEqual(result.json()["status"],"booked")
    def test_invalid_date(self):
        self.assertEqual(self.client.get(self.url("appointments")+"&date=wrong").status_code,400)
