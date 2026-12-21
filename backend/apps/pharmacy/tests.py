from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from apps.organizations.models import Organization,Hospital,Branch,Department,Practitioner,Membership
from apps.patients.models import Patient
from apps.appointments.models import Appointment,AvailabilitySlot
from apps.clinical.models import Encounter,MedicationEntry
from .models import Medicine,Batch,StockMovement,Dispensation

class PharmacyTests(TestCase):
    def setUp(self):
        U=get_user_model()
        self.pharmacist=U.objects.create_user(username="pharm")
        self.admin=U.objects.create_user(username="admin")
        self.reception=U.objects.create_user(username="reception")
        org=Organization.objects.create(name="Demo")
        h=Hospital.objects.create(organization=org,name="Demo")
        self.branch=Branch.objects.create(hospital=h,name="Main")
        self.other=Branch.objects.create(hospital=h,name="Other")
        for u,role in [(self.pharmacist,"pharmacist"),(self.admin,"admin"),(self.reception,"receptionist")]:
            Membership.objects.create(user=u,branch=self.branch,role=role)
        dep=Department.objects.create(branch=self.branch,name="General",code="GEN")
        doctor=Practitioner.objects.create(department=dep,full_name="Demo Doctor",registration_number="D1")
        patient=Patient.objects.create(branch=self.branch,full_name="Demo Patient",uhid="P1")
        slot=AvailabilitySlot.objects.create(practitioner=doctor,starts_at=timezone.now())
        appointment=Appointment.objects.create(slot=slot,patient=patient,status="completed")
        self.encounter=Encounter.objects.create(appointment=appointment,branch=self.branch,practitioner=doctor,patient=patient,created_by=self.admin,status="finalized",finalized_at=timezone.now())
        self.order=MedicationEntry.objects.create(encounter=self.encounter,medicine="Demo Product 001",instructions="Fictional order")
        self.medicine=Medicine.objects.create(branch=self.branch,name="Demo Product 001",code="D1",unit="unit")
        self.batch=Batch.objects.create(medicine=self.medicine,batch_number="B1",expiry_date=timezone.localdate()+timedelta(days=90))
        other=Medicine.objects.create(branch=self.other,name=self.medicine.name,code="D1",unit="unit")
        self.other_batch=Batch.objects.create(medicine=other,batch_number="B1",expiry_date=self.batch.expiry_date,quantity=99)
        self.client=APIClient();self.client.force_authenticate(self.pharmacist)
    def url(self,module,record=None,action=None,branch=None):
        return f"/api/v1/{module}/"+(f"{record}/" if record else "")+(f"{action}/" if action else "")+f"?branch={branch or self.branch.id}"
    def receive(self,qty=10):
        return self.client.post(self.url("medicine-batches",self.batch.id,"receive"),{"quantity":qty,"reference":"DEMO-RECEIPT"})
    def dispense(self,qty=3,batch=None,verified=True):
        return self.client.post(self.url("pharmacy-orders",self.order.id,"dispense"),{"batch":str(batch or self.batch.id),"quantity":qty,"verified":verified},format="json")
    def test_branch_inventory_scope(self):
        self.assertEqual(len(self.client.get(self.url("medicine-batches")).json()),1)
        self.assertEqual(self.client.get(self.url("medicines",branch=self.other.id)).status_code,404)
    def test_stock_receive_creates_ledger(self):
        self.assertEqual(self.receive().status_code,200)
        self.batch.refresh_from_db();self.assertEqual(self.batch.quantity,10)
        self.assertEqual(StockMovement.objects.get().balance,10)
    def test_dispense_and_duplicate(self):
        self.receive()
        self.assertEqual(self.dispense().status_code,200)
        self.batch.refresh_from_db();self.assertEqual(self.batch.quantity,7)
        self.assertEqual(Dispensation.objects.count(),1)
        self.assertEqual(self.dispense().status_code,400)
        self.assertEqual(StockMovement.objects.count(),2)
    def test_unverified_and_insufficient(self):
        self.receive(2)
        self.assertEqual(self.dispense(verified=False).status_code,400)
        self.assertEqual(self.dispense(3).status_code,400)
        self.batch.refresh_from_db();self.assertEqual(self.batch.quantity,2)
    def test_expiry_and_inactive_stock(self):
        self.receive()
        self.batch.expiry_date=timezone.localdate();self.batch.save()
        self.assertEqual(self.dispense().status_code,400)
        self.assertEqual(self.receive().status_code,400)
        self.batch.expiry_date=timezone.localdate()+timedelta(days=10);self.batch.save()
        self.medicine.active=False;self.medicine.save()
        self.assertEqual(self.dispense().status_code,400)
    def test_wrong_medicine_and_branch(self):
        self.receive()
        self.assertEqual(self.dispense(batch=self.other_batch.id).status_code,400)
        self.medicine.name="Different presentation";self.medicine.save()
        self.assertEqual(self.dispense().status_code,400)
    def test_draft_orders_hidden(self):
        self.encounter.status="draft";self.encounter.save()
        self.assertEqual(self.client.get(self.url("pharmacy-orders")).json(),[])
        self.assertEqual(self.dispense().status_code,404)
    def test_admin_cannot_read_or_dispense_orders(self):
        self.receive()
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(self.url("medicines")).status_code,200)
        self.assertEqual(self.client.get(self.url("pharmacy-orders")).status_code,403)
        self.assertEqual(self.dispense().status_code,403)
    def test_reception_denied(self):
        self.client.force_authenticate(self.reception)
        self.assertEqual(self.client.get(self.url("medicines")).status_code,403)
        self.assertEqual(self.client.get(self.url("pharmacy-orders")).status_code,403)
    def test_invalid_batch_and_quantity(self):
        self.assertEqual(self.receive(0).status_code,400)
        self.assertEqual(self.client.post(self.url("medicine-batches"),{"medicine":str(self.medicine.id),"batch_number":"EX","expiry_date":timezone.localdate().isoformat(),"quantity":99}).status_code,400)
        self.assertEqual(self.client.post(self.url("medicine-batches"),{"medicine":str(self.medicine.id),"batch_number":"NEXT","expiry_date":self.batch.expiry_date.isoformat(),"quantity":99}).status_code,201)
        self.assertEqual(Batch.objects.get(batch_number="NEXT").quantity,0)
